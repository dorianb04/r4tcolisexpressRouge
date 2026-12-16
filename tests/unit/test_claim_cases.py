"""Synthetic P15 fixtures, not an evaluation of the inaccessible historical mails."""

import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, func, select
from sqlalchemy.exc import OperationalError

from operations.main import build_app
from parcel_core.app import create_app
from parcel_core.auth import demo_token
from parcel_core.database import (
    Access,
    ClaimAdvisory,
    ClaimCommand,
    ClaimInstruction,
    Constraint,
    ExceptionCase,
    Outbox,
    Parcel,
    ParcelEvent,
    Proof,
    engine_for,
    now,
    sessions_for,
)
from parcel_core.manage import grant_sql_permissions, migrate
from parcel_core.settings import Settings
from tracking.main import build_app as tracking_app

CASE = "claim-delay-SYNTH-001"
PATH = f"/operations/claims/{CASE}"


def synthetic_app(database_url="sqlite:///:memory:"):
    settings = Settings(
        auth_mode="demo", demo_secret="s" * 48, maps_mode="fixture",
        database_url=database_url,
    )
    engine = engine_for(settings)
    migrate(engine)
    with sessions_for(engine)() as session:
        session.add_all([
            Parcel(id="SYNTH-001", warehouse="DEPOT-A", contract_due=now() - timedelta(hours=2)),
            Parcel(id="SYNTH-002", warehouse="DEPOT-B", contract_due=now() - timedelta(hours=2)),
            Access(subject="demo-client", kind="parcel", resource="SYNTH-001"),
            Access(subject="demo-sender", kind="parcel", resource="SYNTH-002"),
            Access(subject="demo-support", kind="warehouse", resource="DEPOT-A"),
            Access(subject="demo-tour", kind="parcel", resource="SYNTH-001"),
        ])
        session.commit()
    app = build_app(settings, engine)
    app.router.routes.extend(r for r in tracking_app(settings, engine).router.routes
                             if r.path.startswith("/tracking/"))
    return SimpleNamespace(app=app, settings=settings, engine=engine)


@pytest.fixture
def claims(tmp_path):
    env = synthetic_app("sqlite:///" + str(tmp_path / "claims.db"))
    with TestClient(env.app) as client:
        env.client = client
        env.headers = lambda actor: {
            "Authorization": "Bearer " + demo_token(env.settings, actor),
        }
        env.get = lambda path=PATH, actor="support": client.get(path, headers=env.headers(actor))
        env.post = lambda path, body=None, actor="support": client.post(
            path, json=body or {}, headers=env.headers(actor),
        )
        assert env.post("/operations/parcels/SYNTH-001/delay-claim", actor="client").status_code == 200
        assert env.post("/operations/parcels/SYNTH-002/delay-claim",
                        actor="expediteur").status_code == 200
        yield env


def payload(action, version, **overrides):
    return {
        "event_id": str(uuid.uuid4()), "expected_version": version, "action": action,
        "note": "Instruction synthétique interne, jamais un message client.",
        "due_at": (datetime.now(UTC) + timedelta(days=2)).isoformat()
        if action in {"assign", "investigate", "escalate", "reopen"} else None,
        **overrides,
    }


def command(claims, action, actor="support", **overrides):
    version = claims.get(actor=actor).json()["version"]
    return claims.post(PATH + "/commands", payload(action, version, **overrides), actor)


def prepare(claims):
    assert command(claims, "assign").status_code == 200
    assert command(claims, "prepare").status_code == 200


def publish(claims):
    prepare(claims)
    assert command(claims, "approve", actor="superviseur").status_code == 200
    assert command(claims, "simulate").status_code == 200


def confirm(claims, actor="client", **overrides):
    version = claims.get().json()["version"]
    return claims.post("/operations/parcels/SYNTH-001/delay-claim/confirmation", {
        "event_id": str(uuid.uuid4()), "expected_version": version, "information_only": True,
        **overrides,
    }, actor)


