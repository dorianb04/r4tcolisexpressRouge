import json

import httpx
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.auth import Auth
from app.main import create_app


def configure(monkeypatch, handler):
    monkeypatch.setenv("R4T_ENVIRONMENT", "local")
    monkeypatch.setenv("R4T_AUTH_MODE", "password")
    monkeypatch.setenv("R4T_SIMULATION_IDENTITY_URL", "http://127.0.0.1:8080/identity")
    client = httpx.Client
    monkeypatch.setattr("app.auth.httpx.Client",
                        lambda **options: client(transport=httpx.MockTransport(handler), **options))


def test_shared_login_roles_ownership_and_revocation(local, payload, monkeypatch):
    _, store = local
    session = "r4t_demo_fixture_session"
    identity = {"subject": "demo-tour", "roles": ["Tour"]}
    revoked = False
    calls = []

    def handler(request):
        nonlocal revoked
        calls.append(request.url.path)
        if request.url.path == "/identity/login":
            assert json.loads(request.content) == {
                "username": "superviseur", "password": "fixture-only-password"}
            return httpx.Response(200, json={
                "access_token": session, "token_type": "Bearer", "expires_in": 900})
        assert request.headers["Authorization"] == f"Bearer {session}"
        if request.url.path == "/identity/logout":
            revoked = True
            return httpx.Response(204)
        assert request.url.path == "/identity/whoami"
        return httpx.Response(401, json={"detail": "expired"}) if revoked else (
            httpx.Response(200, json=identity))

    configure(monkeypatch, handler)
    with TestClient(create_app(store)) as api:
        assert api.get("/api/catalog").status_code == 401
        signed = api.post("/api/identity/login", json={
            "username": "superviseur", "password": "fixture-only-password"})
        assert signed.status_code == 200 and signed.headers["cache-control"] == "no-store"
        headers = {"Authorization": f"Bearer {signed.json()['access_token']}"}
        assert api.get("/api/catalog", headers=headers).json()["can_approve"] is True
        plan = api.post("/api/plans", json=payload, headers=headers).json()
        url = f"/api/plans/{plan['id']}"
        assert store.get(plan["id"], "password:demo-tour") is not None
        identity["roles"] = ["Workshop"]
        assert api.get("/api/catalog", headers=headers).json()["can_approve"] is False
        assert api.post(url + "/approve", json={"version": 0}, headers=headers).status_code == 403
        identity["subject"] = "demo-workshop"
        assert api.get(url, headers=headers).status_code == 404
        identity.update(subject="demo-tour", roles=["Tour"])
        assert api.post(url + "/approve", json={"version": 0}, headers=headers).status_code == 200
        identity["roles"] = ["Client"]
        assert api.get("/api/catalog", headers=headers).status_code == 403
        assert api.post("/api/identity/logout", headers=headers).status_code == 200
        assert api.get("/api/catalog", headers=headers).status_code == 401
    assert calls.count("/identity/whoami") >= 8


@pytest.mark.parametrize("reply,code", [
    (httpx.Response(503), 503),
    (httpx.Response(401), 401),
    (httpx.Response(200, json={"subject": "demo-tour", "roles": "Tour"}), 503),
    (httpx.Response(200, json=[]), 503),
])
def test_identity_failure_never_falls_back_to_local_supervisor(monkeypatch, reply, code):
    configure(monkeypatch, lambda request: reply)
    with pytest.raises(HTTPException) as error:
        Auth().principal("Bearer r4t_demo_fixture_session")
    assert error.value.status_code == code


def test_identity_timeout_and_entra_token_are_rejected(monkeypatch):
    def unavailable(request):
        raise httpx.ReadTimeout("fixture", request=request)

    configure(monkeypatch, unavailable)
    auth = Auth()
    with pytest.raises(HTTPException) as error:
        auth.principal("Bearer r4t_demo_fixture_session")
    assert error.value.status_code == 503
    with pytest.raises(HTTPException) as error:
        auth.principal("Bearer not.an.entra.jwt")
    assert error.value.status_code == 401


@pytest.mark.parametrize("environment,url", [
    ("pro", "https://gateway.azure-api.net/identity"),
    ("stg", "https://gateway.azure-api.net/identity"),
    ("dev", "http://127.0.0.1:8080/identity"),
    ("local", "http://other-host/identity"),
    ("local", "http://127.0.0.1:8080/api/identity"),
])
def test_temporary_authentication_is_explicit_and_environment_bounded(monkeypatch, environment, url):
    monkeypatch.setenv("R4T_AUTH_MODE", "password")
    monkeypatch.setenv("R4T_ENVIRONMENT", environment)
    monkeypatch.setenv("R4T_SIMULATION_IDENTITY_URL", url)
    with pytest.raises(RuntimeError):
        Auth()


