"""P22: private, versioned human corrections, separate from parcel/claim authority."""

import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, inspect, select

from operations.main import build_app
from parcel_core.app import create_app
from parcel_core.auth import demo_token
from parcel_core.database import (
    Access,
    Base,
    Constraint,
    ExceptionCase,
    Outbox,
    Parcel,
    ParcelEvent,
    Proof,
    QualityCase,
    QualityCommand,
    engine_for,
    now,
    sessions_for,
)
from parcel_core.manage import grant_sql_permissions, migrate, prepare_quality_schema, seed
from parcel_core.settings import Settings

ROOT = "/operations/quality/cases"


@pytest.fixture
def quality(tmp_path):
    settings = Settings(
        auth_mode="demo", demo_secret="s" * 48, maps_mode="fixture",
        database_url="sqlite:///" + str(tmp_path / "quality.db"),
    )
    engine = engine_for(settings)
    migrate(engine)
    with sessions_for(engine)() as session:
        session.add_all([Parcel(id="A", warehouse="DEPOT-A"),
                         Parcel(id="B", warehouse="DEPOT-B")])
        session.flush()
        session.add_all([
            Access(subject=actor, kind="warehouse", resource="DEPOT-A")
            for actor in ["demo-support", "demo-tour"]
        ] + [
            ParcelEvent(id="source-A", parcel_id="A", action="inspect", actor="inspector",
                        occurred_at=now(), data={"condition": "Anomalie"}),
            ParcelEvent(id="source-B", parcel_id="B", action="inspect", actor="other",
                        occurred_at=now(), data={}),
            Proof(id="proof-A", parcel_id="A", actor="inspector", digest="a" * 64,
                  media_type="image/jpeg", purpose="inspect"),
            Constraint(id="blocked", parcel_id="A", reason="Avarie", source="Contrôle"),
            ExceptionCase(id="damage-A", parcel_id="A", kind="Avarie", owner="atelier",
                          next_action="Instruire P16", due_at=now() + timedelta(days=1)),
            ExceptionCase(id="claim-delay-A", parcel_id="A", kind="Indemnisation",
                          owner="support", next_action="Instruire P15",
                          due_at=now() + timedelta(days=1)),
        ])
        session.commit()
    with TestClient(build_app(settings, engine)) as client:
        env = SimpleNamespace(client=client, engine=engine, settings=settings)
        env.headers = lambda actor="support": {
            "Authorization": "Bearer " + demo_token(settings, actor),
        }
        env.post = lambda path, body, actor="support": client.post(
            path, json=body, headers=env.headers(actor),
        )
        env.get = lambda path, actor="support": client.get(path, headers=env.headers(actor))
        yield env


def create_body(**overrides):
    return {
        "event_id": str(uuid.uuid4()), "expected_version": 0, "parcel_id": "A",
        "source": {"kind": "event", "id": "source-A"},
        "finding": "Emballage déchiré observé", "scope": "Colis A ; contenu non vérifié",
        "owner": "Responsable dépôt démo", "next_action": "Instruire une hypothèse",
        "due_at": (datetime.now(UTC) + timedelta(days=1)).isoformat(), **overrides,
    }


def create(env, **overrides):
    response = env.post(ROOT, create_body(**overrides))
    assert response.status_code == 200, response.text
    return ROOT + "/" + response.json()["id"]


def command(env, path, action, actor="support", **overrides):
    version = env.get(path, actor).json()["version"]
    return env.post(path + "/commands", {
        "event_id": str(uuid.uuid4()), "expected_version": version, "action": action,
        "note": "Déclaration humaine sourcée, pas une conformité légale",
        "next_action": "Revue humaine de la prochaine étape", **overrides,
    }, actor)


def plan(env, path):
    assert command(env, path, "investigate", hypothesis="Cause possible à vérifier").status_code == 200
    assert command(env, path, "plan", corrective_action="Corriger le repérage",
                   criterion="Repérage lisible sur une nouvelle photo").status_code == 200


