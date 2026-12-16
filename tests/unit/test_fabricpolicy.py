"""Delegated-only Fabric reads and active policy integrity, without tenant mutations."""

import hashlib
import json
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from r4t_ai.fabricpolicy import (
    EXCHANGE_SCOPE,
    FABRIC_SCOPE,
    DelegatedFabricToken,
    FabricPolicyProvider,
    FabricPolicyUnavailable,
    FabricSettings,
    ManagedIdentityObo,
    OboSettings,
    RayfinSdkReader,
    validate_active_policy,
)
from r4t_ai.http import SUPPORT_ROLE, Principal

TENANT = "11111111-1111-4111-8111-111111111111"
CLIENT = "22222222-2222-4222-8222-222222222222"
IDENTITY = "33333333-3333-4333-8333-333333333333"
BACKEND = (
    f"https://swedencentral.pbidedicated.windows.net/v1/tenants/{TENANT}/"
    f"workspaces/{CLIENT}/appbackends/{IDENTITY}/BaaSService/"
)
ACTOR = Principal(
    TENANT, IDENTITY, frozenset({SUPPORT_ROLE}), frozenset({"access_as_user"}),
    "sensitive-user-assertion",
)


def active_response(**updates):
    policy = {
        "policy_version": "fabric-live-v1", "question_version": "decision-questions.v1",
        "model_version": "microsoft-decision-1.1", "source": "approved registry",
        "registry": "fabric-apps-rayfin",
        "thresholds": {"automatic": 0.9, "human_validates": 0.6, "guard_block": 0.2},
        "tariff_grid": {"status": "unconfigured", "currency": "EUR", "entries": []},
        "calendar": {
            "status": "unconfigured", "timezone": "Europe/Paris",
            "working_weekdays": [], "holidays": [],
        },
    }
    policy.update(updates)
    payload = json.dumps(policy, ensure_ascii=False, separators=(",", ":"))
    return {
        "revision": 7, "policyId": CLIENT, "policyJson": payload,
        "sha256": hashlib.sha256(payload.encode()).hexdigest(),
    }


def test_obo_uses_user_assertion_plus_uami_federated_client_assertion_only():
    credential = Mock()
    credential.get_token.return_value.token = "managed-identity-federated-assertion"
    applications = []
    requests = []

    def factory(client_id, **kwargs):
        applications.append((client_id, kwargs))

        def acquire(**request):
            requests.append(request)
            assert kwargs["client_credential"]["client_assertion"]() == (
                "managed-identity-federated-assertion"
            )
            return {"access_token": "delegated-fabric-token", "token_type": "Bearer",
                    "scope": "Item.Execute.All"}

        return SimpleNamespace(acquire_token_on_behalf_of=acquire)

    obo = ManagedIdentityObo(OboSettings(TENANT, CLIENT, IDENTITY),
                             credential=credential, application_factory=factory)
    for _ in range(2):
        result = obo.exchange(ACTOR)
        assert result.value == "delegated-fabric-token"
        assert result.value not in repr(result)
    assert requests == [{"user_assertion": ACTOR.user_assertion, "scopes": [FABRIC_SCOPE]}] * 2
    assert credential.get_token.call_args.args == (EXCHANGE_SCOPE,)
    assert applications[0][1]["token_cache"] is not applications[1][1]["token_cache"]
    assert applications[0][1]["enable_pii_log"] is False
    assert applications[0][1]["exclude_scopes"] == ["offline_access"]
    assert applications[0][1]["authority"] == f"https://login.microsoftonline.com/{TENANT}"
    assert set(applications[0][1]["client_credential"]) == {"client_assertion"}


@pytest.mark.parametrize("actor", [
    replace(ACTOR, user_assertion=None), replace(ACTOR, scopes=frozenset()),
    replace(ACTOR, tenant_id=CLIENT),
])
def test_obo_never_exchanges_an_app_only_or_foreign_actor(actor):
    factory = Mock()
    obo = ManagedIdentityObo(OboSettings(TENANT, CLIENT, IDENTITY),
                             credential=Mock(), application_factory=factory)
    with pytest.raises(FabricPolicyUnavailable):
        obo.exchange(actor)
    factory.assert_not_called()


@pytest.mark.parametrize("response", [
    {"error": "consent_required", "error_description": "sensitive-user-assertion"},
    {"access_token": "app-only-token", "token_type": "Bearer"},
    {"access_token": "wrong-scope-token", "token_type": "Bearer", "scope": "User.Read"},
])
def test_obo_consent_or_scope_failure_is_not_app_only_fallback(response):
    app = Mock()
    app.acquire_token_on_behalf_of.return_value = response
    obo = ManagedIdentityObo(OboSettings(TENANT, CLIENT, IDENTITY),
                             credential=Mock(), application_factory=Mock(return_value=app))
    with pytest.raises(FabricPolicyUnavailable) as failure:
        obo.exchange(ACTOR)
    assert "sensitive-user" not in str(failure.value)