def confirm_delivery(claims, *, valid_proof=True):
    with sessions_for(claims.engine)() as session:
        parcel = session.get(Parcel, "SYNTH-001")
        parcel.stage = "Livré"
        proof_id = str(uuid.uuid4())
        session.add(Proof(
            id=proof_id, parcel_id=parcel.id, actor="synthetic-driver",
            digest="a" * 64, media_type="image/png", purpose="deliver",
            used_by="synthetic-delivery" if valid_proof else None,
        ))
        session.add(ParcelEvent(
            id="synthetic-delivery", parcel_id=parcel.id, actor="synthetic-driver",
            action="deliver", occurred_at=now(), data={"proof_id": proof_id},
        ))
        session.commit()


def test_scope_and_non_claim_ids_are_checked_before_reads_and_writes(claims):
    assert [item["id"] for item in claims.get("/operations/claims").json()] == [CASE]
    assert claims.get("/operations/claims").headers["cache-control"] == "no-store"
    assert claims.get().headers["cache-control"] == "no-store"
    for actor in ["client", "expediteur", "atelier", "chauffeur"]:
        assert claims.get("/operations/claims", actor).status_code == 403
        assert claims.get(actor=actor).status_code == 403
        assert claims.post(PATH + "/commands", payload("assign", 0), actor).status_code == 403
    hidden = "/operations/claims/claim-delay-SYNTH-002"
    for actor in ["support", "superviseur"]:
        assert claims.get(hidden, actor).status_code == 404
        assert claims.post(hidden + "/commands", payload("assign", 0), actor).status_code == 404
    with sessions_for(claims.engine)() as session:
        session.add(ExceptionCase(
            id="damage-synthetic", parcel_id="SYNTH-001", kind="Avarie", owner="DEPOT-A",
            next_action="Faire expertiser", due_at=now(),
        ))
        session.delete(session.get(Access, ("demo-support", "warehouse", "DEPOT-A")))
        session.commit()
    assert claims.get("/operations/claims").json() == []
    assert claims.get().status_code == 404
    assert claims.get("/operations/claims/damage-synthetic", "superviseur").status_code == 404


@pytest.mark.parametrize("kind,resource,allowed", [
    ("parcel", "SYNTH-001", True), ("parcel", "SYNTH-002", False),
    ("warehouse", "DEPOT-A", True), ("warehouse", "DEPOT-B", False),
    ("tour", "SYNTH-TOUR", True), ("tour", "OTHER-TOUR", False),
])
def test_support_grants_are_explicit_and_never_implicit_global(claims, kind, resource, allowed):
    with sessions_for(claims.engine)() as session:
        session.delete(session.get(Access, ("demo-support", "warehouse", "DEPOT-A")))
        session.add(Access(subject="demo-support", kind=kind, resource=resource))
        session.get(Parcel, "SYNTH-001").last_tour = "SYNTH-TOUR"
        session.commit()
    assert claims.get().status_code == (200 if allowed else 404)


def test_idempotence_replays_exact_result_and_rejects_changed_payload_actor_or_case(claims):
    body = payload("assign", 0)
    first = claims.post(PATH + "/commands", body)
    assert first.status_code == 200, first.text
    assert first.json()["version"] == 1
    assert claims.post(PATH + "/commands", body).json() == {**first.json(), "duplicate": True}
    assert claims.post(PATH + "/commands", {**body, "note": "Autre motif"}).status_code == 409
    assert claims.post(PATH + "/commands", body, "superviseur").status_code == 409
    with sessions_for(claims.engine)() as session:
        session.add(Access(subject="demo-support", kind="parcel", resource="SYNTH-002"))
        session.commit()
    assert claims.post("/operations/claims/claim-delay-SYNTH-002/commands", body).status_code == 409
    assert claims.post(PATH + "/commands", payload("investigate", 0)).status_code == 409
    with sessions_for(claims.engine)() as session:
        assert session.scalar(select(func.count()).select_from(ClaimCommand)) == 1
        assert session.scalar(select(func.count()).select_from(Outbox).where(
            Outbox.kind == "delay.claim.changed",
        )) == 1
        assert session.get(ExceptionCase, CASE).owner == "demo-support"


