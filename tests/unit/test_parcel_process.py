import io
import json
import runpy
import uuid
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import jwt
import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import event, func, select
from sqlalchemy.dialects import mssql

from mobility.main import build_app as mobility_app
from mobility.maps import parse_route
from operations.main import build_app as operations_app
from parcel_core.auth import demo_token
from parcel_core.database import (
    Access,
    Constraint,
    ExceptionCase,
    Incident,
    Outbox,
    Parcel,
    ParcelEvent,
    Position,
    engine_for,
    now,
    sessions_for,
)
from parcel_core.manage import migrate, seed
from parcel_core.settings import Settings
from parcel_core.worker import ingest_incidents, publish_positions, purge_positions
from tracking.main import build_app as tracking_app

photo_buffer = io.BytesIO()
Image.new("RGB", (2, 2), "white").save(photo_buffer, format="PNG")
PHOTO = photo_buffer.getvalue()


class Demo:
    def __init__(self, client, settings, engine):
        self.client, self.settings, self.engine = client, settings, engine

    def headers(self, profile):
        return {"Authorization": "Bearer " + demo_token(self.settings, profile)}

    def get(self, path, actor="superviseur"):
        return self.client.get(path, headers=self.headers(actor))

    def post(self, path, body=None, actor="superviseur"):
        return self.client.post(path, json=body or {}, headers=self.headers(actor))

    def detail(self, parcel="DEMO-001", actor="superviseur"):
        return self.get(f"/tracking/parcels/{parcel}", actor).json()

    def command(self, action, actor="atelier", parcel="DEMO-001", **overrides):
        body = {
            "event_id": str(uuid.uuid4()),
            "expected_version": self.detail(parcel)["version"],
            "action": action,
            "occurred_at": datetime.now(UTC).isoformat(),
            **overrides,
        }
        return self.post(f"/operations/parcels/{parcel}/commands", body, actor)

    def load(self, parcel="DEMO-001"):
        for action in ["receive", "inspect"]:
            assert self.command(action, parcel=parcel).status_code == 200
        assert (
            self.command(
                "release", parcel=parcel, destination="DEMO-T12", tour="DEMO-TOUR"
            ).status_code
            == 200
        )
        assert (
            self.command(
                "load", actor="chauffeur", parcel=parcel, truck="DEMO-T12", tour="DEMO-TOUR"
            ).status_code
            == 200
        )

    def proof(self, purpose="deliver", parcel="DEMO-001", actor="chauffeur"):
        response = self.client.post(
            f"/operations/parcels/{parcel}/proofs?purpose={purpose}",
            files={"file": ("preuve.png", PHOTO, "image/png")},
            headers=self.headers(actor),
        )
        assert response.status_code == 200, response.text
        return response.json()["id"]

    def recall(self, **overrides):
        body = {
            "reference": "RECALL-01",
            "parcels": ["DEMO-001"],
            "reason": "Rappel fictif",
            "source": "Exercice",
            "owner": "Tour de contrôle",
            "due_at": datetime.now(UTC).isoformat(),
            **overrides,
        }
        return self.post("/operations/recalls", body)


@pytest.fixture
def demo(tmp_path):
    settings = Settings(
        auth_mode="demo",
        demo_secret="s" * 48,
        maps_mode="fixture",
        database_url="sqlite:///:memory:",
        proof_directory=str(tmp_path),
    )
    engine = engine_for(settings)
    migrate(engine)
    seed(engine, settings)
    app = operations_app(settings, engine)
    for service in [tracking_app(settings, engine), mobility_app(settings, engine)]:
        app.router.routes.extend(
            r for r in service.router.routes if r.path.startswith(("/tracking/", "/mobility/"))
        )
    with TestClient(app) as client:
        yield Demo(client, settings, engine)


def test_s1_custody_then_delivery_requires_distinct_receipt_and_private_proof(demo):
    assert demo.command("release", destination="DEMO-T12").status_code == 409
    demo.load()
    assert demo.command("deliver", actor="chauffeur").status_code == 422
    proof = demo.proof()
    response = demo.command("deliver", actor="chauffeur", proof_id=proof)
    assert response.status_code == 200
    detail = demo.detail(actor="client")
    assert detail["stage"] == "Livré"
    assert len(detail["events"]) == 5
    assert all("actor" not in event and "data" not in event for event in detail["events"])
    assert "holder" not in detail and "truck" not in detail
    path = f"/operations/parcels/DEMO-001/proofs/{proof}"
    assert demo.get(path, "client").status_code == 403
    stored = demo.get(path, "chauffeur")
    assert stored.content == PHOTO and stored.headers["cache-control"] == "no-store"
    assert demo.detail(actor="chauffeur")["stage"] == "Livré"