def test_shared_service_cannot_extend_the_temporary_session(monkeypatch):
    configure(monkeypatch, lambda request: httpx.Response(200, json={
        "access_token": "r4t_demo_fixture_session", "token_type": "Bearer", "expires_in": 901}))
    with pytest.raises(HTTPException) as error:
        Auth().password_login("superviseur", "fixture-only-password")
    assert error.value.status_code == 503


def test_password_mode_does_not_open_an_anonymous_cloud_sqlite_api(monkeypatch):
    monkeypatch.setenv("R4T_AUTH_MODE", "password")
    monkeypatch.setenv("R4T_ENVIRONMENT", "dev")
    monkeypatch.setenv("R4T_SIMULATION_IDENTITY_URL", "https://gateway.azure-api.net/identity")
    monkeypatch.setenv("R4T_SIMULATION_DB_URL", "sqlite:///:memory:")
    with pytest.raises(RuntimeError, match="SQL persistant"):
        create_app()


def test_login_validation_does_not_echo_credentials(local):
    api, _ = local
    password = "fixture-only-password-" * 20
    response = api.post("/api/identity/login", json={"username": "atelier", "password": password})
    assert response.status_code == 422
    assert password not in response.text


def test_local_workshop_selection_uses_shared_session_and_retains_role_limits(
        local, payload, monkeypatch):
    _, store = local
    session = "r4t_demo_workshop_session"
    previous = "r4t_demo_previous_session"
    calls = []

    def handler(request):
        calls.append(request.url.path)
        if request.url.path == "/demo/session/atelier":
            assert request.headers["Authorization"] == f"Bearer {previous}"
            return httpx.Response(200, json={
                "access_token": session, "token_type": "Bearer", "expires_in": 900})
        assert request.url.path == "/identity/whoami"
        assert request.headers["Authorization"] == f"Bearer {session}"
        return httpx.Response(200, json={"subject": "demo-workshop", "roles": ["Workshop"]})

    configure(monkeypatch, handler)
    monkeypatch.setenv("R4T_SIMULATION_LOCAL_PROFILE_SWITCHER", "1")
    with TestClient(create_app(store), base_url="http://127.0.0.1") as api:
        assert api.get("/api/config").json()["local_profile_switcher"] is True
        response = api.post("/api/identity/workshop", headers={
            "Authorization": f"Bearer {previous}", "Origin": "http://127.0.0.1"})
        assert response.status_code == 200
        assert response.headers["cache-control"] == "no-store"
        headers = {"Authorization": f"Bearer {response.json()['access_token']}"}
        assert api.get("/api/catalog", headers=headers).json()["can_approve"] is False
        plan = api.post("/api/plans", json=payload, headers=headers).json()
        assert store.get(plan["id"], "password:demo-workshop") is not None
        assert api.post(f"/api/plans/{plan['id']}/approve", json={"version": 0},
                        headers=headers).status_code == 403
        count = len(calls)
        assert api.post("/api/identity/workshop", headers={
            "Origin": "https://other.example"}).status_code == 403
        assert api.post("/api/identity/workshop", headers={
            "Host": "other.example"}).status_code == 403
        assert api.post("/api/identity/workshop/chauffeur").status_code == 404
        assert len(calls) == count
    with TestClient(create_app(store), base_url="http://127.0.0.1",
                    client=("192.0.2.1", 1234)) as remote:
        assert remote.post("/api/identity/workshop").status_code == 403


@pytest.mark.parametrize("environment,enabled", [("local", "0"), ("dev", "1")])
def test_workshop_shortcut_is_absent_unless_explicitly_local(
        local, monkeypatch, environment, enabled):
    _, store = local
    configure(monkeypatch, lambda request: pytest.fail("No shared login should be attempted"))
    monkeypatch.setenv("R4T_ENVIRONMENT", environment)
    monkeypatch.setenv("R4T_SIMULATION_LOCAL_PROFILE_SWITCHER", enabled)
    if environment == "dev":
        monkeypatch.setenv("R4T_SIMULATION_IDENTITY_URL", "https://gateway.azure-api.net/identity")
    with TestClient(create_app(store)) as api:
        assert api.get("/api/config").json()["local_profile_switcher"] is False
        assert api.post("/api/identity/workshop").status_code == 404


def test_local_workshop_selection_has_no_fallback_when_shared_service_fails(monkeypatch):
    configure(monkeypatch, lambda request: httpx.Response(503))
    monkeypatch.setenv("R4T_SIMULATION_LOCAL_PROFILE_SWITCHER", "1")
    with pytest.raises(HTTPException) as error:
        Auth().workshop_login(None)
    assert error.value.status_code == 503
