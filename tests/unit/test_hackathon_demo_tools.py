"""Reproducible, isolated fictional facts; decisions still use unmodified business APIs."""

import hashlib
import json
import os
import runpy
import socket
import subprocess
import sys
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from operations.main import build_app
from parcel_core.auth import demo_token
from parcel_core.database import (
    ClaimAdvisory,
    ClaimInstruction,
    Constraint,
    ExceptionCase,
    Outbox,
    Parcel,
    ParcelEvent,
    Proof,
    QualityCase,
    engine_for,
    sessions_for,
)
from parcel_core.manage import migrate, seed
from parcel_core.passwords import ACCOUNTS, bootstrap_accounts
from parcel_core.settings import Settings
from portal.main import mount_portal
from r4t_ai.damage_fixtures import fixture_image
from tracking.main import build_app as tracking_app

RUNNER = (Path("tools") / "run_parcel_demo.py").resolve()
TOOLS = runpy.run_path(str(RUNNER))
CLAIM = "/operations/claims/claim-delay-DEMO-001"


@pytest.fixture(params=["demo", "password"])
def hackathon(request, tmp_path, monkeypatch):
    mode = request.param
    monkeypatch.setenv("R4T_ENVIRONMENT", "local")
    monkeypatch.setenv("R4T_PARCEL_AUTH_MODE", mode)
    database, proofs = TOOLS["reserve_scenario_database"](tmp_path / "hackathon.db")
    settings = Settings(
        auth_mode=mode, demo_secret="s" * 48, maps_mode="fixture",
        database_url="sqlite:///" + str(database), proof_directory=str(proofs),
    )
    engine = engine_for(settings)
    migrate(engine, password_auth=mode == "password")
    passwords = None
    if mode == "password":
        from identity.main import build_app as identity_app

        passwords = {name: f"Fictitious-hackathon-{name}-42!" for name in ACCOUNTS}
        bootstrap_accounts(engine, passwords)
    seed(engine, settings)
    app = build_app(settings, engine)
    app.router.routes.extend(r for r in tracking_app(settings, engine).router.routes
                             if r.path.startswith("/tracking/"))
    if mode == "password":
        app.router.routes.extend(r for r in identity_app(settings, engine).router.routes
                                 if r.path.startswith("/identity/"))
    TOOLS["mount_local_demo_tools"](app, settings, passwords)
    mount_portal(app)
    report = TOOLS["prepare_hackathon"](app, passwords)
    with TestClient(app, base_url="http://127.0.0.1:8080") as client:
        tokens = {}

        def headers(actor):
            if actor not in tokens:
                if mode == "demo":
                    tokens[actor] = demo_token(settings, actor)
                else:
                    response = client.post("/identity/login", json={
                        "username": actor, "password": passwords[actor],
                    })
                    assert response.status_code == 200, response.text
                    tokens[actor] = response.json()["access_token"]
            return {"Authorization": "Bearer " + tokens[actor]}

        yield SimpleNamespace(
            client=client, engine=engine, report=report,
            get=lambda path, actor="support": client.get(path, headers=headers(actor)),
            post=lambda path, body, actor="support": client.post(
                path, json=body, headers=headers(actor),
            ),
        )
    engine.dispose()


def test_default_and_explicit_opt_in_arguments(capsys):
    args = TOOLS["parse_args"]([])
    assert args.auth_mode == "password" and args.port == 8080
    assert args.scenario is args.database is None and args.profile_switcher is True
    for argv in [
        ["--scenario", "hackathon"], ["--database", "new.db"],
        ["--scenario", "unknown", "--database", "new.db"], ["--port", "0"],
        ["--port", "65536"],
    ]:
        with pytest.raises(SystemExit) as exc:
            TOOLS["parse_args"](argv)
        assert exc.value.code == 2
    args = TOOLS["parse_args"]([
        "--scenario", "hackathon", "--database", "new.db", "--auth-mode", "demo",
        "--no-profile-switcher",
    ])
    assert args.database == Path("new.db") and args.profile_switcher is False
    assert "must be supplied together" in capsys.readouterr().err