def test_declaration_is_persistent_idempotent_and_requires_control_before_tour(demo):
    body = {"event_id": str(uuid.uuid4()), "parcel_id": "DEMO-NEW-001",
            "warehouse": "DEMO-TOURS", "destination": "Destination fictive",
            "tour": "DEMO-TOUR"}
    assert demo.post("/operations/parcels", body, "chauffeur").status_code == 403
    assert demo.post("/operations/parcels", body).status_code == 201
    assert demo.post("/operations/parcels", body).json()["duplicate"] is True
    detail = demo.detail("DEMO-NEW-001")
    assert detail["stage"] == "Prise en charge" and detail["tour"] is None
    planned = demo.get("/operations/parcels/DEMO-NEW-001/planned-route").json()
    assert planned == {"tour": "DEMO-TOUR", "truck": "DEMO-T12"}
    assert demo.command("load", parcel="DEMO-NEW-001", actor="superviseur",
                        truck="DEMO-T12", tour="DEMO-TOUR").status_code == 409
    demo.load("DEMO-NEW-001")
    assert demo.detail("DEMO-NEW-001")["tour"] == "DEMO-TOUR"


def test_real_journey_queries_use_sql_server_compatible_predicates_and_ordering(demo):
    statements = []

    def record(connection, clause, multiparams, params, execution_options):
        statements.append(str(clause.compile(dialect=mssql.dialect())))

    event.listen(demo.engine, "before_execute", record)
    try:
        demo.load()
        assert demo.get("/tracking/parcels").status_code == 200
    finally:
        event.remove(demo.engine, "before_execute", record)
    assert statements
    assert not any(" IS 1" in statement or " IS 0" in statement for statement in statements)
    assert any("ORDER BY CASE WHEN" in statement for statement in statements)


def test_inspection_can_attach_an_optional_private_photo_without_reusing_another_proof(demo):
    assert demo.command("receive").status_code == 200
    wrong_purpose = demo.proof(purpose="deliver", actor="atelier")
    assert demo.command("inspect", proof_id=wrong_purpose).status_code == 422
    proof = demo.proof(purpose="inspect", actor="atelier")
    assert demo.command("inspect", proof_id=proof).status_code == 200
    assert demo.detail()["events"][-1]["data"]["proof_id"] == proof
    assert demo.command("inspect", proof_id=proof).status_code == 422
    assert demo.get(f"/operations/parcels/DEMO-001/proofs/{proof}", "client").status_code == 403


def test_progress_is_shared_and_never_turns_a_return_into_a_delivery(demo):
    for actor in ["client", "expediteur", "atelier", "superviseur", "support"]:
        steps = demo.detail(actor=actor)["progress"]["steps"]
        assert len(steps) == 5
        assert [step["label"] for step in steps] == [
            "Expédition", "Prise en charge", "Préparation", "Acheminement", "Livraison",
        ]
        assert steps[1]["state"] == "current" and not steps[4]["confirmed"]
    demo.load()
    assert demo.detail(actor="chauffeur")["progress"]["steps"][3]["state"] == "current"
    assert demo.recall().status_code == 200
    assert demo.post("/operations/parcels/DEMO-001/return-instruction", {
        "destination": "DEMO-TOURS", "reason": "Rappel confirmé",
    }).status_code == 200
    steps = demo.detail(actor="client")["progress"]["steps"]
    assert steps[4]["state"] == "interrupted" and not steps[4]["confirmed"]
    assert steps[5]["state"] == "current" and not steps[5]["confirmed"]


def test_delay_inquiry_is_scoped_durable_idempotent_and_not_a_payment(demo):
    path = "/operations/parcels/DEMO-001/delay-claim"
    assert demo.post(path, actor="atelier").status_code == 403
    assert demo.post("/operations/parcels/DEMO-002/delay-claim", actor="client").status_code == 404
    assert demo.post(path, actor="client").status_code == 409
    demo.load()
    with sessions_for(demo.engine)() as session:
        parcel = session.get(Parcel, "DEMO-001")
        parcel.reference_eta, parcel.contract_due = now(), now() + timedelta(days=1)
        session.add(Position(
            id=str(uuid.uuid4()), tour=parcel.tour, truck=parcel.truck, sequence=1,
            latitude=47.4, longitude=0.7, occurred_at=now(),
            eta=parcel.reference_eta + timedelta(minutes=22),
        ))
        session.commit()
    assert demo.detail(actor="client")["delay_claim"]["available"]
    result = demo.post(path, actor="client")
    assert result.status_code == 200 and result.json()["status"] == "À instruire"
    assert demo.post(path, actor="client").json() == {**result.json(), "duplicate": True}
    detail = demo.detail(actor="client")
    assert not detail["delay_claim"]["available"]
    assert detail["delay_claim"]["request"]["id"] == result.json()["id"]
    assert all("actor" not in event and "data" not in event for event in detail["events"])
    with sessions_for(demo.engine)() as session:
        assert session.get(Parcel, "DEMO-001").stage == "Acheminement"
        assert len(session.scalars(select(ExceptionCase).where(
            ExceptionCase.kind == "Indemnisation",
        )).all()) == 1