def execute(env, path):
    plan(env, path)
    assert command(env, path, "execute",
                   evidence={"kind": "event", "id": "source-A"}).status_code == 200


def test_complete_action_is_not_effectiveness_or_release_and_close_requires_controller(quality, caplog):
    path = create(quality)
    assert command(quality, path, "close").status_code == 409
    assert "Quality decision refused actor=demo-support" in caplog.text
    assert "expected_version=1 action=close at=" in caplog.text
    assert command(quality, path, "execute",
                   evidence={"kind": "proof", "id": "proof-A"}).status_code == 409
    execute(quality, path)
    assert command(quality, path, "close").status_code == 409
    verification = {"evidence": {"kind": "proof", "id": "proof-A"}, "outcome": "passed"}
    assert command(quality, path, "verify", **verification).status_code == 403
    assert command(quality, path, "verify", "superviseur", **verification).status_code == 200
    assert command(quality, path, "close").status_code == 403
    assert command(quality, path, "close", "superviseur").json()["status"] == "closed"
    release = quality.post("/operations/parcels/A/commands", {
        "event_id": str(uuid.uuid4()), "expected_version": 1, "action": "release",
        "occurred_at": datetime.now(UTC).isoformat(), "destination": "DEMO-TRUCK",
    }, "superviseur")
    assert release.status_code == 409 and "blocage actif" in release.json()["detail"]
    view = quality.get(path).json()
    assert view["cycle"]["executed_by"] != view["cycle"]["verified_by"]
    assert view["compliance_status"] == "À instruire"
    assert quality.get(path).headers["cache-control"] == "no-store"
    assert view["source"]["actor"] == "inspector"
    with sessions_for(quality.engine)() as session:
        assert session.get(Constraint, ("blocked", "A")).active
        assert session.get(Parcel, "A").version == 1
        assert session.get(Parcel, "A").stage == "Prise en charge"
        assert {case.status for case in session.scalars(select(ExceptionCase))} == {"Ouvert"}
        assert session.scalar(select(func.count()).select_from(Outbox)) == 0
        assert session.scalar(select(func.count()).select_from(ParcelEvent)) == 2
        assert session.get(Proof, "proof-A").used_by is None


def test_unknown_failed_recurrence_reopen_preserve_history_and_reset_criterion(quality):
    path = create(quality)
    execute(quality, path)
    verification = {"evidence": {"kind": "proof", "id": "proof-A"}}
    assert command(quality, path, "verify", "superviseur", outcome="unknown",
                   **verification).json()["status"] == "executed"
    assert command(quality, path, "close", "superviseur").status_code == 409
    assert command(quality, path, "verify", "superviseur", outcome="failed",
                   **verification).json()["status"] == "verification_failed"
    assert command(quality, path, "close", "superviseur").status_code == 409
    assert command(quality, path, "reopen", note="Récurrence constatée").status_code == 200
    view = quality.get(path).json()
    assert "criterion" not in view["cycle"]
    assert any(h["payload"].get("outcome") == "failed" for h in view["history"])
    assert command(quality, path, "plan", corrective_action="Nouvelle correction",
                   criterion="Nouveau contrôle").status_code == 409
    execute(quality, path)
    assert command(quality, path, "verify", "superviseur", outcome="passed",
                   **verification).status_code == 200
    assert command(quality, path, "close", "superviseur").status_code == 200
    assert command(quality, path, "reopen", note="Nouvelle récurrence").status_code == 200
    assert quality.get(path).json()["status"] == "investigating"


