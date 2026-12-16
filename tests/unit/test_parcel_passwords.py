from dataclasses import replace
from datetime import timedelta
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from identity.main import build_app as identity_app
from operations.main import build_app as operations_app
from parcel_core.database import engine_for, now, sessions_for
from parcel_core.manage import grant_sql_permissions, migrate, seed
from parcel_core.passwords import (
    ACCOUNTS,
    Account,
    Credential,
    LoginSession,
    bootstrap_accounts,
    session_digest,
)
from parcel_core.settings import Settings
from tracking.main import build_app as tracking_app

PASSWORDS = {name: f"Fictitious-test-only-{name}-42!" for name in ACCOUNTS}


@pytest.fixture
def password_demo():
    settings = Settings(
        auth_mode="password", database_url="sqlite:///:memory:", maps_mode="fixture"
    )
    engine = engine_for(settings)
    migrate(engine, password_auth=True)
    bootstrap_accounts(engine, PASSWORDS)
    seed(engine, settings)
    app = identity_app(settings, engine)
    for service in [tracking_app(settings, engine), operations_app(settings, engine)]:
        for route in service.router.routes:
            if route.path.startswith(("/tracking/", "/operations/")):
                app.router.routes.append(route)
    with TestClient(app) as client:
        yield client, engine, settings


def sign_in(client, username):
    response = client.post(
        "/identity/login", json={"username": username, "password": PASSWORDS[username]}
    )
    assert response.status_code == 200
    return response.json()["access_token"]


def test_password_login_preserves_roles_and_parcel_scope(password_demo):
    client, engine, _settings = password_demo
    token = sign_in(client, "client")
    headers = {"Authorization": f"Bearer {token}"}
    assert client.get("/tracking/whoami", headers=headers).json() == {
        "subject": "demo-client",
        "roles": ["Client"],
    }
    assert [p["id"] for p in client.get("/tracking/parcels", headers=headers).json()] == [
        "DEMO-001"
    ]
    assert client.get("/tracking/parcels/DEMO-002", headers=headers).status_code == 404
    assert (
        client.post(
            "/operations/recalls",
            headers=headers,
            json={
                "reference": "RECALL-PASSWORD",
                "parcels": ["DEMO-001"],
                "reason": "Fictitious recall",
                "source": "Exercise",
                "owner": "Tour",
                "due_at": "2030-01-01T00:00:00Z",
            },
        ).status_code
        == 403
    )
    assert client.post("/demo/session/superviseur").status_code == 404
    with sessions_for(engine)() as session:
        credential = session.get(Credential, "demo-client")
        assert PASSWORDS["client"] not in credential.password_hash
        assert session.get(LoginSession, token) is None
        assert session.get(LoginSession, session_digest(token)) is not None
    assert client.post(
        "/identity/login",
        json={"username": "client", "password": PASSWORDS["client"], "role": "Tour"},
    ).status_code == 422


def test_bad_passwords_are_generic_and_temporarily_lock_the_account(password_demo):
    client, engine, _settings = password_demo
    for _ in range(5):
        wrong = client.post(
            "/identity/login", json={"username": "client", "password": "incorrect"}
        )
        assert wrong.status_code == 401
    locked = client.post(
        "/identity/login", json={"username": "client", "password": PASSWORDS["client"]}
    )
    unknown = client.post(
        "/identity/login", json={"username": "unknown", "password": "incorrect"}
    )
    assert locked.status_code == unknown.status_code == 401
    assert locked.json() == unknown.json() == wrong.json()
    with sessions_for(engine)() as session:
        session.get(Account, "demo-client").locked_until = now() - timedelta(seconds=1)
        session.commit()
    assert sign_in(client, "client")