def test_stale_gps_does_not_open_an_inquiry_but_actual_late_delivery_does(demo):
    demo.load()
    with sessions_for(demo.engine)() as session:
        parcel = session.get(Parcel, "DEMO-001")
        parcel.reference_eta, parcel.contract_due = now(), now() + timedelta(days=1)
        session.add(Position(
            id=str(uuid.uuid4()), tour=parcel.tour, truck=parcel.truck, sequence=1,
            latitude=47.4, longitude=0.7, occurred_at=now() - timedelta(minutes=3),
            eta=now() + timedelta(hours=2),
        ))
        session.commit()
    assert not demo.detail(actor="client")["delay_claim"]["available"]
    assert demo.post("/operations/parcels/DEMO-001/delay-claim", actor="client").status_code == 409
    with sessions_for(demo.engine)() as session:
        session.get(Parcel, "DEMO-001").contract_due = now() - timedelta(minutes=1)
        session.commit()
    assert demo.command("deliver", actor="chauffeur", proof_id=demo.proof()).status_code == 200
    assert demo.detail(actor="client")["delay_claim"]["basis"] == (
        "Livraison après l'échéance contractuelle"
    )


@pytest.mark.parametrize("observation,condition", [
    ("none_visible", "Conforme"), ("crushed", "Anomalie"), ("torn", "Anomalie"),
    ("uncertain", None), ("unusable", None),
    ("none_visible", None),
])
def test_real_vision_contract_is_bound_to_private_photo_and_human_confirmation(
    demo, observation, condition,
):
    from r4t_ai.damage_pilot import Observation, VisionAssessment

    demo.client.app.state.vision = SimpleNamespace(
        assess=MagicMock(return_value=VisionAssessment(
            Observation(observation), 0.96,
            {label.value: 0.96 if label.value == observation else 0.01 for label in Observation},
            condition is not None,
        )),
        deployment="decision",
    )
    assert demo.command("receive").status_code == 200
    proof = demo.proof(purpose="inspect", actor="atelier")
    path = f"/operations/parcels/DEMO-001/proofs/{proof}/assessment"
    assert demo.post(path, actor="client").status_code == 403
    demo.client.app.state.vision.assess.assert_not_called()
    response = demo.post(path, actor="atelier")
    assert response.status_code == 200, response.text
    assessment = response.json()
    assert assessment["condition"] == condition and assessment["advisory_only"]
    assert assessment["model_version"] == "microsoft-decision-1.1"
    assert assessment["confidence"] == 0.96
    assert demo.detail()["condition"] == "Non contrôlé"
    assert demo.post(path, actor="atelier").json() == assessment
    demo.client.app.state.vision.assess.assert_called_once()
    image = demo.client.app.state.vision.assess.call_args.args[0]
    assert image.startswith(b"\xff\xd8\xff")
    assert all("Suggestion IA" not in e["title"] for e in demo.detail(actor="client")["events"])
    wrong = "Anomalie" if condition == "Conforme" else "Conforme"
    assert demo.command(
        "inspect", condition=wrong, proof_id=proof, assessment_id=assessment["id"], note="Contrôle",
    ).status_code == 422
    if condition:
        assert demo.command(
            "inspect", condition=condition, proof_id=proof,
            assessment_id=assessment["id"], note=assessment["comment"],
        ).status_code == 200
        assert demo.detail()["blocked"] == (condition == "Anomalie")
        assert demo.post(path, actor="atelier").status_code == 422


def test_vision_outage_is_explicit_and_never_validates_the_parcel(demo):
    from r4t_ai.damage_pilot import VisionUnavailable

    demo.client.app.state.vision = SimpleNamespace(
        assess=MagicMock(side_effect=VisionUnavailable("Unavailable")), deployment="llm",
    )
    assert demo.command("receive").status_code == 200
    proof = demo.proof(purpose="inspect", actor="atelier")
    result = demo.post(f"/operations/parcels/DEMO-001/proofs/{proof}/assessment", actor="atelier")
    assert result.status_code == 503
    assert demo.detail()["condition"] == "Non contrôlé"
    assert not any(e["title"].startswith("Suggestion IA") for e in demo.detail()["events"])