def test_existing_database_is_refused_before_any_initialization(tmp_path):
    database = tmp_path / "existing.db"
    original = b"not even SQLite: must never be opened or rewritten"
    database.write_bytes(original)
    result = subprocess.run(
        [sys.executable, str(RUNNER), "--scenario", "hackathon", "--database", str(database)],
        capture_output=True, text=True, timeout=30, check=False,
    )
    assert result.returncode != 0 and "already exists" in result.stderr
    assert database.read_bytes() == original
    assert not database.with_name(database.name + ".proofs").exists()


@pytest.mark.parametrize("scenario,mode", [
    (False, "password"), (True, "password"), (True, "demo"),
])
def test_real_launcher_keeps_defaults_and_scenario_offline_isolation(tmp_path, scenario, mode):
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    accounts = tmp_path / "accounts.json"
    command = [
        sys.executable, str(RUNNER), "--port", str(port), "--accounts-file", str(accounts),
    ]
    env = os.environ.copy()
    remote_settings = [
        "R4T_DAMAGE_FOUNDRY_ENDPOINT", "R4T_BUSINESS_GATEWAY_URL", "R4T_OPERATIONS_URL",
        "R4T_TRACKING_URL", "R4T_MOBILITY_URL", "AZURE_MAPS_CLIENT_ID", "PROOFS_BLOB_ENDPOINT",
    ]
    for key in remote_settings:
        env.pop(key, None)
    if scenario:
        command.extend(["--scenario", "hackathon", "--database", "new.db", "--auth-mode", mode])
        env.update(dict.fromkeys(remote_settings, "https://must-not-call.invalid"))
    log = tmp_path / "runner.log"
    with log.open("w", encoding="utf-8") as output:
        process = subprocess.Popen(command, cwd=tmp_path, env=env, stdout=output, stderr=output)
        try:
            with httpx.Client(base_url=f"http://127.0.0.1:{port}", trust_env=False) as client:
                deadline = time.monotonic() + 30
                while True:
                    assert process.poll() is None, log.read_text(encoding="utf-8")
                    try:
                        ready = client.get("/healthz")
                    except httpx.ConnectError:
                        ready = None
                    if ready is not None and ready.status_code == 200:
                        break
                    assert time.monotonic() < deadline, log.read_text(encoding="utf-8")
                    time.sleep(0.1)
                config = client.get("/config").json()
                assert config["auth_mode"] == mode and config["local"] is True
                assert client.get("/").status_code == 200
                assert client.get("/readyz").status_code == 200
                if scenario:
                    assert config["maps_enabled"] is False
                    assert all(config[name] == "" for name in [
                        "operations", "tracking", "mobility", "identity",
                    ])
                if mode == "password":
                    credentials = json.loads(accounts.read_text(encoding="utf-8"))
                    token = client.post("/identity/login", json={
                        "username": "superviseur", "password": credentials["superviseur"],
                    }).json()["access_token"]
                else:
                    assert not accounts.exists()
                    token = client.post("/demo/session/superviseur").json()["access_token"]
                headers = {"Authorization": "Bearer " + token}
                parcels = client.get("/tracking/parcels", headers=headers).json()
                assert len(parcels) == (4 if scenario else 3)
                manifests = client.get(
                    "/operations/receipts/manifests", headers=headers,
                ).json()["items"]
                assert len(manifests) == (1 if scenario else 0)
                assert client.get("/operations/claims", headers=headers).json() == []
        finally:
            if process.poll() is None:
                if sys.platform == "win32":
                    # The venv redirector owns a separate interpreter running the server.
                    subprocess.run(
                        ["taskkill.exe", "/PID", str(process.pid), "/T", "/F"],
                        check=True, capture_output=True, text=True, timeout=10,
                    )
                else:
                    process.terminate()
            process.wait(timeout=10)
    deadline = time.monotonic() + 5
    while True:
        with socket.socket() as connection:
            connection.settimeout(0.2)
            if connection.connect_ex(("127.0.0.1", port)) != 0:
                break
        assert time.monotonic() < deadline, f"Owned demo server still listening on {port}"
        time.sleep(0.1)
    database = tmp_path / "new.db" if scenario else tmp_path / ".local" / "parcels.db"
    engine = engine_for(Settings(database_url="sqlite:///" + str(database)))
    try:
        with sessions_for(engine)() as session:
            parcels = session.scalars(select(Parcel)).all()
            overdue = [parcel.id for parcel in parcels if parcel.contract_due < datetime.now(
                UTC,
            ).replace(tzinfo=None)]
            assert overdue == (["DEMO-001"] if scenario else [])
    finally:
        engine.dispose()


