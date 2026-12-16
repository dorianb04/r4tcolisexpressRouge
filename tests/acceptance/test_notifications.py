"""Acceptance criteria of the simulated notifications: AC-009 (notification part), AC-019,
AC-023 and AC-030. Fictitious data only; nothing is sent, the channel is simulated."""

import json
from datetime import UTC, date, datetime, timedelta

import pytest

from r4t_notify import (
    AddressNotAllowed,
    Party,
    SimulatedChannel,
    append_jsonl,
    attempt_from_parcel_event,
    eta_change_from_tracking,
    evidence_entries,
    forecast_changes_from_route_approved,
    handle_choice,
    plan_attempt,
    plan_eta_change,
    plan_forecast_change,
)
from r4t_notify.paristime import format_date_fr

NOW = datetime(2026, 12, 21, 9, 0, tzinfo=UTC)
LEA = Party("recipient", email="lea@example.invalid")
JEANNE = Party("sender", email="jeanne@example.invalid")


def working_days(after, count):
    day, found = after, []
    while len(found) < count:
        day += timedelta(days=1)
        if day.weekday() < 5 and day not in {date(2026, 12, 25), date(2027, 1, 1)}:
            found.append(day)
    return found


def rows(path, parcel_id):
    lines = path.read_text(encoding="utf-8").splitlines()
    return [row for row in map(json.loads, lines) if row["parcel_id"] == parcel_id]


def test_ac009_validated_replanning_gives_each_recipient_a_new_date_and_a_full_trace(tmp_path):
    approved = {"tour": "LYON-T03", "proposal": "7f1c2a9e-0d4b-4a5e-9d1f-3b6c8e2a1f00",
                "actor": "superviseur-lyon"}
    affected = [
        {"parcel_id": "LYON-001", "previous_date": "2026-12-22", "new_date": "2026-12-23"},
        {"parcel_id": "LYON-002", "previous_date": "2026-12-22", "new_date": "2026-12-24"},
        {"parcel_id": "LYON-003", "previous_date": "2026-12-23", "new_date": "2026-12-28"},
    ]
    address = {item["parcel_id"]: f"destinataire-{item['parcel_id'].lower()}@example.invalid"
               for item in affected}
    channel = SimulatedChannel(path=tmp_path / "outbox.jsonl")
    evidence = tmp_path / "dossiers.jsonl"
    changes = forecast_changes_from_route_approved(
        approved, affected, occurred_at=NOW, incident_id="INC-LYON-ROUTE-FERMEE",
        reason="route_fermee",
    )
    for change in changes:
        plan = plan_forecast_change(
            change, recipient=Party("recipient", email=address[change.parcel_id]), now=NOW,
            candidate_dates=working_days, warehouse="Entrepot Lyon",
        )
        channel.deliver_plan(plan)
        append_jsonl(evidence, evidence_entries(plan))

    for item in affected:
        inbox = channel.inbox(address[item["parcel_id"]])
        assert len(inbox) == 1 and inbox[0]["simulated"] is True
        new_date = format_date_fr(date.fromisoformat(item["new_date"]))
        assert f"Nouvelle date prévue : {new_date}." in inbox[0]["body"]
        assert "Motif : route fermée." in inbox[0]["body"]
        trace = rows(evidence, item["parcel_id"])
        decision = next(r for r in trace if r["entry"] == "decision" and r["outcome"] == "notify")
        assert decision["inputs"]["incident_id"] == "INC-LYON-ROUTE-FERMEE"
        assert decision["human_validation"] == {
            "approved": True, "validated_by": "superviseur-lyon",
            "decision_ref": approved["proposal"], "incident_id": "INC-LYON-ROUTE-FERMEE",
        }
        assert decision["decider"] == "rule"
        assert decision["metadata"]["decision_id"] == "DEC-011"
        message = next(r for r in trace if r["entry"] == "message")
        assert decision["message_id"] == message["message_id"] == inbox[0]["message_id"]