def test_legacy_llm_assessment_cannot_replace_a_current_decision_photo_result(demo):
    from parcel_core.database import Proof
    from r4t_ai.damage_pilot import Observation, VisionAssessment

    demo.client.app.state.vision = SimpleNamespace(
        assess=MagicMock(return_value=VisionAssessment(
            Observation.NONE_VISIBLE, 0.96,
            {label.value: 0.96 if label == Observation.NONE_VISIBLE else 0.01
             for label in Observation}, True,
        )),
        deployment="decision",
    )
    assert demo.command("receive").status_code == 200
    proof_id = demo.proof(purpose="inspect", actor="atelier")
    legacy_id = f"vision-{proof_id}"
    with sessions_for(demo.engine)() as session:
        proof = session.get(Proof, proof_id)
        parcel = session.get(Parcel, "DEMO-001")
        session.add(ParcelEvent(
            id=legacy_id, parcel_id=parcel.id, action="photo-assessment",
            actor=proof.actor, occurred_at=now(),
            data={"proof_id": proof_id, "parcel_version": parcel.version,
                  "observation": "none_visible", "condition": "Conforme",
                  "model": "llm", "prompt_version": "parcel-packaging-v1"},
        ))
        session.commit()
    result = demo.post(
        f"/operations/parcels/DEMO-001/proofs/{proof_id}/assessment", actor="atelier",
    )
    assert result.status_code == 200
    assert result.json()["id"] != legacy_id
    demo.client.app.state.vision.assess.assert_called_once()
    assert demo.command(
        "inspect", condition="Conforme", proof_id=proof_id, assessment_id=legacy_id,
    ).status_code == 422
    assert demo.detail()["condition"] == "Non contrôlé"
    assert demo.command(
        "inspect", condition="Conforme", proof_id=proof_id,
        assessment_id=result.json()["id"],
    ).status_code == 200


def test_customer_gps_is_only_the_active_parcel_trace_after_loading(demo, monkeypatch):
    monkeypatch.setattr("mobility.main.authorize_map", lambda settings: {"client_id": "test"})
    assert demo.get("/mobility/maps-token", "client").status_code == 403
    assert demo.get("/mobility/parcels/DEMO-001/maps-token", "client").status_code == 409
    assert demo.get("/mobility/parcels/DEMO-002/maps-token", "client").status_code == 404
    demo.load()
    with sessions_for(demo.engine)() as session:
        for sequence, stamp in enumerate([now() - timedelta(minutes=1), now()], 1):
            session.add(Position(
                id=str(uuid.uuid4()), tour="DEMO-TOUR", truck="DEMO-T12", sequence=sequence,
                latitude=47 + sequence / 10, longitude=0.7, occurred_at=stamp, eta=now(),
            ))
        session.commit()
    transport = demo.detail(actor="client")["transport"]
    assert transport["fresh"] and transport["position"] == [0.7, 47.2]
    assert transport["trace"] == [[0.7, 47.2]]
    assert "truck" not in transport and "tour" not in transport
    assert demo.get("/mobility/parcels/DEMO-001/maps-token", "client").status_code == 200
    with sessions_for(demo.engine)() as session:
        for point in session.scalars(select(Position)):
            point.occurred_at -= timedelta(minutes=3)
        session.commit()
    transport = demo.detail(actor="client")["transport"]
    assert not transport["fresh"] and transport["position"] is None
    assert demo.command("deliver", actor="chauffeur", proof_id=demo.proof()).status_code == 200
    assert demo.detail(actor="client")["transport"] is None
    assert demo.get("/mobility/parcels/DEMO-001/maps-token", "client").status_code == 409


def test_control_tower_distinguishes_handover_route_progress_and_actual_deliveries(demo):
    from parcel_core.database import Route

    assert demo.get("/tracking/network", "client").status_code == 403
    assert demo.command("receive").status_code == 200
    assert demo.command("inspect").status_code == 200
    assert demo.command("release", destination="DEMO-T12", tour="DEMO-TOUR").status_code == 200
    graph = demo.get("/tracking/network").json()
    assert graph["links"][0]["awaiting"] == 1
    assert next(n for n in graph["nodes"] if n["label"] == "DEMO-T12")["parcels"] == 0
    assert demo.command("load", actor="chauffeur", truck="DEMO-T12", tour="DEMO-TOUR").status_code == 200
    with sessions_for(demo.engine)() as session:
        route = session.get(Route, "DEMO-TOUR")
        route.progress_seconds, route.completed_at = route.duration_seconds, now()
        session.commit()
    truck = demo.get("/mobility/fleet").json()[0]
    assert truck["progress_percent"] == 100
    assert truck["counts"]["remaining"] == 1 and truck["counts"]["delivered"] == 0
    graph = demo.get("/tracking/network").json()
    assert graph["links"][0]["received"] == 1 and graph["links"][0]["awaiting"] == 0
    assert demo.recall().status_code == 200
    counts = demo.get("/mobility/fleet").json()[0]["counts"]
    assert counts["remaining"] == 0 and counts["blocked"] == 1 and counts["onboard"] == 1