def test_new_database_reservation_has_exactly_one_winner(tmp_path):
    database = tmp_path / "exclusive.db"

    def reserve(_):
        try:
            return TOOLS["reserve_scenario_database"](database)
        except ValueError as exc:
            return str(exc)

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(reserve, range(2)))
    assert sum(isinstance(result, tuple) for result in results) == 1
    assert sum("already exists" in result for result in results if isinstance(result, str)) == 1
    assert database.read_bytes() == b""
    assert database.with_name(database.name + ".proofs").is_dir()


@pytest.mark.parametrize("suffix", ["-wal", "-shm", "-journal"])
def test_sqlite_sidecars_are_never_reused(tmp_path, suffix):
    database = tmp_path / "sidecar.db"
    sidecar = Path(str(database) + suffix)
    sidecar.write_bytes(b"existing state")
    with pytest.raises(ValueError, match="sidecar"):
        TOOLS["reserve_scenario_database"](database)
    assert not database.exists() and sidecar.read_bytes() == b"existing state"


def test_existing_proofs_and_non_database_paths_are_never_reused(tmp_path):
    database = tmp_path / "proofs.db"
    proofs = database.with_name(database.name + ".proofs")
    proofs.mkdir()
    existing = proofs / "existing"
    existing.write_bytes(b"private")
    with pytest.raises(ValueError, match="proof directory already exists"):
        TOOLS["reserve_scenario_database"](database)
    assert existing.read_bytes() == b"private" and database.read_bytes() == b""
    with pytest.raises(ValueError, match="local .db"):
        TOOLS["reserve_scenario_database"](tmp_path / "not-sqlite.txt")


def test_prepared_facts_are_private_coherent_and_not_completed_decisions(hackathon):
    env = hackathon
    assert env.client.get("/healthz").status_code == 200
    assert env.client.get("/readyz").status_code == 200
    assert env.client.get("/").status_code == 200
    assert env.report["synthetic"] is True
    assert [p["id"] for p in env.get("/tracking/parcels", "client").json()] == ["DEMO-001"]
    assert env.get("/tracking/parcels/DEMO-002", "client").status_code == 404
    assert env.get("/operations/quality/cases", "client").status_code == 403
    assert env.get("/operations/claims", "client").status_code == 403
    assert env.get("/operations/claims").json() == []
    assert env.get("/operations/quality/cases").json()["items"] == []
    view = env.get("/tracking/parcels/DEMO-001", "client").json()
    assert view["delay_claim"]["available"] is True
    assert view["delay_claim"]["request"] is None
    with sessions_for(env.engine)() as session:
        assert session.scalar(select(func.count()).select_from(Parcel)) == 4
        parcel = session.get(Parcel, "DEMO-001")
        delivery = session.scalar(select(ParcelEvent).where(
            ParcelEvent.parcel_id == parcel.id, ParcelEvent.action == "deliver",
        ))
        proof = session.get(Proof, delivery.data["proof_id"])
        assert parcel.stage == "Livré"
        assert parcel.contract_due < parcel.reference_eta < delivery.occurred_at
        assert proof.used_by == delivery.id and proof.actor == delivery.actor
        assert session.scalar(select(func.count()).select_from(ClaimInstruction)) == 0
        assert session.scalar(select(func.count()).select_from(ClaimAdvisory)) == 0
        assert session.scalar(select(func.count()).select_from(QualityCase)) == 0
        assert set(session.scalars(select(Outbox.kind))) == {"parcel.changed"}


