import io
import json
import uuid
from datetime import UTC, date, datetime
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import select

from r4t_notify import (
    AttemptResult,
    Outcome,
    Party,
    UnknownOutcome,
    attempt_from_history_row,
    attempt_from_parcel_event,
    eta_change_from_tracking,
    forecast_changes_from_route_approved,
    parties_from_legacy,
    plan_attempt,
    plan_eta_change,
    route_outbox_item,
    working_day_candidates,
)
from r4t_rules import CalendarNotCovered, WorkingCalendar

NOW = datetime(2026, 12, 21, 9, 0, tzinfo=UTC)
LEA = Party("recipient", email="lea@example.invalid")
DATES = [date(2026, 12, 22), date(2026, 12, 23)]


def parcel_event(note, action="fail"):
    return {
        "id": "4d7c7b8e-6a0e-4c47-9a49-2b1f5d0c1e11", "parcel_id": "DEMO-001",
        "action": action, "actor": "Jean Martin chauffeur",
        "occurred_at": datetime(2026, 12, 21, 8, 30), "recorded_at": datetime(2026, 12, 21, 8, 31),
        "data": {"action": action, "note": note, "truck": "GA-001-AA", "tour": "DEMO-TOUR",
                 "event_id": "4d7c7b8e-6a0e-4c47-9a49-2b1f5d0c1e11"},
    }


@pytest.mark.parametrize("note, outcome", [
    ("Absent", Outcome.ABSENT),
    ("Refus", Outcome.REFUSED),
    ("Accès impossible", Outcome.ACCESS_IMPOSSIBLE),
    ("Adresse incorrecte", Outcome.WRONG_ADDRESS),
    ("Autre", Outcome.OTHER),
    ("Colis endommagé", Outcome.DAMAGED),
    ("acces_impossible", Outcome.ACCESS_IMPOSSIBLE),
])
def test_fail_commands_of_the_operations_service_map_to_structured_outcomes(note, outcome):
    attempt = attempt_from_parcel_event(parcel_event(note), warehouse="DEMO-TOURS")
    assert attempt.outcome is outcome and attempt.parcel_id == "DEMO-001"
    assert attempt.occurred_at == datetime(2026, 12, 21, 8, 30, tzinfo=UTC)


def test_other_parcel_events_are_ignored_and_unknown_reasons_are_never_guessed():
    assert attempt_from_parcel_event(parcel_event("", action="deliver")).outcome is (
        Outcome.DELIVERED
    )
    assert attempt_from_parcel_event(parcel_event("", action="load")) is None
    with pytest.raises(UnknownOutcome, match="examen humain"):
        attempt_from_parcel_event(parcel_event("Le client dormait"))
    with pytest.raises(UnknownOutcome):
        attempt_from_parcel_event(parcel_event(None))


@pytest.mark.parametrize("comment, outcome", [
    ("Destinataire absent : nouvelle presentation a programmer", Outcome.ABSENT),
    ("Destinataire absent : retour au depot, nouvelle livraison a programmer", Outcome.ABSENT),
    ("Acces impossible : nouvelle presentation a programmer", Outcome.ACCESS_IMPOSSIBLE),
    ("Retour expediteur apres refus du destinataire", Outcome.REFUSED),
    ("Retour expediteur", None),
    ("Livraison effectuee", None),
    ("Destinataires absents du depot", None),
    (None, None),
])
def test_historical_comments_map_only_through_versioned_prefixes(comment, outcome):
    row = {"Id": 77, "ColisId": 1204, "C28": "2026-12-12T09:15:00", "C29": comment}
    attempt = attempt_from_history_row(row)
    assert (attempt.outcome if attempt else None) is outcome
    if attempt:
        assert (attempt.parcel_id, attempt.event_id) == ("1204", "historique-77")


def test_outbox_rows_are_routed_and_positions_never_trigger_a_message():
    attempt = route_outbox_item("parcel.changed", {"parcel_id": "DEMO-001", "action": "fail"})
    assert (attempt.handler, attempt.parcel_id) == ("attempt", "DEMO-001")
    assert route_outbox_item("parcel.changed", {"parcel_id": "DEMO-001", "action": "load"}) is None
    replanning = route_outbox_item("route.approved", {"tour": "T", "proposal": "p1", "actor": "a"})
    assert (replanning.handler, replanning.reference) == ("replanning", "p1")
    for kind in ("delay.created", "delay.reopened", "delay.resolved"):
        assert route_outbox_item(kind, {"parcel_id": "DEMO-002"}).handler == "eta_check"
    position = {"CamionId": "DEMO-T12", "TourneeId": "DEMO-TOUR", "Latitude": 47.39,
                "Longitude": 0.68, "Simulee": True}
    for kind in ("position.simulated", "telemetry.expired", "traffic.simulated",
                 "recall.created", "return.approved"):
        assert route_outbox_item(kind, position) is None
    assert route_outbox_item("parcel.changed", None) is None