def test_departure_is_not_receipt_and_only_receiver_can_accept_next_workshop(demo):
    with sessions_for(demo.engine)() as session:
        session.add(Access(subject="receiver", kind="warehouse", resource="SECOND"))
        session.commit()
    assert demo.command("receive").status_code == 200
    assert demo.command("inspect").status_code == 200
    assert demo.command("release", destination="SECOND").status_code == 200
    assert demo.detail()["transfers"][0]["received"] is False
    assert demo.command("receive").status_code == 403
    token = jwt.encode(
        {
            "sub": "receiver",
            "roles": ["R4T.Workshop"],
            "aud": "r4t-local",
            "iss": "r4t-local",
            "exp": datetime.now(UTC) + timedelta(hours=1),
        },
        demo.settings.demo_secret,
        algorithm="HS256",
    )
    response = demo.client.post(
        "/operations/parcels/DEMO-001/commands",
        headers={"Authorization": "Bearer " + token},
        json={
            "event_id": str(uuid.uuid4()),
            "expected_version": demo.detail()["version"],
            "action": "receive",
            "occurred_at": datetime.now(UTC).isoformat(),
        },
    )
    assert response.status_code == 200
    assert demo.detail()["warehouse"] == "SECOND"
    assert demo.detail()["condition"] == "Non contrôlé"


@pytest.mark.parametrize("stage", [
    "Expédition", "Préparation", "Acheminement", "Livré", "Retourné", "À réconcilier",
])
def test_workshop_receipt_requires_an_expected_stage_and_handover(demo, stage):
    with sessions_for(demo.engine)() as session:
        session.get(Parcel, "DEMO-001").stage = stage
        session.commit()
    assert not demo.detail(actor="atelier")["can_receive"]
    assert demo.command("receive").status_code == 409
    assert demo.detail()["stage"] == stage


def test_truck_handover_cannot_be_received_as_another_workshop(demo):
    assert demo.detail(actor="atelier")["can_receive"]
    assert demo.command("receive").status_code == 200
    assert not demo.detail(actor="atelier")["can_receive"]
    assert demo.command("inspect").status_code == 200
    assert demo.command(
        "release", destination="DEMO-T12", tour="DEMO-TOUR",
    ).status_code == 200
    assert not demo.detail()["can_receive"]
    assert demo.command("receive", actor="superviseur").status_code == 409
    assert demo.command(
        "load", actor="chauffeur", truck="DEMO-T12", tour="DEMO-TOUR",
    ).status_code == 200


def test_scope_and_roles_cannot_be_chosen_by_the_caller(demo):
    assert demo.get("/tracking/parcels/DEMO-002", "client").status_code == 404
    assert demo.get("/mobility/fleet", "client").status_code == 403
    assert demo.command("receive", actor="client").status_code == 403
    assert (
        demo.command("load", actor="atelier", truck="DEMO-T12", tour="DEMO-TOUR").status_code == 403
    )
    assert demo.get("/tracking/parcels", "chauffeur").json() == []
    assert demo.client.get("/tracking/parcels").status_code == 401
    headers = {
        "Authorization": "Bearer "
        + jwt.encode(
            {
                "sub": "attacker",
                "roles": ["R4T.Tour"],
                "aud": "r4t-local",
                "iss": "r4t-local",
                "exp": datetime.now(UTC) + timedelta(hours=1),
            },
            "wrong" * 10,
            algorithm="HS256",
        )
    }
    assert demo.client.get("/tracking/parcels", headers=headers).status_code == 401


def test_command_replay_conflict_old_version_and_old_event(demo):
    event_id = str(uuid.uuid4())
    occurred = datetime.now(UTC).isoformat()
    body = {
        "event_id": event_id,
        "expected_version": 1,
        "action": "receive",
        "occurred_at": occurred,
    }
    path = "/operations/parcels/DEMO-001/commands"
    assert demo.post(path, body, "atelier").status_code == 200
    assert demo.post(path, body, "atelier").json()["duplicate"] is True
    assert demo.post(path, {**body, "action": "inspect"}, "atelier").status_code == 409
    assert demo.command("inspect", expected_version=1).status_code == 409
    assert (
        demo.command(
            "inspect", occurred_at=(datetime.now(UTC) - timedelta(days=1)).isoformat()
        ).status_code
        == 409
    )
    with sessions_for(demo.engine)() as session:
        assert session.scalar(select(func.count()).select_from(ParcelEvent)) == 1
        assert session.scalar(select(func.count()).select_from(Outbox)) == 1


def test_damage_blocks_loading_even_after_later_conforming_inspection(demo):
    assert demo.command("receive").status_code == 200
    assert demo.command("inspect", condition="Anomalie", note="Déchirure").status_code == 200
    assert demo.command("inspect", condition="Conforme").status_code == 200
    assert demo.command("release", destination="DEMO-T12").status_code == 409
    assert demo.detail()["blocked"] is True


