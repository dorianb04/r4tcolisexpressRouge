import { resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { browserSession } from '@microsoft/rayfin-auth';
import { signInWithEntraToken } from '@microsoft/rayfin-auth-provider-fabric';
import { RayfinClient } from '@microsoft/rayfin-client';
import { functionsService } from '@microsoft/rayfin-functions';

export async function readActivePolicy(input, dependencies = {}) {
  const { baseUrl, publishableKey, entraToken } = input;
  const url = new URL(baseUrl);
  if (url.protocol !== 'https:' || !/^[a-z0-9-]+\.pbidedicated\.windows\.net$/u.test(url.hostname)
      || url.username || url.password || (url.port && url.port !== '443') || url.search || url.hash
      || !/^\/v1\/tenants\/[0-9a-f-]{36}\/workspaces\/[0-9a-f-]{36}\/appbackends\/[0-9a-f-]{36}\/BaaSService\/$/u.test(url.pathname)
      || typeof publishableKey !== 'string' || !publishableKey || publishableKey.length > 4096
      || typeof entraToken !== 'string' || !entraToken || entraToken.length > 32768) {
    throw new Error('INVALID_POLICY_READER_CONFIG');
  }
  const createClient = dependencies.createClient ?? ((options) => RayfinClient.create(options));
  const signIn = dependencies.signIn ?? signInWithEntraToken;
  const fetchRequest = dependencies.fetch ?? globalThis.fetch;
  const client = createClient({
    baseUrl, publishableKey,
    moniker: url.pathname.split('/appbackends/')[1].split('/')[0],
    fetch: async (target, options) => {
      const destination = new URL(target);
      if (destination.origin !== url.origin || !destination.pathname.startsWith(url.pathname)) {
        throw new Error('UNTRUSTED_FABRIC_REQUEST');
      }
      return fetchRequest(target, { ...options, redirect: 'error' });
    },
    auth: browserSession({ storage: false, multiTabSync: false }),
    services: { functions: functionsService() },
  });
  try {
    const session = await signIn(client.auth, { entraToken });
    if (session?.isAuthenticated !== true) throw new Error('DELEGATED_AUTH_FAILED');
    const active = await client.functions.getActivePolicy.invoke(undefined, { timeoutMs: 15000 });
    if (!active || typeof active !== 'object' || Array.isArray(active)
        || Object.keys(active).sort().join(',') !== 'policyId,policyJson,revision,sha256'
        || typeof active.policyJson !== 'string' || active.policyJson.length > 4000) {
      throw new Error('INVALID_ACTIVE_POLICY');
    }
    return active;
  } finally {
    client.dispose();
  }
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  // The only stdout protocol is the active policy. SDK diagnostics must not leak tokens.
  console.log = console.warn = console.error = console.debug = console.info = console.trace = () => {};
  try {
    let input = '';
    for await (const chunk of process.stdin) {
      input += chunk.toString('utf8');
      if (Buffer.byteLength(input, 'utf8') > 65536) throw new Error('INPUT_TOO_LARGE');
    }
    process.stdout.write(JSON.stringify(await readActivePolicy(JSON.parse(input))));
  } catch {
    process.stdout.write('{"error":"FABRIC_POLICY_UNAVAILABLE"}');
    process.exitCode = 1;
  }
}
