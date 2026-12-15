import { readFile } from 'node:fs/promises';
import { browserSession } from '@microsoft/rayfin-auth';
import { signInWithEntraToken } from '@microsoft/rayfin-auth-provider-fabric';
import { RayfinClient } from '@microsoft/rayfin-client';
import { dataService } from '@microsoft/rayfin-data';
import { functionsService } from '@microsoft/rayfin-functions';

const workspaceId = '17750ac0-667d-4758-af2d-a8c7f9d34528';
const deployments = JSON.parse(await readFile(new URL('../rayfin/.deployments.json', import.meta.url), 'utf8'));
const deployment = Object.values(deployments.deployments ?? {}).find(
  (item) => item.fabricWorkspaceId === workspaceId && item.fabricItemId,
);
if (!deployment) throw new Error('Missing saved deployment: reconcile Fabric before deploying again.');
const baseUrl = deployment.fabricApiUrl;
const client = RayfinClient.create({
  baseUrl,
  publishableKey: deployment.publishableKey,
  auth: browserSession({ storage: false, multiTabSync: false }),
  services: { data: dataService(), functions: functionsService() },
});
try {
  for (const [name, operation] of [
    ['data', () => client.data.RegistryPolicy.select(['id']).first(1).execute()],
    ['functions', () => client.functions.registryCapabilities.invoke()],
  ]) {
    try {
      await operation();
      throw new Error(`Unauthenticated ${name} unexpectedly succeeded.`);
    } catch (error) {
      if (String(error.message).startsWith('Unauthenticated')) throw error;
      if (!['NO_REFRESH_TOKEN', 'UNAUTHORIZED', 'FORBIDDEN'].includes(error.code)) throw error;
      console.log(JSON.stringify({ withoutSession: name, rejected: true, code: error.code }));
    }
  }
  const token = process.env.RAYFIN_TOKEN;
  if (!token) throw new Error('RAYFIN_TOKEN must contain an existing delegated token (never logged).');
  const { aud, tid, scp } = JSON.parse(Buffer.from(token.split('.')[1], 'base64url').toString('utf8'));
  console.log(JSON.stringify({ tokenMetadata: { aud, tid, hasExecuteScope: String(scp).split(' ').includes('Item.Execute.All') } }));
  await signInWithEntraToken(client.auth, { entraToken: token });
  console.log(JSON.stringify({ exchange: 'success' }));
  const capabilities = await client.functions.registryCapabilities.invoke();
  console.log(JSON.stringify({ capabilities: {
    canAuthor: capabilities.canAuthor, canActivate: capabilities.canActivate,
  } }));
  const [policies, activations] = await Promise.all([
    client.data.RegistryPolicy.select(['id']).first(1).execute(),
    client.data.RegistryActivation.select(['revision']).orderBy({ revision: 'desc' }).first(1).execute(),
  ]);
  console.log(JSON.stringify({ dataRead: 'success', hasPolicy: policies.length > 0, activeRevision: activations[0]?.revision ?? 0 }));
} catch (error) {
  console.error(JSON.stringify({ code: error.code ?? 'VERIFY_FAILED', message: error.message }));
  process.exitCode = 1;
} finally {
  client.dispose();
}