@pytest.mark.parametrize("seconds,expected", [(900, 0), (901, 1), (1320, 1)])
def test_s2_cumulative_reference_delay_strict_threshold_and_no_alert_storm(demo, seconds, expected):
    demo.load()
    with sessions_for(demo.engine)() as session:
        parcel = session.get(Parcel, "DEMO-001")
        session.add(
            Position(
                id=str(uuid.uuid4()),
                tour="DEMO-TOUR",
                truck="DEMO-T12",
                sequence=1,
                longitude=0.68,
                latitude=47.39,
                occurred_at=now(),
                eta=parcel.reference_eta + timedelta(seconds=seconds),
            )
        )
        session.commit()
    assert demo.post("/operations/reconcile").json()["created"] == expected
    assert demo.post("/operations/reconcile").json()["created"] == 0
    assert len(demo.detail()["exceptions"]) == expected


def test_stale_gps_is_not_presented_as_live_eta(demo):
    demo.load()
    with sessions_for(demo.engine)() as session:
        session.add(
            Position(
                id=str(uuid.uuid4()),
                tour="DEMO-TOUR",
                truck="DEMO-T12",
                sequence=1,
                longitude=0.68,
                latitude=47.39,
                occurred_at=now() - timedelta(seconds=121),
                eta=now() + timedelta(days=1),
            )
        )
        session.commit()
    assert demo.post("/operations/reconcile").json()["created"] == 0
    assert demo.detail()["delay_minutes"] is None
    assert demo.get("/mobility/fleet").json()[0]["position"] is None


def test_traffic_replay_and_hold_never_move_the_truck_backwards(demo, monkeypatch):
    import mobility.main as mobility

    stamp = now()
    monkeypatch.setattr(mobility, "now", lambda: stamp)
    assert demo.post("/mobility/routes/DEMO-TOUR/start").status_code == 200
    stamp += timedelta(minutes=5)
    assert demo.post("/mobility/routes/DEMO-TOUR/tick").status_code == 200
    before = demo.get("/mobility/fleet").json()[0]["position"]
    body = {"incident_id": str(uuid.uuid4()), "seconds": 1320}
    assert demo.post("/mobility/routes/DEMO-TOUR/delay", body).status_code == 200
    assert demo.post("/mobility/routes/DEMO-TOUR/delay", body).json()["duplicate"] is True
    assert demo.post("/mobility/routes/DEMO-TOUR/delay", {**body, "seconds": 2}).status_code == 409
    stamp += timedelta(seconds=30)
    assert demo.post("/mobility/routes/DEMO-TOUR/tick").status_code == 200
    assert demo.get("/mobility/fleet").json()[0]["position"] == before
    assert demo.post("/mobility/routes/DEMO-TOUR/tick").json()["duplicate"] is True


def test_replan_is_proposed_then_approved_without_cancelling_the_incident(demo):
    demo.post("/mobility/routes/DEMO-TOUR/start")
    demo.post("/mobility/routes/DEMO-TOUR/tick")
    demo.post(
        "/mobility/routes/DEMO-TOUR/delay", {"incident_id": str(uuid.uuid4()), "seconds": 1320}
    )
    before = demo.get("/mobility/fleet").json()[0]
    proposed = demo.post("/mobility/routes/DEMO-TOUR/proposals", {"reason": "Examiner"}).json()
    assert demo.get("/mobility/fleet").json()[0]["version"] == before["version"]
    path = f"/mobility/proposals/{proposed['id']}/approve"
    assert demo.post(path, actor="support").status_code == 403
    assert demo.post(path).status_code == 200
    assert demo.get("/mobility/fleet").json()[0]["delay_seconds"] == 1320
    assert demo.post(path).status_code == 200


def test_s3_targeted_recall_blocks_delivery_and_requires_approved_proven_return(demo):
    demo.load()
    with sessions_for(demo.engine)() as session:
        session.add(
            ExceptionCase(
                id="older-delay",
                parcel_id="DEMO-001",
                kind="Retard",
                owner="Tour de contrôle",
                next_action="Examiner une alternative",
                due_at=now(),
            )
        )
        session.commit()
    proof = demo.proof()
    assert demo.recall().status_code == 200
    assert demo.detail()["next_action"] == "Ne pas remettre ; attendre l'instruction de retour"
    assert demo.recall().status_code == 200
    assert demo.recall(reason="Contradiction").status_code == 409
    assert demo.command("deliver", actor="chauffeur", proof_id=proof).status_code == 409
    assert not demo.detail("DEMO-002")["blocked"]
    assert demo.command("return", destination="DEMO-TOURS").status_code == 409
    assert (
        demo.post(
            "/operations/parcels/DEMO-001/return-instruction",
            {
                "destination": "DEMO-TOURS",
                "reason": "Retour sous rappel",
            },
        ).status_code
        == 200
    )
    assert demo.detail()["next_action"] == "Exécuter le retour approuvé ; ne pas remettre"
    assert demo.command("return", destination="DEMO-TOURS", proof_id=proof).status_code == 422
    returned = demo.proof("return", actor="atelier")
    assert demo.command("return", destination="DEMO-TOURS", proof_id=returned).status_code == 200
    assert demo.detail()["stage"] == "Retourné" and demo.detail()["blocked"]
    assert demo.detail()["next_action"] == "Ne pas remettre ; traiter les contraintes actives"
    with sessions_for(demo.engine)() as session:
        assert len(session.scalars(select(Constraint)).all()) == 1
        assert (
            session.scalar(select(ExceptionCase).where(ExceptionCase.kind == "Rappel")).status
            == "Résolu"
        )


