import { createHash, randomUUID } from 'node:crypto';
import type { RayfinContext, WithSql } from '@microsoft/fabric-user-data-functions';
import type { AppSchema } from '../../data/schema.js';
import roleBindings from './role-bindings.json' with { type: 'json' };
import { nextRevision, parsePolicy, requireReason, requireRole } from './policy.js';
import { INSERT_ACTIVATION, INSERT_DRAFT } from './statements.js';

type Bindings = { authors: string[]; activators: string[] };
type Context = RayfinContext<AppSchema>;
type WriteContext = Context & WithSql;
const bindings: Bindings = roleBindings;

export function capabilities(ctx: Context, roles: Bindings = bindings) {
  return {
    subject: ctx.user.id,
    canAuthor: roles.authors.includes(ctx.user.id),
    canActivate: roles.activators.includes(ctx.user.id),
  };
}

export async function createDraft(
  policyJson: string, provenance: string, ctx: WriteContext, roles: Bindings = bindings,
) {
  requireRole(ctx.user.id, roles.authors);
  requireReason(provenance);
  const policy = parsePolicy(policyJson);
  const payload = JSON.stringify(policy);
  const sha256 = createHash('sha256').update(payload, 'utf8').digest('hex');
  const id = randomUUID();
  try {
    await ctx.sql.execute(INSERT_DRAFT, {
      id, version: policy.policy_version, payload, sha256, actor: ctx.user.id, provenance,
    });
  } catch (error) {
    if ((error as { code?: string }).code === 'SqlUniqueConstraintViolation') {
      throw new Error('VERSION_EXISTS: créer une nouvelle version.');
    }
    throw error;
  }
  return { id, version: policy.policy_version, sha256 };
}

export async function activate(
  policyId: string, expectedRevision: number, reason: string, ctx: WriteContext, roles: Bindings = bindings,
) {
  requireRole(ctx.user.id, roles.activators);
  requireReason(reason);
  if (!/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/iu.test(policyId)) {
    throw new Error('INVALID_POLICY_ID');
  }
  const revision = nextRevision(expectedRevision);
  try {
    const result = await ctx.sql.execute(INSERT_ACTIVATION, {
      id: randomUUID(), nextRevision: revision, expectedRevision, policyId, actor: ctx.user.id, reason,
    });
    if (result.rowsAffected !== 1) throw new Error('ACTIVATION_CONFLICT_OR_UNKNOWN_POLICY');
  } catch (error) {
    if ((error as { code?: string }).code === 'SqlUniqueConstraintViolation') {
      throw new Error('ACTIVATION_CONFLICT: actualiser avant de réessayer.');
    }
    throw error;
  }
  return { revision };
}

export async function readActive(ctx: Context) {
  const data = ctx.getDataClient();
  const active = await data.RegistryActivation.select(['revision', 'policyId'])
    .orderBy({ revision: 'desc' }).findFirst();
  if (!active) throw new Error('NO_ACTIVE_POLICY');
  const policy = await data.RegistryPolicy.select(['id', 'payload', 'sha256'])
    .where({ id: { eq: active.policyId } }).findFirst();
  if (!policy) throw new Error('REGISTRY_INTEGRITY_ERROR');
  parsePolicy(policy.payload);
  if (createHash('sha256').update(policy.payload, 'utf8').digest('hex') !== policy.sha256) {
    throw new Error('REGISTRY_INTEGRITY_ERROR');
  }
  return { revision: active.revision, policyId: policy.id, policyJson: policy.payload, sha256: policy.sha256 };
}