@pytest.mark.parametrize("change", [
    {"due_at": None}, {"due_at": "2020-01-01T10:00:00Z"},
    {"due_at": "2027-01-01T10:00:00"}, {"note": "   "},
    {"response": "Nous vous remboursons 100 euros"},
    {"facts": [{"delivery_proof_verified": True}]},
])
def test_invalid_commands_and_injected_evidence_never_persist(claims, change):
    assert claims.post(PATH + "/commands", payload("assign", 0, **change)).status_code == 422
    assert claims.get().json()["version"] == 0
    assert claims.get().json()["history"] == []


def test_assignee_review_and_impossible_transitions_are_enforced(claims):
    assert command(claims, "prepare").status_code == 409
    assert command(claims, "assign").status_code == 200
    assert command(claims, "assign", actor="superviseur").status_code == 409
    assert command(claims, "prepare", actor="superviseur").status_code == 403
    assert command(claims, "simulate").status_code == 409
    assert command(claims, "close").status_code == 409
    assert command(claims, "prepare").status_code == 200
    assert command(claims, "approve").status_code == 403
    assert command(claims, "approve", actor="superviseur").status_code == 200
    assert command(claims, "simulate", actor="superviseur").status_code == 403
    assert command(claims, "simulate").status_code == 200
    assert command(claims, "close").status_code == 409
    assert claims.get().json()["status"] == "Réponse simulée"


def test_tour_cannot_approve_own_draft(claims):
    assert command(claims, "assign", actor="superviseur").status_code == 200
    assert command(claims, "prepare", actor="superviseur").status_code == 200
    assert command(claims, "approve", actor="superviseur").status_code == 403


@pytest.mark.parametrize("phase", ["approve", "simulate", "confirm", "close"])
def test_changed_server_facts_invalidate_review_transmission_and_closure(claims, phase):
    confirm_delivery(claims)
    prepare(claims)
    if phase in {"simulate", "confirm", "close"}:
        assert command(claims, "approve", actor="superviseur").status_code == 200
    if phase in {"confirm", "close"}:
        assert command(claims, "simulate").status_code == 200
    if phase == "close":
        assert confirm(claims).status_code == 200
    with sessions_for(claims.engine)() as session:
        session.get(Parcel, "SYNTH-001").condition = "Anomalie"
        session.commit()
    actor = "superviseur" if phase == "approve" else "support"
    response = confirm(claims) if phase == "confirm" else command(claims, phase, actor=actor)
    assert response.status_code == 409
    assert command(claims, "investigate").status_code == 200
    assert claims.get().json()["approved_by"] is None
    assert claims.get().json()["draft"] is None


@pytest.mark.parametrize("valid_proof,blocked", [(False, False), (True, True)])
def test_delivered_label_or_active_constraint_does_not_prove_resolution(
    claims, valid_proof, blocked,
):
    confirm_delivery(claims, valid_proof=valid_proof)
    if blocked:
        with sessions_for(claims.engine)() as session:
            session.add(Constraint(
                id="synthetic-recall", parcel_id="SYNTH-001", source="Exercice", reason="Rappel",
            ))
            session.commit()
    publish(claims)
    assert confirm(claims).status_code == 409
    assert command(claims, "close").status_code == 409