def test_route_approved_becomes_one_forecast_change_per_affected_parcel():
    changes = forecast_changes_from_route_approved(
        {"tour": "DEMO-TOUR", "proposal": "5b0e", "actor": "demo-tour"},
        [{"parcel_id": "DEMO-001", "previous_date": "2026-12-22", "new_date": "2026-12-23"},
         {"parcel_id": "DEMO-002", "previous_date": None, "new_date": date(2026, 12, 24)}],
        occurred_at="2026-12-21T09:00:00Z", incident_id="INC-1", reason="meteo",
    )
    assert [c.parcel_id for c in changes] == ["DEMO-001", "DEMO-002"]
    assert {c.event_id for c in changes} == {"route-approved-5b0e"}
    assert changes[0].previous_date == date(2026, 12, 22)
    assert changes[0].validated_by == "demo-tour" and changes[0].decision_ref == "5b0e"
    with pytest.raises(TypeError):
        forecast_changes_from_route_approved(
            {"proposal": "p"}, [{"parcel_id": "DEMO-001", "new_date": NOW}], occurred_at=NOW,
        )


def test_tracking_view_gives_an_eta_change_only_with_a_fresh_estimate():
    view = {"id": "DEMO-001", "eta": "2026-12-23T13:22:00Z",
            "reference_eta": "2026-12-23T13:00:00Z", "eta_status": "Estimation actualisée",
            "telemetry_status": "Simulée", "truck": "DEMO-T12", "tour": "DEMO-TOUR"}
    change = eta_change_from_tracking(view, observed_at=NOW)
    assert change.fresh and change.event_id == "eta-DEMO-001-20261223T1322Z"
    assert change.reference_eta == datetime(2026, 12, 23, 13, 0, tzinfo=UTC)
    plan = plan_eta_change(change, recipient=LEA, now=NOW)
    assert "14 h 22" in plan.messages[0].body
    stale = eta_change_from_tracking({**view, "eta_status": "Créneau de référence — non actualisé"},
                                     observed_at=NOW)
    assert not stale.fresh
    told = eta_change_from_tracking(view, observed_at=NOW,
                                    last_notified_eta=datetime(2026, 12, 23, 13, 20, tzinfo=UTC))
    assert plan_eta_change(told, recipient=LEA, now=NOW).messages == ()
    assert eta_change_from_tracking({**view, "eta": None}, observed_at=NOW) is None


def test_legacy_contacts_are_read_without_names():
    recipient, sender = parties_from_legacy(
        {"C12": "Léa Fictive", "C13": None, "C14": "lea@example.invalid"},
        {"C02": "Jeanne Fictive", "C05": "+33000000001", "C06": None},
    )
    assert (recipient.role, recipient.email, recipient.phone) == (
        "recipient", "lea@example.invalid", None)
    assert (sender.role, sender.email, sender.phone) == ("sender", None, "+33000000001")
    assert "Fictive" not in repr((recipient, sender))
    assert parties_from_legacy({"C14": None})[1] is None


def test_working_days_of_the_contract_calendar_feed_the_proposed_dates():
    christmas_week = (date(2026, 12, 24), date(2026, 12, 28), date(2026, 12, 29))
    assert working_day_candidates(date(2026, 12, 23), 3) == christmas_week
    attempt = AttemptResult("DEMO-001", "evt-wd", Outcome.ABSENT,
                            datetime(2026, 12, 23, 15, 0, tzinfo=UTC), "Entrepot Lyon")
    plan = plan_attempt(attempt, recipient=LEA, now=datetime(2026, 12, 23, 16, 0, tzinfo=UTC),
                        candidate_dates=working_day_candidates)
    assert tuple(o.day for o in plan.offer.options if o.kind == "new_date") == christmas_week
    assert "Option 2 : livraison le lundi 28 décembre 2026." in plan.messages[0].body
    six_days = SimpleNamespace(calendar=WorkingCalendar(
        configured=True, timezone_name="Europe/Paris", working_weekdays=frozenset(range(1, 7)),
        holidays=frozenset({date(2026, 12, 25)}),
    ))
    assert working_day_candidates(date(2026, 12, 23), 3, six_days) == (
        date(2026, 12, 24), date(2026, 12, 26), date(2026, 12, 28),
    )
    assert working_day_candidates(date(2026, 12, 23), 0) == ()
    with pytest.raises(CalendarNotCovered):
        working_day_candidates(date(2028, 12, 29), 1)
    with pytest.raises(TypeError):
        working_day_candidates(datetime(2026, 12, 23, tzinfo=UTC), 3)


