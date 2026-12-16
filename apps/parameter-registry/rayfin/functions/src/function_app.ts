import { UserDataFunctions, type RayfinContext, type WithSql } from '@microsoft/fabric-user-data-functions';
import type { AppSchema } from '../../data/schema.js';
import { activate, capabilities, createDraft, readActive } from './registry.js';

const udf = new UserDataFunctions();

udf.func('registryCapabilities', (ctx: RayfinContext<AppSchema>): {
  subject: string; canAuthor: boolean; canActivate: boolean;
} => capabilities(ctx), []);

udf.func('createPolicyDraft', async (
  policyJson: string, provenance: string, ctx: RayfinContext<AppSchema> & WithSql,
): Promise<{ id: string; version: string; sha256: string }> =>
  createDraft(policyJson, provenance, ctx), []);

udf.func('activatePolicy', async (
  policyId: string, expectedRevision: number, reason: string, ctx: RayfinContext<AppSchema> & WithSql,
): Promise<{ revision: number }> => activate(policyId, expectedRevision, reason, ctx), []);

udf.func('getActivePolicy', async (ctx: RayfinContext<AppSchema>): Promise<{
  revision: number; policyId: string; policyJson: string; sha256: string;
}> => readActive(ctx), []);