def test_full_synthetic_flow_has_durable_evidence_and_safe_customer_projection(claims):
    confirm_delivery(claims)
    publish(claims)
    client_path = "/tracking/parcels/SYNTH-001"
    public = claims.get(client_path, "client").json()["delay_claim"]["request"]
    assert public["status"] == "Réponse simulée" and public["simulated"]
    assert "RÉPONSE SIMULÉE" in public["response"]
    assert "sans IA" in public["response"] and "Aucun remboursement accordé" in public["response"]
    assert "Instruction synthétique interne" not in str(public)
    assert "demo-support" not in str(public) and "synthetic-driver" not in str(public)
    assert "assignee" not in public and "history" not in public
    assert claims.get(client_path, "expediteur").status_code == 404
    assert command(claims, "close").status_code == 409
    assert confirm(claims).status_code == 200
    after_confirmation = claims.get(client_path, "client").json()
    assert after_confirmation["delay_claim"]["request"]["status"] == "Résolution confirmée"
    assert after_confirmation["delay_claim"]["request"]["financial_status"] == "À instruire"
    assert after_confirmation["exceptions"][0]["kind"] == "Indemnisation"
    assert after_confirmation["exceptions"][0]["status"] == "À instruire"
    assert command(claims, "close").status_code == 200
    detail = claims.get().json()
    assert detail["status"] == "Volet factuel clos" and detail["version"] == 6
    assert detail["financial_status"] == "Décision requise"
    assert [item["version"] for item in detail["history"]] == [1, 2, 3, 4, 5, 6]
    closure = detail["history"][-1]
    assert any(f.get("delivery_proof_verified") for f in closure["evidence"]["facts"])
    assert closure["evidence"]["approved_by"] == "demo-tour"
    closed = claims.get(client_path, "client").json()
    assert closed["delay_claim"]["request"]["status"] == "Volet factuel clos"
    assert closed["delay_claim"]["request"]["financial_status"] == "Décision requise"
    assert closed["exceptions"][0]["status"] == "Décision requise"
    assert "aucune décision financière" in closed["next_action"]
    assert command(claims, "reopen", note="Contestation synthétique").status_code == 200
    reopened = claims.get().json()
    assert reopened["status"] == "En enquête" and len(reopened["history"]) == 7
    assert reopened["history"][-2]["evidence"]["draft"]["text"] == public["response"]


def test_escalation_has_owner_due_reason_and_is_not_resolved(claims):
    assert command(claims, "assign").status_code == 200
    assert command(claims, "escalate", note="Contrat inconnu : décision humaine requise").status_code == 200
    detail = claims.get().json()
    assert detail["status"] == "Transmis" and detail["assignee"] == "demo-support"
    assert detail["due_at"] and detail["history"][-1]["note"].startswith("Contrat inconnu")
    assert command(claims, "close").status_code == 409
    assert command(claims, "reopen").status_code == 200


def test_customer_confirmation_is_requester_only_explicit_versioned_and_idempotent(claims):
    confirm_delivery(claims)
    publish(claims)
    assert confirm(claims, actor="support").status_code == 403
    assert command(claims, "confirm").status_code == 403
    with sessions_for(claims.engine)() as session:
        session.add(Access(subject="demo-sender", kind="parcel", resource="SYNTH-001"))
        session.commit()
    assert confirm(claims, actor="expediteur").status_code == 404
    assert confirm(claims, information_only=False).status_code == 422
    assert confirm(claims, expected_version=1).status_code == 409
    event_id = str(uuid.uuid4())
    response = confirm(claims, event_id=event_id)
    assert response.status_code == 200
    assert response.json()["financial_status"] == "À instruire"
    duplicate = confirm(claims, event_id=event_id, expected_version=4)
    assert duplicate.json() == {**response.json(), "duplicate": True}
    assert confirm(claims, event_id=event_id).status_code == 409
    assert claims.get().json()["history"][-1]["actor"] == "demo-client"