def test_scenario_shortcuts_keep_loopback_and_origin_guards_in_both_auth_modes(hackathon):
    client = hackathon.client
    for path in ["/demo/session/client", "/demo/photos/torn.jpg"]:
        method = client.post if "/session/" in path else client.get
        assert method(path, headers={"Origin": "https://external.example"}).status_code == 403
        assert method(path, headers={"Host": "external.example"}).status_code == 403
    response = client.post("/demo/session/client", headers={"Origin": "http://127.0.0.1:8080"})
    assert response.status_code == 200 and response.json()["access_token"]


def test_manifest_mismatch_and_late_receipt_are_ready_for_real_commands(hackathon):
    env = hackathon
    path = "/operations/receipts/manifests/" + env.report["P06"]["manifest"]
    view = env.get(path, "atelier").json()
    assert view["status"] == "Ouvert"
    assert view["reconciliation"]["expected_received"] == ["DEMO-002"]
    assert view["reconciliation"]["expected_absent"] == ["DEMO-003"]
    assert view["reconciliation"]["unexpected_received"] == ["DEMO-004"]
    assert env.post(path + "/close", {
        "event_id": str(uuid.uuid4()), "expected_version": view["version"],
    }, "atelier").status_code == 200
    response = env.post("/operations/parcels/DEMO-003/commands", {
        "event_id": str(uuid.uuid4()), "expected_version": 1, "action": "receive",
        "occurred_at": datetime.now(UTC).isoformat(),
    }, "atelier")
    assert response.status_code == 200, response.text
    after = env.get(path, "atelier").json()
    assert after["stale"] is True and after["status"] == "Clôturé"
    assert after["reconciliation"] == view["reconciliation"]
    with sessions_for(env.engine)() as session:
        assert session.get(Parcel, "DEMO-003").stage == "Préparation"
        event = session.get(ParcelEvent, response.json()["id"])
        assert event.data["_receipt_warehouse"] == "DEMO-TOURS"


def test_requester_opens_claim_and_advisories_stay_simulated_incomplete_authority(hackathon):
    env = hackathon
    response = env.post("/operations/parcels/DEMO-001/delay-claim", {}, "client")
    assert response.status_code == 200, response.text
    assert response.json()["id"] == "claim-delay-DEMO-001"
    claim = env.get(CLAIM).json()
    assert claim["version"] == 0 and claim["history"] == []
    context = env.get(CLAIM + "/advisories").json()

    def calculate(simulation):
        response = env.post(CLAIM + "/advisories", {
            "event_id": str(uuid.uuid4()), "expected_version": context["snapshot"]["claim_version"],
            "expected_snapshot": context["snapshot"]["fingerprint"],
            "simulated": True, "simulation": simulation,
        })
        assert response.status_code == 200, response.text
        return response.json()

    incomplete = calculate({})
    assert incomplete["status"] == "incomplete" and incomplete["indemnity"] is None
    assert set(incomplete["missing"]) == set(env.report["P15_P16"]["simulation_only"])
    calculated = calculate(env.report["P15_P16"]["simulation_only"])
    assert calculated["status"] == "calculated" and calculated["simulated"] is True
    assert calculated["indemnity"]["outcome"]["amount_cents"] == 402
    assert calculated["indemnity"]["outcome"]["status"] == "due"
    assert calculated["financial_evidence_status"] == "incomplete"
    assert calculated["provenance"]["transport_price_cents"]["kind"] == "simulation"
    assert calculated["provenance"]["delivered_at"]["kind"] == "server_observation"
    assert calculated["snapshot"]["dates"]["initial_accepted_commitment"] is None
    assert env.get(CLAIM).json() == claim
    with sessions_for(env.engine)() as session:
        request = session.get(ParcelEvent, "claim-delay-DEMO-001")
        assert request.actor == "demo-client"
        assert session.get(ExceptionCase, request.id).status == "À instruire"
        assert set(session.scalars(select(Outbox.kind))) == {
            "parcel.changed", "delay.claim.requested",
        }
    for action, actor in [
        ("assign", "support"), ("prepare", "support"),
        ("approve", "superviseur"), ("simulate", "support"),
    ]:
        body = {
            "event_id": str(uuid.uuid4()), "expected_version": env.get(CLAIM).json()["version"],
            "action": action, "note": "Fictional factual response only; no financial promise",
        }
        if action == "assign":
            body["due_at"] = (datetime.now(UTC) + timedelta(days=1)).isoformat()
        response = env.post(CLAIM + "/commands", body, actor)
        assert response.status_code == 200, response.text
    response = env.post("/operations/parcels/DEMO-001/delay-claim/confirmation", {
        "event_id": str(uuid.uuid4()), "expected_version": env.get(CLAIM).json()["version"],
        "information_only": True,
    }, "client")
    assert response.status_code == 200, response.text
    response = env.post(CLAIM + "/commands", {
        "event_id": str(uuid.uuid4()), "expected_version": env.get(CLAIM).json()["version"],
        "action": "close", "note": "Fictional information resolved, not a financial decision",
    })
    assert response.status_code == 200, response.text
    final = env.get(CLAIM).json()
    assert final["status"] == "Volet factuel clos"
    assert final["financial_status"] == "Décision requise"


