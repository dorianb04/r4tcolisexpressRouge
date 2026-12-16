import assert from 'node:assert/strict';
import test from 'node:test';
import { readActivePolicy } from './read-policy.mjs';

const request = {
  baseUrl: 'https://swedencentral.pbidedicated.windows.net/v1/tenants/11111111-1111-4111-8111-111111111111/workspaces/22222222-2222-4222-8222-222222222222/appbackends/33333333-3333-4333-8333-333333333333/BaaSService/',
  publishableKey: 'public-key',
  entraToken: 'delegated-token-never-persisted',
};
const active = {
  revision: 1, policyId: '33333333-3333-4333-8333-333333333333',
  policyJson: '{"registry":"fabric-apps-rayfin"}', sha256: '0'.repeat(64),
};

function harness(overrides = {}) {
  const calls = [];
  const client = {
    auth: {},
    functions: { getActivePolicy: { invoke: async () => {
      calls.push('read');
      if (overrides.readError) throw new Error('NO_ACTIVE_POLICY');
      return active;
    } } },
    dispose: () => calls.push('dispose'),
  };
  return {
    calls,
    dependencies: {
      createClient: (options) => {
        calls.push('create');
        assert.deepEqual(Object.keys(options.services), ['functions']);
        return client;
      },
      signIn: async (auth, { entraToken }) => {
        calls.push('sign-in');
        assert.equal(auth, client.auth);
        assert.equal(entraToken, request.entraToken);
        if (overrides.signInError) throw new Error('sensitive authentication failure');
        return { isAuthenticated: overrides.authenticated ?? true };
      },
    },
  };
}

test('one isolated authenticated SDK session per request; only read function is available', async () => {
  const first = harness();
  assert.deepEqual(await readActivePolicy(request, first.dependencies), active);
  assert.deepEqual(first.calls, ['create', 'sign-in', 'read', 'dispose']);
  const second = harness();
  await readActivePolicy(request, second.dependencies);
  assert.deepEqual(second.calls, first.calls);
});

for (const failure of [{ signInError: true }, { authenticated: false }, { readError: true }]) {
  test(`authentication/no-active-policy failures never become fallback success: ${JSON.stringify(failure)}`, async () => {
    const run = harness(failure);
    await assert.rejects(readActivePolicy(request, run.dependencies));
    assert.equal(run.calls.at(-1), 'dispose');
    if (!failure.readError) assert.ok(!run.calls.includes('read'));
  });
}

for (const baseUrl of [
  'https://attacker.example/BaaSService/',
  request.baseUrl + '?token=private',
  request.baseUrl.replace('https:', 'http:'),
]) {
  test(`untrusted configured endpoints are rejected: ${baseUrl}`, async () => {
    const run = harness();
    await assert.rejects(readActivePolicy({ ...request, baseUrl }, run.dependencies));
    assert.deepEqual(run.calls, []);
  });
}

test('real official SDK exchanges delegated token, routes with Rayfin session, and unwraps output', async () => {
  const calls = [];
  const sessionToken = [
    Buffer.from('{}').toString('base64url'),
    Buffer.from(JSON.stringify({ sub: 'synthetic-user', exp: Math.floor(Date.now() / 1000) + 3600 })).toString('base64url'),
    'test-signature',
  ].join('.');
  const result = await readActivePolicy(request, {
    fetch: async (target, options) => {
      calls.push({ target, options });
      assert.equal(options.redirect, 'error');
      if (String(target).endsWith('/api/auth/v1/brokered/token')) {
        return Response.json({
          accessToken: sessionToken, tokenType: 'Bearer', expiresIn: 3600,
        });
      }
      assert.ok(String(target).endsWith('/functions/getActivePolicy/invoke'));
      return Response.json({
        status: 'succeeded', output: JSON.stringify({ output: active }), errors: [],
        invocationId: 'synthetic-correlation',
      });
    },
  });
  assert.deepEqual(result, active);
  assert.equal(calls.length, 2);
  assert.equal(new Headers(calls[0].options.headers).get('authorization'), `Bearer ${request.entraToken}`);
  assert.equal(new Headers(calls[1].options.headers).get('authorization'), `Bearer ${sessionToken}`);
  for (const call of calls) {
    const headers = new Headers(call.options.headers);
    assert.equal(headers.get('x-publishable-key'), request.publishableKey);
    assert.equal(headers.get('x-ms-workload-resource-moniker'), active.policyId);
    assert.equal(headers.get('UserDataAuthToken'), null);
  }
});