def test_valid_registry_snapshot_uses_raw_utf8_hash_and_keeps_activation_provenance():
    raw = active_response(source="Politique approuvée")
    snapshot = validate_active_policy(raw)
    assert snapshot.document["thresholds"]["automatic"] == 0.9
    assert snapshot.provenance == {
        "provider": "fabric-apps-rayfin", "revision": 7,
        "policy_id": CLIENT, "sha256": raw["sha256"],
    }


@pytest.mark.parametrize("update", [
    {"sha256": "0" * 64}, {"revision": True}, {"revision": 0},
    {"policyId": "not-a-policy-id"}, {"error": "NO_ACTIVE_POLICY"},
])
def test_missing_corrupt_or_unactivated_policy_never_becomes_local_default(update):
    raw = active_response()
    raw.update(update)
    with pytest.raises(FabricPolicyUnavailable):
        validate_active_policy(raw)


@pytest.mark.parametrize("policy", [
    {"registry": "local-json-fallback"},
    {"thresholds": {"automatic": 0.9, "human_validates": 0.95, "guard_block": 0.2}},
    {"thresholds": {"automatic": True, "human_validates": 0.6, "guard_block": 0.2}},
    {"thresholds": {"automatic": 0.9, "human_validates": 0.6, "guard_block": -1}},
    {"policy_version": "  misleading-version"},
    {"model_version": "unapproved-model"},
    {"execute": "arbitrary-code"},
    {"tariff_grid": {"status": "unconfigured", "entries": [float("nan")]}},
])
def test_active_policy_must_match_supported_ai_contract(policy):
    with pytest.raises(FabricPolicyUnavailable):
        validate_active_policy(active_response(**policy))


def test_duplicate_policy_keys_are_rejected_even_with_matching_hash():
    raw = active_response()
    raw["policyJson"] = raw["policyJson"].replace(
        '"registry":"fabric-apps-rayfin"',
        '"registry":"local-json-fallback","registry":"fabric-apps-rayfin"',
    )
    raw["sha256"] = hashlib.sha256(raw["policyJson"].encode()).hexdigest()
    with pytest.raises(FabricPolicyUnavailable):
        validate_active_policy(raw)


@pytest.mark.parametrize("url", [
    "https://attacker.example/BaaSService/", BACKEND + "?token=private",
    BACKEND.replace(TENANT, CLIENT), BACKEND.replace("https:", "http:"),
    BACKEND.replace(".pbidedicated.windows.net", ".pbidedicated.windows.net.evil.example"),
])
def test_endpoint_is_configuration_only_and_exactly_scoped(url):
    with pytest.raises(ValueError):
        FabricSettings(TENANT, url, "publishable-not-secret")


def test_sdk_bridge_passes_only_downstream_delegated_token_in_stdin(monkeypatch):
    captured = []
    raw = active_response()

    def run(command, **kwargs):
        captured.append((command, kwargs))
        return SimpleNamespace(returncode=0, stdout=json.dumps(raw))

    monkeypatch.setattr("r4t_ai.fabricpolicy.subprocess.run", run)
    monkeypatch.setenv("NODE_OPTIONS", "--require attacker.js")
    reader = RayfinSdkReader(FabricSettings(TENANT, BACKEND, "publishable-not-secret"))
    assert reader.read(DelegatedFabricToken("fabric-delegated-private")) == raw
    command, kwargs = captured[0]
    assert command[0] == "node" and command[1].endswith("read-policy.mjs")
    assert "fabric-delegated-private" not in repr(command) + repr(kwargs["env"])
    assert "NODE_OPTIONS" not in kwargs["env"]
    assert json.loads(kwargs["input"])["entraToken"] == "fabric-delegated-private"
    assert ACTOR.user_assertion not in kwargs["input"]
    assert kwargs["timeout"] == 40


def test_sdk_bridge_failure_does_not_leak_stderr_or_reuse_policy(monkeypatch):
    monkeypatch.setattr("r4t_ai.fabricpolicy.subprocess.run", lambda *args, **kwargs:
                        SimpleNamespace(returncode=1, stdout="sensitive-user-token"))
    reader = RayfinSdkReader(FabricSettings(TENANT, BACKEND, "publishable-not-secret"))
    with pytest.raises(FabricPolicyUnavailable) as error:
        reader.read(DelegatedFabricToken("private-token"))
    assert "sensitive" not in str(error.value)


def test_obo_config_requires_same_api_client_and_not_some_other_app(monkeypatch):
    monkeypatch.setenv("R4T_API_TENANT_ID", TENANT)
    monkeypatch.setenv("R4T_API_AUDIENCE", CLIENT)
    monkeypatch.setenv("R4T_OBO_CLIENT_ID", IDENTITY)
    monkeypatch.setenv("R4T_OBO_MANAGED_IDENTITY_CLIENT_ID", IDENTITY)
    with pytest.raises(ValueError, match="API access token"):
        OboSettings.from_env()


def test_provider_never_reads_when_exchange_fails():
    obo = Mock()
    obo.settings.tenant_id = TENANT
    obo.exchange.side_effect = FabricPolicyUnavailable()
    reader = Mock()
    reader.settings.tenant_id = TENANT
    with pytest.raises(FabricPolicyUnavailable):
        FabricPolicyProvider(obo, reader)(ACTOR)
    reader.read.assert_not_called()