@pytest.mark.parametrize("initial", [True, False])
def test_interleaved_writers_reject_loser_without_partial_audit_or_outbox(
    claims, monkeypatch, initial,
):
    import operations.claims as module

    if not initial:
        assert command(claims, "assign").status_code == 200
    original = module.facts_for
    called = False

    def competing_writer(session, parcel):
        nonlocal called
        if not called:
            called = True
            action = "assign" if initial else "investigate"
            actor = "superviseur" if initial else "support"
            assert command(claims, action, actor=actor).status_code == 200
        return original(session, parcel)

    monkeypatch.setattr(module, "facts_for", competing_writer)
    body = payload("assign" if initial else "prepare", 0 if initial else 1)
    assert claims.post(PATH + "/commands", body).status_code == 409
    monkeypatch.setattr(module, "facts_for", original)
    detail = claims.get().json()
    assert detail["version"] == (1 if initial else 2)
    assert detail["status"] == "En enquête"
    assert detail["draft"] is None
    with sessions_for(claims.engine)() as session:
        assert session.get(ClaimCommand, body["event_id"]) is None
        assert session.scalar(select(func.count()).select_from(Outbox).where(
            Outbox.kind == "delay.claim.changed",
        )) == (1 if initial else 2)


def test_new_table_grants_are_minimal_and_audit_is_append_only(monkeypatch):
    engine = MagicMock()
    engine.dialect.name = "mssql"
    monkeypatch.setattr("parcel_core.manage.ensure_sql_principal", lambda *args: None)
    grant_sql_permissions(engine, {
        component: str(uuid.uuid4())
        for component in ["operations", "mobility", "tracking", "collector", "simulator"]
    })
    statements = [str(call.args[0]) for call in engine.begin().__enter__().execute.call_args_list]
    assert {statement for statement in statements if "r4t_claim_" in statement} == {
        "GRANT SELECT, INSERT, UPDATE ON OBJECT::dbo.[r4t_claim_instruction] TO [r4t-operations]",
        "GRANT SELECT, INSERT ON OBJECT::dbo.[r4t_claim_command] TO [r4t-operations]",
        "GRANT SELECT, INSERT ON OBJECT::dbo.[r4t_claim_advisory] TO [r4t-operations]",
        "GRANT SELECT ON OBJECT::dbo.[r4t_claim_instruction] TO [r4t-tracking]",
    }


@pytest.mark.parametrize("component,readable", [
    ("operations", {"r4t_claim_instruction", "r4t_claim_command", "r4t_claim_advisory"}),
    ("tracking", {"r4t_claim_instruction"}),
    ("mobility", set()),
    ("collector", set()),
    ("simulator", set()),
])
def test_readiness_only_reads_claim_tables_granted_to_its_component(claims, component, readable):
    observed = set()

    def enforce_grants(connection, cursor, statement, parameters, context, executemany):
        for table in ("r4t_claim_instruction", "r4t_claim_command", "r4t_claim_advisory"):
            if table in statement:
                observed.add(table)
                if table not in readable:
                    raise OperationalError(statement, parameters, PermissionError("SELECT denied"))

    event.listen(claims.engine, "before_cursor_execute", enforce_grants)
    try:
        client = TestClient(create_app(component, claims.settings, claims.engine))
        response = client.get("/readyz")
        assert response.status_code == 200, response.text
        assert observed == readable
    finally:
        event.remove(claims.engine, "before_cursor_execute", enforce_grants)


@pytest.mark.parametrize("component,table", [
    ("operations", ClaimInstruction.__table__),
    ("operations", ClaimCommand.__table__),
    ("operations", ClaimAdvisory.__table__),
    ("tracking", ClaimInstruction.__table__),
])
@pytest.mark.parametrize("failure", ["missing", "denied"])
def test_readiness_still_fails_explicitly_for_required_claim_table(
    claims, component, table, failure,
):
    def deny_required(connection, cursor, statement, parameters, context, executemany):
        if table.name in statement:
            raise OperationalError(statement, parameters, PermissionError("SELECT denied"))

    if failure == "missing":
        table.drop(claims.engine)
    else:
        event.listen(claims.engine, "before_cursor_execute", deny_required)
    try:
        client = TestClient(create_app(component, claims.settings, claims.engine))
        response = client.get("/readyz")
        assert response.status_code == 503
        assert response.json() == {"detail": "Persistance indisponible"}
    finally:
        if failure == "denied":
            event.remove(claims.engine, "before_cursor_execute", deny_required)