def test_exact_idempotence_versions_and_atomic_audit(quality):
    body = create_body()
    first = quality.post(ROOT, body)
    path = ROOT + "/" + first.json()["id"]
    for _ in range(10):
        assert quality.post(ROOT, body).json()["duplicate"]
    assert quality.post(ROOT, {**body, "finding": "Autre fait"}).status_code == 409
    assert quality.post(ROOT, body, "superviseur").status_code == 409
    payload = {
        "event_id": str(uuid.uuid4()), "expected_version": 1, "action": "investigate",
        "note": "Investigation", "next_action": "Préparer", "hypothesis": "Hypothèse",
    }
    assert quality.post(path + "/commands", payload).json()["version"] == 2
    for _ in range(10):
        assert quality.post(path + "/commands", payload).json()["duplicate"]
    assert quality.post(path + "/commands", {**payload, "note": "Autre"}).status_code == 409
    assert quality.post(path + "/commands", {**payload, "event_id": str(uuid.uuid4())}).status_code == 409
    with sessions_for(quality.engine)() as session:
        audit = session.scalars(select(QualityCommand).order_by(QualityCommand.version)).all()
        assert len(audit) == 2
        assert [row.version for row in audit] == [1, 2]
        assert audit[0].evidence["id"] == "source-A"
        assert session.get(QualityCase, body["event_id"]).version == 2


def test_two_writers_have_one_winner_and_one_durable_audit(quality):
    path = create(quality)
    payloads = [{
        "event_id": str(uuid.uuid4()), "expected_version": 1, "action": "investigate",
        "note": "Investigation", "next_action": "Préparer", "hypothesis": f"Hypothèse {i}",
    } for i in range(2)]
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda body: quality.post(path + "/commands", body), payloads))
    assert sorted(result.status_code for result in results) == [200, 409]
    with sessions_for(quality.engine)() as session:
        assert session.scalar(select(func.count()).select_from(QualityCommand)) == 2
        assert session.get(QualityCase, path.rsplit("/", 1)[1]).version == 2


@pytest.mark.parametrize("actor", ["client", "expediteur", "atelier", "chauffeur"])
def test_private_roles_never_see_quality(quality, actor):
    path = create(quality)
    assert quality.get(ROOT, actor).status_code == 403
    assert quality.get(path, actor).status_code == 403
    assert quality.post(ROOT, create_body(), actor).status_code == 403


def test_grant_revocation_rechecked_on_read_command_replay_and_create_replay(quality):
    body = create_body()
    path = ROOT + "/" + quality.post(ROOT, body).json()["id"]
    accepted = {
        "event_id": str(uuid.uuid4()), "expected_version": 1, "action": "investigate",
        "note": "Début d'instruction", "next_action": "Préparer", "hypothesis": "À vérifier",
    }
    assert quality.post(path + "/commands", accepted).status_code == 200
    with sessions_for(quality.engine)() as session:
        session.delete(session.get(Access, ("demo-support", "warehouse", "DEPOT-A")))
        session.commit()
    assert quality.get(ROOT).json()["items"] == []
    assert quality.get(path).status_code == 404
    assert quality.post(ROOT, body).status_code == 404
    assert quality.post(path + "/commands", accepted).status_code == 404
    assert quality.post(path + "/commands", {
        "event_id": str(uuid.uuid4()), "expected_version": 1, "action": "close",
        "note": "Essai", "next_action": "Revue",
    }).status_code == 404


@pytest.mark.parametrize("actor,subject", [
    ("support", "demo-support"), ("superviseur", "demo-tour"),
])
def test_zero_grants_never_becomes_a_global_operational_quality_scope(quality, actor, subject):
    with sessions_for(quality.engine)() as session:
        session.delete(session.get(Access, (subject, "warehouse", "DEPOT-A")))
        session.commit()
    assert quality.get(ROOT, actor).json()["items"] == []
    assert quality.post(ROOT, create_body(), actor).status_code == 404