def test_driver_identity_truck_and_positions_never_reach_a_message():
    attempt = attempt_from_parcel_event(parcel_event("Absent"), warehouse="DEMO-TOURS")
    plan = plan_attempt(attempt, recipient=LEA, sender=Party("sender", email="j@example.invalid"),
                        now=NOW, candidate_dates=DATES)
    text = json.dumps([m.to_dict() for m in plan.messages], ensure_ascii=False)
    for secret in ("Jean Martin", "chauffeur", "GA-001-AA", "DEMO-TOUR", "47.39", "Latitude"):
        assert secret not in text


@pytest.fixture
def operations(tmp_path):
    from operations.main import build_app as operations_app
    from parcel_core.database import engine_for
    from parcel_core.manage import migrate, seed
    from parcel_core.settings import Settings
    from tracking.main import build_app as tracking_app

    settings = Settings(auth_mode="demo", demo_secret="s" * 48, maps_mode="fixture",
                        database_url="sqlite:///:memory:", proof_directory=str(tmp_path))
    engine = engine_for(settings)
    migrate(engine)
    seed(engine, settings)
    app = operations_app(settings, engine)
    app.router.routes.extend(
        r for r in tracking_app(settings, engine).router.routes
        if r.path.startswith("/tracking/")
    )
    with TestClient(app) as client:
        yield client, settings, engine


def test_contract_with_the_real_operations_fail_command(operations):
    from parcel_core.auth import demo_token
    from parcel_core.database import Outbox, ParcelEvent, sessions_for

    client, settings, engine = operations

    def headers(profile):
        return {"Authorization": "Bearer " + demo_token(settings, profile)}

    def command(action, actor="atelier", **extra):
        version = client.get("/tracking/parcels/DEMO-001", headers=headers("superviseur"))
        body = {"event_id": str(uuid.uuid4()), "expected_version": version.json()["version"],
                "action": action, "occurred_at": datetime.now(UTC).isoformat(), **extra}
        response = client.post("/operations/parcels/DEMO-001/commands", json=body,
                               headers=headers(actor))
        assert response.status_code == 200, response.text

    command("receive")
    command("inspect")
    command("release", destination="DEMO-T12", tour="DEMO-TOUR")
    command("load", actor="chauffeur", truck="DEMO-T12", tour="DEMO-TOUR")
    photo = io.BytesIO()
    Image.new("RGB", (2, 2), "white").save(photo, format="PNG")
    proof = client.post("/operations/parcels/DEMO-001/proofs?purpose=fail",
                        files={"file": ("preuve.png", photo.getvalue(), "image/png")},
                        headers=headers("chauffeur"))
    assert proof.status_code == 200, proof.text
    command("fail", actor="chauffeur", note="Absent", proof_id=proof.json()["id"])
    with sessions_for(engine)() as session:
        event = session.scalars(select(ParcelEvent).where(ParcelEvent.action == "fail")).one()
        row = {column: getattr(event, column) for column in
               ("id", "parcel_id", "action", "actor", "occurred_at", "recorded_at", "data")}
        outbox = session.scalars(select(Outbox).where(Outbox.kind == "parcel.changed")).all()
    route = route_outbox_item("parcel.changed", outbox[-1].payload)
    assert (route.handler, route.parcel_id) == ("attempt", "DEMO-001")
    attempt = attempt_from_parcel_event(row, warehouse="DEMO-TOURS")
    assert attempt.outcome is Outcome.ABSENT and attempt.event_id == event.id
    plan = plan_attempt(attempt, recipient=LEA, now=attempt.occurred_at,
                        candidate_dates=lambda after, count: [date.fromordinal(
                            after.toordinal() + n) for n in range(1, count + 1)])
    assert len(plan.offer.options) >= 2
    assert {o.relay_point_id for o in plan.offer.options if o.relay_point_id} == {
        "RP-TRS-01", "RP-TRS-02",
    }
    assert row["actor"] not in json.dumps([m.to_dict() for m in plan.messages])