def test_ac019_sender_outside_the_fictitious_domains_never_receives_a_notification(tmp_path):
    outside = "service.client@entreprise.example.com"
    sender = Party("sender", email=outside)
    channel = SimulatedChannel(path=tmp_path / "outbox.jsonl")
    forecast = forecast_changes_from_route_approved(
        {"tour": "T1", "proposal": "p-19", "actor": "superviseur"},
        [{"parcel_id": "DEMO-019", "previous_date": "2026-12-22", "new_date": "2026-12-23"}],
        occurred_at=NOW,
    )[0]
    wrong_address = attempt_from_parcel_event(
        {"id": "evt-19", "parcel_id": "DEMO-019", "action": "fail",
         "occurred_at": NOW, "data": {"note": "Adresse incorrecte"}},
    )
    absent = attempt_from_parcel_event(
        {"id": "evt-20", "parcel_id": "DEMO-019", "action": "fail",
         "occurred_at": NOW, "data": {"note": "Absent"}}, warehouse="Paris",
    )
    absent_plan = plan_attempt(absent, recipient=LEA, sender=sender, now=NOW,
                               candidate_dates=working_days)
    _, choice_plan = handle_choice(absent_plan.offer, "relay-RP-PAR-01", recipient=LEA,
                                   sender=sender, now=NOW)
    plans = [
        plan_forecast_change(forecast, recipient=LEA, sender=sender, now=NOW),
        plan_attempt(wrong_address, recipient=LEA, sender=sender, now=NOW),
        absent_plan,
        choice_plan,
    ]
    for plan in plans:
        channel.deliver_plan(plan)
        assert all(message.audience != "sender" for message in plan.messages)
    blocked = [r for plan in plans for r in plan.records if r.outcome == "blocked"]
    assert len(blocked) == 3
    assert {r.audience for r in blocked} == {"sender"}
    assert {r.inputs["contact"] for r in blocked} == {"s***@entreprise.example.com"}
    assert {r.reasons for r in blocked} == {("domain_not_allowlisted",)}
    assert channel.inbox(outside) == ()
    assert len(channel.inbox(LEA.email)) == 4
    stored = (tmp_path / "outbox.jsonl").read_text(encoding="utf-8")
    journal = json.dumps([r.to_record() for p in plans for r in p.records])
    assert outside not in stored and outside not in journal
    forged = plans[0].messages[0]
    object.__setattr__(forged, "address", outside)
    with pytest.raises(AddressNotAllowed):
        SimulatedChannel().deliver(forged)


def test_ac023_absent_attempt_gives_at_least_two_options_and_the_choice_is_traced(tmp_path):
    event = {"id": "6a3e1f4c-9b2d-4e8a-a1c7-5d0f2b9e8c33", "parcel_id": "DEMO-001",
             "action": "fail", "actor": "demo-driver", "occurred_at": datetime(2026, 12, 21, 8, 30),
             "data": {"action": "fail", "note": "Absent", "truck": "DEMO-T12",
                      "tour": "DEMO-TOUR"}}
    attempt = attempt_from_parcel_event(event, warehouse="DEMO-TOURS")
    channel = SimulatedChannel(path=tmp_path / "outbox.jsonl")
    evidence = tmp_path / "dossier-DEMO-001.jsonl"
    plan = plan_attempt(attempt, recipient=LEA, sender=JEANNE, now=NOW,
                        candidate_dates=working_days)
    channel.deliver_plan(plan)
    append_jsonl(evidence, evidence_entries(plan))

    received = channel.inbox(LEA.email)
    assert len(received) == 1
    assert received[0]["simulated"] is True and received[0]["channel"] == "email-simulated"
    options = received[0]["options"]
    assert len(options) >= 2 and {o["kind"] for o in options} == {"new_date", "relay_point"}
    assert all(f"Option {o['number']} : " in received[0]["body"] for o in options)
    assert "Nous ne choisissons pas à votre place" in received[0]["body"]

    chosen = next(o for o in options if o["kind"] == "relay_point")
    result, confirmation = handle_choice(plan.offer.to_dict(), chosen["option_id"],
                                         recipient=LEA, sender=JEANNE,
                                         now=NOW + timedelta(hours=3))
    assert result.accepted
    channel.deliver_plan(confirmation)
    append_jsonl(evidence, evidence_entries(confirmation))
    trace = rows(evidence, "DEMO-001")
    recorded = [r for r in trace if r["entry"] == "decision" and r["outcome"] == "choice_recorded"]
    assert len(recorded) == 1
    assert recorded[0]["output"]["option_id"] == chosen["option_id"]
    assert recorded[0]["inputs"]["offer_id"] == received[0]["offer_id"]
    assert recorded[0]["decider"] == "rule"
    assert [m["kind"] for m in channel.inbox(LEA.email)] == [
        "attempt_options.recipient", "choice.recipient",
    ]


def test_ac030_eta_receding_more_than_15_minutes_sends_the_new_time():
    channel = SimulatedChannel()
    view = {"id": "DEMO-001", "reference_eta": "2026-12-23T13:00:00Z",
            "eta": "2026-12-23T13:15:00Z", "eta_status": "Estimation actualisée"}
    fifteen = plan_eta_change(eta_change_from_tracking(view, observed_at=NOW), recipient=LEA,
                              now=NOW)
    assert channel.deliver_plan(fifteen) == ()

    later = {**view, "eta": "2026-12-23T13:16:00Z"}
    plan = plan_eta_change(eta_change_from_tracking(later, observed_at=NOW), recipient=LEA,
                           now=NOW)
    channel.deliver_plan(plan)
    inbox = channel.inbox(LEA.email)
    assert len(inbox) == 1 and inbox[0]["simulated"] is True
    assert "plus tard" in inbox[0]["body"]
    assert "Nouvelle heure estimée : 14 h 16" in inbox[0]["body"]

    replay = plan_eta_change(eta_change_from_tracking(later, observed_at=NOW), recipient=LEA,
                             now=NOW + timedelta(seconds=30))
    assert [d.duplicate for d in channel.deliver_plan(replay)] == [True]
    assert len(channel.inbox(LEA.email)) == 1