def test_logout_expiration_deactivation_and_rotation_revoke_sessions(password_demo):
    client, engine, _settings = password_demo
    token = sign_in(client, "atelier")
    headers = {"Authorization": f"Bearer {token}"}
    assert client.post("/identity/logout", headers=headers).status_code == 200
    assert client.get("/tracking/whoami", headers=headers).status_code == 401
    token = sign_in(client, "atelier")
    with sessions_for(engine)() as session:
        session.get(LoginSession, session_digest(token)).expires_at = now() - timedelta(seconds=1)
        session.commit()
    assert client.get(
        "/tracking/whoami", headers={"Authorization": f"Bearer {token}"}
    ).status_code == 401
    token = sign_in(client, "atelier")
    with sessions_for(engine)() as session:
        session.get(Account, "demo-workshop").active = False
        session.commit()
    assert client.get(
        "/tracking/whoami", headers={"Authorization": f"Bearer {token}"}
    ).status_code == 401
    token = sign_in(client, "client")
    bootstrap_accounts(engine, PASSWORDS, rotate=True)
    assert client.get(
        "/tracking/whoami", headers={"Authorization": f"Bearer {token}"}
    ).status_code == 401
    token = sign_in(client, "support")
    with sessions_for(engine)() as session:
        session.get(Account, "demo-support").expires_at = now() - timedelta(seconds=1)
        session.commit()
    assert client.get(
        "/tracking/whoami", headers={"Authorization": f"Bearer {token}"}
    ).status_code == 401


def test_cloud_password_login_requires_gateway_and_cannot_accept_a_forged_subject(password_demo):
    _client, engine, settings = password_demo
    cloud = replace(
        settings,
        environment="dev",
        maps_mode="azure",
        password_gateway_secret="fictitious-gateway-secret-" * 2,
    )
    with TestClient(identity_app(cloud, engine)) as gateway_client:
        body = {"username": "client", "password": PASSWORDS["client"]}
        assert gateway_client.post("/identity/login", json=body).status_code == 403
        gateway_headers = {"X-R4T-Gateway-Key": cloud.password_gateway_secret}
        response = gateway_client.post("/identity/login", json=body, headers=gateway_headers)
        assert response.status_code == 200
        assert response.headers["cache-control"] == "no-store"
        invalid = gateway_client.post(
            "/identity/login",
            headers=gateway_headers,
            json={"username": "client", "password": "do-not-echo-this-password-" * 20},
        )
        assert invalid.status_code == 422
        assert "do-not-echo" not in invalid.text
        token = response.json()["access_token"]
        assert gateway_client.get(
            "/identity/whoami", headers={"Authorization": f"Bearer {token}"}
        ).status_code == 403
        assert gateway_client.get(
            "/identity/whoami",
            headers={**gateway_headers, "Authorization": "Bearer forged-entra-token"},
        ).status_code == 401
        assert gateway_client.get(
            "/identity/whoami",
            headers={**gateway_headers, "Authorization": f"Bearer {token}"},
        ).json()["subject"] == "demo-client"
    with pytest.raises(ValueError, match="local/dev"):
        replace(cloud, environment="prod").validate()
    with pytest.raises(ValueError, match="gateway credential"):
        replace(cloud, password_gateway_secret="").validate()


def test_business_sql_permissions_never_include_password_hashes():
    engine = MagicMock()
    engine.dialect.name = "mssql"
    connection = engine.begin.return_value.__enter__.return_value
    connection.scalar.return_value = None
    names = ["operations", "tracking", "mobility", "collector", "simulator", "identity"]
    grant_sql_permissions(
        engine, {name: f"00000000-0000-0000-0000-{i:012d}" for i, name in enumerate(names, 1)}
    )
    statements = [str(call.args[0]) for call in connection.execute.call_args_list]
    credential_grants = [s for s in statements if "r4t_login_credential" in s]
    assert len(credential_grants) == 6
    assert all(s.startswith("DENY ") for s in credential_grants if "TO [r4t-identity]" not in s)
    assert (
        "GRANT SELECT, INSERT, UPDATE, DELETE ON OBJECT::dbo.[r4t_login_credential] TO [r4t-identity]"
        in credential_grants
    )
    assert all("r4t_parcel" not in s for s in statements if "TO [r4t-identity]" in s)


def test_sessions_are_bounded_and_bootstrap_never_silently_overwrites_passwords(password_demo):
    client, engine, _settings = password_demo
    tokens = [sign_in(client, "client") for _ in range(6)]
    assert client.get(
        "/tracking/whoami", headers={"Authorization": f"Bearer {tokens[0]}"}
    ).status_code == 401
    with sessions_for(engine)() as session:
        assert len(session.scalars(select(LoginSession)).all()) == 5
    with pytest.raises(ValueError, match="explicit rotation"):
        bootstrap_accounts(engine, {**PASSWORDS, "client": "New-fictitious-password-only"})
    assert sign_in(client, "client")
