// @vitest-environment node
import { createHash } from 'node:crypto';
import { DatabaseSync } from 'node:sqlite';
import { afterAll, beforeEach, describe, expect, it } from 'vitest';
import initialPolicy from '../initial-policy.json';
import { activate, createDraft, readActive } from '../../rayfin/functions/src/registry';
const roles = { authors: ['author'], activators: ['activator'] };
let database: DatabaseSync;
function context(subject: string): Parameters<typeof createDraft>[2] {
  return {
    user: { id: subject },
    sql: {
      async execute(sql: string, values: Record<string, string | number>) {
        const normalized = sql.replaceAll('[dbo].', '').replaceAll('SYSUTCDATETIME()', 'CURRENT_TIMESTAMP');
        const parameters = Object.fromEntries(Object.entries(values).map(([key, value]) => [`@${key}`, value]));
        try {
          return { rowsAffected: Number(database.prepare(normalized).run(parameters).changes) };
        } catch (error) {
          if (String(error).includes('UNIQUE constraint')) {
            throw Object.assign(new Error('duplicate'), { code: 'SqlUniqueConstraintViolation' });
          }
          throw error;
        }
      },
    },
  } as unknown as Parameters<typeof createDraft>[2];
}
beforeEach(() => {
  database?.close();
  database = new DatabaseSync(':memory:');
  database.exec(`
    CREATE TABLE RegistryPolicies (
      id TEXT PRIMARY KEY, version TEXT UNIQUE, payload TEXT, sha256 TEXT,
      createdAt TEXT, actor TEXT, provenance TEXT);
    CREATE TABLE RegistryActivations (
      id TEXT PRIMARY KEY, revision INTEGER UNIQUE, policyId TEXT,
      activatedAt TEXT, actor TEXT, reason TEXT);
  `);
});
afterAll(() => database?.close());
describe('immutable registry commands', () => {
  it('rejects direct role escalation and does not persist invalid drafts', async () => {
    await expect(createDraft(JSON.stringify(initialPolicy), 'source', context('reader'), roles)).rejects.toThrow('FORBIDDEN');
    await expect(createDraft('{}', 'source', context('author'), roles)).rejects.toThrow('INVALID_POLICY');
    expect(database.prepare('SELECT * FROM RegistryPolicies').all()).toHaveLength(0);
    await expect(activate('bad', 0, 'reason', context('author'), roles)).rejects.toThrow('FORBIDDEN');
  });
  it('creates an immutable draft with caller-stamped audit and no activation', async () => {
    const result = await createDraft(JSON.stringify(initialPolicy), "Source réelle d'essai", context('author'), roles);
    expect(result).toMatchObject({ version: initialPolicy.policy_version });
    const row = database.prepare('SELECT * FROM RegistryPolicies').get()!;
    expect(row.actor).toBe('author');
    expect(row.provenance).toBe("Source réelle d'essai");
    expect(row.sha256).toBe(createHash('sha256').update(String(row.payload)).digest('hex'));
    await expect(createDraft(JSON.stringify(initialPolicy), 'duplicate', context('author'), roles)).rejects.toThrow('VERSION_EXISTS');
    expect(database.prepare('SELECT * FROM RegistryActivations').all()).toHaveLength(0);
  });
  it('prevents stale/concurrent activation and supports audited rollback by appending', async () => {
    await createDraft(JSON.stringify(initialPolicy), 'initial', context('author'), roles);
    const policyId = String(database.prepare('SELECT id FROM RegistryPolicies').get()!.id);
    await expect(activate(policyId, 0, 'initialization, not human approval', context('activator'), roles))
      .resolves.toEqual({ revision: 1 });
    await expect(activate(policyId, 0, 'stale update', context('activator'), roles))
      .rejects.toThrow('ACTIVATION_CONFLICT');
    await expect(activate(policyId, 1, 're-activate previous immutable version', context('activator'), roles))
      .resolves.toEqual({ revision: 2 });
    expect(database.prepare('SELECT actor, reason FROM RegistryActivations ORDER BY revision').all())
      .toEqual([
        { actor: 'activator', reason: 'initialization, not human approval' },
        { actor: 'activator', reason: 're-activate previous immutable version' },
      ]);
    expect(database.prepare('SELECT * FROM RegistryPolicies').all()).toHaveLength(1);
  });
  it('does not activate a nonexistent policy', async () => {
    await expect(activate('00000000-0000-4000-8000-000000000000', 0, 'reason', context('activator'), roles))
      .rejects.toThrow('ACTIVATION_CONFLICT_OR_UNKNOWN_POLICY');
    expect(database.prepare('SELECT * FROM RegistryActivations').all()).toHaveLength(0);
  });
  it('fails closed when no version is active', async () => {
    const query = { orderBy: () => ({ findFirst: async () => null }) };
    await expect(readActive({
      getDataClient: () => ({ RegistryActivation: { select: () => query } }),
    } as unknown as Parameters<typeof readActive>[0])).rejects.toThrow('NO_ACTIVE_POLICY');
  });
  it('reads one immutable active snapshot and detects tampered content', async () => {
    const payload = JSON.stringify(initialPolicy);
    const stored = { id: 'policy-id', payload, sha256: createHash('sha256').update(payload).digest('hex') };
    const ctx = {
      getDataClient: () => ({
        RegistryActivation: { select: () => ({ orderBy: () => ({
          findFirst: async () => ({ revision: 3, policyId: stored.id }),
        }) }) },
        RegistryPolicy: { select: () => ({ where: () => ({ findFirst: async () => stored }) }) },
      }),
    } as unknown as Parameters<typeof readActive>[0];
    await expect(readActive(ctx)).resolves.toEqual({
      revision: 3, policyId: stored.id, policyJson: stored.payload, sha256: stored.sha256,
    });
    stored.sha256 = '0'.repeat(64);
    await expect(readActive(ctx)).rejects.toThrow('REGISTRY_INTEGRITY_ERROR');
  });
});