def test_recall_batch_is_atomic_if_a_parcel_is_unknown(demo):
    assert demo.recall(parcels=["DEMO-001", "NOT-FOUND"]).status_code == 404
    assert demo.detail()["blocked"] is False


def test_cloud_refuses_local_auth_fixture_and_untrusted_gateway():
    settings = Settings(auth_mode="demo", demo_secret="x" * 40, maps_mode="fixture")
    with pytest.raises(ValueError, match="local mode"):
        replace(settings, environment="dev").validate()
    entra = replace(settings, auth_mode="entra", tenant="tenant", audience="audience")
    with pytest.raises(ValueError, match="APIM"):
        replace(entra, environment="dev").validate()
    with pytest.raises(ValueError, match="local-only"):
        replace(entra, environment="dev", gateway_principal_id="gateway").validate()


def test_eventstream_failure_keeps_outbox_and_only_acknowledges_success(demo):
    with sessions_for(demo.engine)() as session:
        session.add(
            Outbox(id=str(uuid.uuid4()), kind="position.simulated", payload={"EventId": "p1"})
        )
        session.commit()
        producer = MagicMock()
        producer.send_batch.side_effect = RuntimeError("Eventstream unavailable")
        with pytest.raises(RuntimeError, match="unavailable"):
            publish_positions(session, "namespace.servicebus.windows.net", "hub", lambda: producer)
        session.rollback()
        assert session.scalar(select(Outbox)).published_at is None
        producer.send_batch.side_effect = None
        assert (
            publish_positions(session, "namespace.servicebus.windows.net", "hub", lambda: producer)
            == 1
        )
        assert (
            publish_positions(session, "namespace.servicebus.windows.net", "hub", lambda: producer)
            == 0
        )


def test_current_azure_maps_geojson_contract_and_fail_closed():
    points, duration = parse_route(
        {
            "features": [
                {
                    "properties": {
                        "type": "RoutePath",
                        "durationInSeconds": 100,
                        "durationTrafficInSeconds": 130,
                    },
                    "geometry": {
                        "type": "MultiLineString",
                        "coordinates": [[[0.68, 47.39], [0.72, 47.41]]],
                    },
                }
            ]
        }
    )
    assert points[0] == [0.68, 47.39] and duration == 130
    with pytest.raises(ValueError, match="no RoutePath"):
        parse_route({"features": []})


def test_corrupt_image_is_not_accepted_as_delivery_evidence(demo):
    demo.load()
    response = demo.client.post(
        "/operations/parcels/DEMO-001/proofs?purpose=deliver",
        headers=demo.headers("chauffeur"),
        files={"file": ("bad.png", b"\x89PNG\r\n\x1a\nnot-an-image", "image/png")},
    )
    assert response.status_code == 422


def test_incident_ingestion_is_idempotent_and_rejects_ambiguous_updates(demo):
    with sessions_for(demo.engine)() as session:
        incident = {"id": "external-1", "description": "Texte libre à qualifier"}
        ingest_incidents(session, {"events": [incident, incident]})
        ingest_incidents(session, [incident])
        assert session.scalar(select(func.count()).select_from(Incident)) == 1
        with pytest.raises(ValueError, match="changed payload"):
            ingest_incidents(session, [{**incident, "description": "Contradiction"}])
        session.rollback()
        assert session.scalar(select(Incident)).payload == incident
        with pytest.raises(TypeError, match="Unsupported"):
            ingest_incidents(session, "invalid response")