def test_quality_source_and_evidence_allow_distinct_controller_not_release(hackathon):
    env = hackathon
    prepared = env.report["P22"]
    response = env.post("/operations/quality/cases", {
        "event_id": str(uuid.uuid4()), "expected_version": 0, "parcel_id": prepared["parcel"],
        "source": prepared["source"], "finding": "SYNTHETIC torn packaging",
        "scope": "Packaging only; content not examined", "owner": "Synthetic support",
        "next_action": "Investigate manually",
        "due_at": (datetime.now(UTC) + timedelta(days=1)).isoformat(),
    })
    assert response.status_code == 200, response.text
    path = "/operations/quality/cases/" + response.json()["id"]

    def command(action, actor="support", **kwargs):
        version = env.get(path, actor).json()["version"]
        return env.post(path + "/commands", {
            "event_id": str(uuid.uuid4()), "expected_version": version, "action": action,
            "note": "Fictional human assessment; no regulatory conclusion",
            "next_action": "Human review", **kwargs,
        }, actor)

    assert command("investigate", hypothesis="Synthetic handling issue").status_code == 200
    assert command("plan", corrective_action="Synthetic repackaging",
                   criterion="Packaging integrity manually reviewed").status_code == 200
    assert command("execute", evidence=prepared["source"]).status_code == 200
    assert command("verify", evidence=prepared["evidence"], outcome="passed").status_code == 403
    assert command("verify", "superviseur",
                   evidence=prepared["evidence"], outcome="passed").status_code == 200
    assert command("close", "superviseur").status_code == 200
    detail = env.get(path).json()
    assert detail["cycle"]["executed_by"] != detail["cycle"]["verified_by"]
    proof_id = prepared["evidence"]["id"]
    image = env.get(f"/operations/parcels/DEMO-002/proofs/{proof_id}")
    assert image.status_code == 200 and image.content == fixture_image("torn")
    with sessions_for(env.engine)() as session:
        parcel = session.get(Parcel, "DEMO-002")
        assert parcel.condition == "Anomalie"
        assert session.scalar(select(Constraint.active).where(
            Constraint.parcel_id == parcel.id,
        )) is True
        proof = session.get(Proof, proof_id)
        assert proof.digest == hashlib.sha256(image.content).hexdigest()
        assert proof.used_by == prepared["source"]["id"]
        version = parcel.version
    release = env.post("/operations/parcels/DEMO-002/commands", {
        "event_id": str(uuid.uuid4()), "expected_version": version, "action": "release",
        "occurred_at": datetime.now(UTC).isoformat(), "destination": "DEMO-T12",
    }, "superviseur")
    assert release.status_code == 409 and "blocage actif" in release.json()["detail"]