def test_cross_scope_sources_current_parcel_scope_and_boundaries(quality):
    assert quality.post(ROOT, create_body(source={"kind": "event", "id": "source-B"})).status_code == 404
    assert quality.post(ROOT, create_body(parcel_id="B")).status_code == 404
    path = create(quality)
    plan(quality, path)
    assert command(quality, path, "execute",
                   evidence={"kind": "event", "id": "source-B"}).status_code == 404
    assert quality.get(ROOT + "?limit=101").status_code == 422
    assert quality.get(ROOT + "?offset=-1").status_code == 422
    with sessions_for(quality.engine)() as session:
        session.get(Parcel, "A").warehouse = "DEPOT-B"
        session.commit()
    assert quality.get(path).status_code == 404
    assert quality.get(ROOT).json()["items"] == []


@pytest.mark.parametrize("overrides", [
    {"finding": " "}, {"owner": " "}, {"scope": ""}, {"extra": "ignored?"},
    {"expected_version": True}, {"due_at": "2026-12-16T12:00:00"},
])
def test_strict_creation_validation(quality, overrides):
    assert quality.post(ROOT, create_body(**overrides)).status_code == 422


def test_criteria_cannot_be_added_at_execution_or_source_invented(quality):
    path = create(quality)
    plan(quality, path)
    assert command(quality, path, "execute", criterion="Après coup",
                   evidence={"kind": "event", "id": "source-A"}).status_code == 422
    assert command(quality, path, "execute",
                   evidence={"kind": "parcel", "id": "A"}).status_code == 422
    assert command(quality, path, "execute",
                   evidence={"kind": "proof", "id": "inventée"}).status_code == 404


def test_current_evidence_is_rechecked_before_close_and_no_failed_command_is_persisted(quality):
    path = create(quality)
    execute(quality, path)
    assert command(quality, path, "verify", "superviseur", outcome="passed",
                   evidence={"kind": "proof", "id": "proof-A"}).status_code == 200
    with sessions_for(quality.engine)() as session:
        session.delete(session.get(Proof, "proof-A"))
        session.commit()
        case_id = path.rsplit("/", 1)[1]
        version = session.get(QualityCase, case_id).version
        count = session.scalar(select(func.count()).select_from(QualityCommand))
    assert quality.get(path, "superviseur").status_code == 404
    response = quality.post(path + "/commands", {
        "event_id": str(uuid.uuid4()), "expected_version": version, "action": "close",
        "note": "La preuve n'est plus accessible", "next_action": "Revue humaine",
    }, "superviseur")
    assert response.status_code == 404
    with sessions_for(quality.engine)() as session:
        assert session.get(QualityCase, case_id).version == version
        assert session.scalar(select(func.count()).select_from(QualityCommand)) == count


def test_targeted_schema_and_minimal_private_grants_readiness(quality, tmp_path):
    settings = Settings(auth_mode="demo", demo_secret="s" * 48, maps_mode="fixture",
                        database_url="sqlite:///" + str(tmp_path / "schema.db"))
    engine = engine_for(settings)
    Base.metadata.create_all(engine, tables=[Parcel.__table__])
    prepare_quality_schema(engine)
    assert set(inspect(engine).get_table_names()) == {
        "r4t_parcel", "r4t_quality_case", "r4t_quality_command",
    }
    mock = MagicMock()
    mock.dialect.name = "mssql"
    connection = mock.begin.return_value.__enter__.return_value
    connection.scalar.return_value = None
    grant_sql_permissions(mock, {component: str(uuid.uuid4()) for component in [
        "operations", "tracking", "mobility", "collector", "simulator",
    ]})
    statements = [str(call.args[0]) for call in connection.execute.call_args_list]
    grants = [statement for statement in statements if "r4t_quality_" in statement]
    assert len(grants) == 2
    assert all("TO [r4t-operations]" in statement for statement in grants)
    assert any("GRANT SELECT, INSERT, UPDATE" in statement and "r4t_quality_case" in statement for statement in grants)
    assert any("GRANT SELECT, INSERT ON" in statement and "r4t_quality_command" in statement for statement in grants)
    QualityCommand.__table__.drop(quality.engine)
    QualityCase.__table__.drop(quality.engine)
    assert quality.client.get("/readyz").status_code == 503
    for component in ["tracking", "mobility", "collector", "simulator", "identity"]:
        with TestClient(create_app(component, quality.settings, quality.engine)) as client:
            assert client.get("/readyz").status_code == 200