def test_entra_gateway_requires_signed_user_jwt_and_pins_object_id_not_client_id(demo, monkeypatch):
    from cryptography.hazmat.primitives.asymmetric import rsa

    from parcel_core import auth

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    tenant = str(uuid.uuid4())
    audience = str(uuid.uuid4())
    gateway = str(uuid.uuid4())
    jwks = MagicMock()
    jwks.get_signing_key_from_jwt.return_value = SimpleNamespace(key=key.public_key())
    monkeypatch.setattr(auth, "jwks", lambda _: jwks)
    settings = replace(
        demo.settings,
        environment="dev",
        auth_mode="entra",
        tenant=tenant,
        audience=audience,
        maps_mode="azure",
        gateway_principal_id=gateway,
    )
    app = tracking_app(settings, demo.engine)
    stamp = datetime.now(UTC)

    def token(**overrides):
        return jwt.encode(
            {
                "iss": f"https://login.microsoftonline.com/{tenant}/v2.0",
                "tid": tenant,
                "aud": audience,
                "oid": "demo-client",
                "ver": "2.0",
                "iat": stamp,
                "exp": stamp + timedelta(minutes=5),
                "scp": "access_as_user",
                "roles": ["R4T.Client"],
                **overrides,
            },
            key,
            algorithm="RS256",
        )

    client = TestClient(app)
    delegated = token()
    gateway_token = token(oid=gateway, scp="", roles=["R4T.Gateway"], azp="different-client-id")
    headers = {
        "Authorization": "Bearer " + gateway_token,
        "X-R4T-User-Authorization": "Bearer " + delegated,
    }
    response = client.get("/tracking/parcels", headers=headers)
    assert response.status_code == 200 and len(response.json()) == 1
    direct = {**headers, "Authorization": "Bearer " + delegated}
    assert client.get("/tracking/parcels", headers=direct).status_code == 403
    forged = {**headers, "Authorization": "Bearer " + token(oid="intruder", azp=gateway)}
    assert client.get("/tracking/parcels", headers=forged).status_code == 403
    assert (
        client.get(
            "/tracking/parcels", headers={"Authorization": "Bearer " + gateway_token}
        ).status_code
        == 401
    )
    for changed in [
        {"aud": "wrong"},
        {"tid": "wrong"},
        {"ver": "1.0"},
        {"exp": stamp - timedelta(seconds=1)},
    ]:
        rejected = {**headers, "X-R4T-User-Authorization": "Bearer " + token(**changed)}
        assert client.get("/tracking/parcels", headers=rejected).status_code == 401


def test_gps_retention_expires_unpublished_payloads_but_preserves_business_audit(demo, caplog):
    with sessions_for(demo.engine)() as session:
        expired = now() - timedelta(days=2)
        session.add(
            Outbox(
                id=str(uuid.uuid4()),
                kind="position.simulated",
                payload={"Latitude": 47.39},
                created_at=expired,
            )
        )
        session.add(
            Outbox(
                id=str(uuid.uuid4()),
                kind="parcel.changed",
                payload={"parcel_id": "DEMO-001"},
                created_at=expired,
            )
        )
        session.add(
            Position(
                id=str(uuid.uuid4()),
                tour="DEMO-TOUR",
                truck="DEMO-T12",
                sequence=1,
                longitude=0.68,
                latitude=47.39,
                occurred_at=expired,
                eta=expired,
            )
        )
        session.commit()
        assert purge_positions(session) == 1
        events = session.scalars(select(Outbox)).all()
        assert {event.kind for event in events} == {"parcel.changed", "telemetry.expired"}
        assert "unpublished GPS" in caplog.text


def test_apim_contracts_match_the_routes_that_will_run_in_the_containers():
    root = Path(__file__).resolve().parents[2]
    generator = runpy.run_path(str(root / "tools" / "export_parcel_openapi.py"))
    for name, actual in generator["contracts"]():
        published = json.loads(
            (root / "infra" / "api" / f"{name}.openapi.json").read_text(encoding="utf-8")
        )
        assert actual == published, f"Regenerate the APIM contract for {name}"


def test_apim_preserves_numeric_bounds_and_fixed_coordinate_pairs():
    root = Path(__file__).resolve().parents[2]
    normalize = runpy.run_path(str(root / "tools" / "export_parcel_openapi.py"))["apim_schema"]
    assert normalize({"exclusiveMinimum": 0.0, "exclusiveMaximum": 100}) == {
        "minimum": 0.0, "exclusiveMinimum": True, "maximum": 100, "exclusiveMaximum": True,
    }
    assert normalize({"minimum": 5, "exclusiveMinimum": 0}) == {"minimum": 5}
    pair = {"type": "array", "prefixItems": [{"type": "number"}] * 2,
            "minItems": 2, "maxItems": 2}
    assert normalize(pair) == {
        "type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": 2,
    }
    assert "prefixItems" in pair
    with pytest.raises(ValueError, match="homogeneous"):
        normalize({"prefixItems": [{"type": "string"}, {"type": "number"}], "maxItems": 2})


def test_apim_binary_upload_uses_openapi_30_format_without_31_annotation():
    root = Path(__file__).resolve().parents[2]
    normalize = runpy.run_path(str(root / "tools" / "export_parcel_openapi.py"))["apim_schema"]
    upload = {
        "type": "string", "format": "binary",
        "contentMediaType": "application/octet-stream", "title": "File",
    }
    assert normalize(upload) == {"type": "string", "format": "binary", "title": "File"}
    assert "contentMediaType" in upload
    with pytest.raises(ValueError, match="binary upload"):
        normalize({"type": "string", "contentMediaType": "image/png"})
