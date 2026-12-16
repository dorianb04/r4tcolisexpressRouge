import runpy
from dataclasses import replace
from io import BytesIO
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from operations.main import build_app
from parcel_core.database import engine_for
from parcel_core.manage import migrate, seed
from parcel_core.passwords import ACCOUNTS, bootstrap_accounts
from parcel_core.settings import Settings
from portal.main import mount_portal
from r4t_ai.damage_fixtures import fixture_image
from tracking.main import build_app as tracking_app

mount_tools = runpy.run_path(str(Path("tools/run_parcel_demo.py")))["mount_local_demo_tools"]


@pytest.fixture
def local_portal(tmp_path, monkeypatch):
    monkeypatch.setenv("R4T_ENVIRONMENT", "local")
    monkeypatch.setenv("R4T_PARCEL_AUTH_MODE", "password")
    settings = Settings(
        auth_mode="password", maps_mode="fixture",
        database_url="sqlite:///" + str(tmp_path / "portal.db"),
        proof_directory=str(tmp_path),
    )
    engine = engine_for(settings)
    migrate(engine, password_auth=True)
    passwords = {name: f"Fictitious-mobile-test-{name}-42!" for name in ACCOUNTS}
    bootstrap_accounts(engine, passwords)
    seed(engine, settings)
    app = build_app(settings, engine)
    app.router.routes.extend(tracking_app(settings, engine).router.routes)
    mount_tools(app, settings, passwords)
    mount_portal(app)
    with TestClient(app, base_url="http://127.0.0.1:8080") as client:
        yield client


def test_local_gallery_reuses_the_damage_pilot_images(local_portal):
    config = local_portal.get("/config").json()
    assert config["profile_switcher"] is True
    assert len(config["demo_photos"]) == 4
    assert config["auth_mode"] == "password"
    assert "Fictitious-mobile-test" not in str(config)
    for photo in config["demo_photos"]:
        response = local_portal.get(photo["url"])
        assert response.status_code == 200
        assert response.content == fixture_image(photo["id"])
        assert response.headers["x-r4t-synthetic"] == "true"
        assert Image.open(BytesIO(response.content)).size == (640, 480)
    assert local_portal.get("/demo/photos/missing.jpg").status_code == 404


def test_switching_profile_revokes_the_previous_sql_session_and_scopes_the_next(local_portal):
    previous = local_portal.post("/demo/session/atelier").json()["access_token"]
    switched = local_portal.post(
        "/demo/session/client", headers={"Authorization": f"Bearer {previous}"}
    )
    assert switched.status_code == 200
    current = switched.json()["access_token"]
    assert current != previous and current.startswith("r4t_demo_")
    assert local_portal.get(
        "/tracking/parcels", headers={"Authorization": f"Bearer {previous}"}
    ).status_code == 401
    headers = {"Authorization": f"Bearer {current}"}
    assert local_portal.get("/tracking/whoami", headers=headers).json() == {
        "subject": "demo-client", "roles": ["Client"],
    }
    assert [p["id"] for p in local_portal.get("/tracking/parcels", headers=headers).json()] == [
        "DEMO-001"
    ]
    assert local_portal.post("/demo/session/worker").status_code == 404


def test_shortcuts_reject_external_origins_and_are_absent_from_the_normal_portal(local_portal):
    assert local_portal.post(
        "/demo/session/superviseur", headers={"Origin": "https://external.example"}
    ).status_code == 403
    assert local_portal.post(
        "/demo/session/superviseur", headers={"Host": "external.example"}
    ).status_code == 403
    settings = Settings(auth_mode="password", database_url="sqlite:///:memory:")
    app = build_app(settings)
    mount_portal(app)
    with TestClient(app) as client:
        assert client.get("/config").json()["profile_switcher"] is False
        assert client.get("/config").json()["demo_photos"] == []
        assert client.post("/demo/session/superviseur").status_code == 404
    with pytest.raises(ValueError, match="restricted"):
        mount_tools(app, replace(settings, environment="dev"), {})