def test_standard_local_demo_seed_makes_private_cycle_usable_but_revocation_still_applies(tmp_path):
    settings = Settings(
        auth_mode="demo", demo_secret="s" * 48, maps_mode="fixture",
        database_url="sqlite:///" + str(tmp_path / "standard-local-demo.db"),
    )
    engine = engine_for(settings)
    migrate(engine)
    seed(engine, settings)
    with TestClient(build_app(settings, engine)) as client:
        headers = {}
        for profile in ["support", "superviseur", "client"]:
            token = client.post(f"/demo/session/{profile}").json()["access_token"]
            headers[profile] = {"Authorization": f"Bearer {token}"}
        body = create_body(parcel_id="DEMO-001", source={"kind": "parcel", "id": "DEMO-001"})
        response = client.post(ROOT, json=body, headers=headers["support"])
        assert response.status_code == 200
        path = ROOT + "/" + response.json()["id"]
        for profile in ["support", "superviseur"]:
            assert client.get(path, headers=headers[profile]).status_code == 200
            assert len(client.get(ROOT, headers=headers[profile]).json()["items"]) == 1
            assert client.get("/operations/claims", headers=headers[profile]).status_code == 200
        assert client.get(path, headers=headers["client"]).status_code == 403
        with sessions_for(engine)() as session:
            client_grants = session.scalars(select(Access).where(
                Access.subject == "demo-client",
            )).all()
            assert [(grant.kind, grant.resource) for grant in client_grants] == [
                ("parcel", "DEMO-001"),
            ]
            session.add(Parcel(id="NOT-DEMO", warehouse="OTHER-DEPOT"))
            for subject in ["demo-support", "demo-tour"]:
                grant = session.get(Access, (subject, "warehouse", "DEMO-TOURS"))
                assert grant is not None
                session.delete(grant)
            session.commit()
        for profile in ["support", "superviseur"]:
            assert client.get(ROOT, headers=headers[profile]).json()["items"] == []
            assert client.get(path, headers=headers[profile]).status_code == 404
            assert client.post(ROOT, json=body, headers=headers[profile]).status_code == 404


@pytest.mark.parametrize("environment,bindings", [
    ("dev", None), ("local", {}), ("local", {"custom-principal": ("parcel", "DEMO-002")}),
])
def test_seed_does_not_invent_cloud_grants_or_extend_explicit_bindings(tmp_path, monkeypatch,
                                                                    environment, bindings):
    settings = Settings(
        auth_mode="demo", demo_secret="s" * 48, maps_mode="fixture",
        database_url="sqlite:///" + str(tmp_path / "explicit-seed.db"),
    )
    engine = engine_for(settings)
    migrate(engine)
    monkeypatch.setattr("mobility.maps.route", lambda *_: (
        [[0.6848, 47.3941], [0.7200, 47.4100]], 60, "fixture",
    ))
    original = dict(bindings) if bindings is not None else None
    seed(engine, replace(settings, environment=environment), bindings=bindings)
    assert bindings == original
    with sessions_for(engine)() as session:
        grants = [(grant.subject, grant.kind, grant.resource)
                  for grant in session.scalars(select(Access))]
        assert not any(subject in {"demo-support", "demo-tour"} for subject, _, _ in grants)
        if bindings is not None:
            assert set(grants) == {
                (subject, kind, resource) for subject, (kind, resource) in bindings.items()
            }
    with TestClient(build_app(settings, engine)) as client:
        for profile in ["support", "superviseur"]:
            headers = {"Authorization": "Bearer " + demo_token(settings, profile)}
            assert client.get(ROOT, headers=headers).json()["items"] == []
            assert client.post(ROOT, json=create_body(
                parcel_id="DEMO-001", source={"kind": "parcel", "id": "DEMO-001"},
            ), headers=headers).status_code == 404
