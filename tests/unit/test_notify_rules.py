import json
from datetime import UTC, date, datetime, timedelta

import pytest

from r4t_notify import (
    AttemptResult,
    EtaChange,
    ForecastChange,
    Outcome,
    Party,
    SimulatedChannel,
    default_policy,
    handle_choice,
    plan_attempt,
    plan_eta_change,
    plan_forecast_change,
)
from r4t_notify.paristime import format_date_fr, format_time_fr, to_paris
from r4t_notify.policy import POLICY_FILE, TEMPLATES_FILE, parse_policy

NOW = datetime(2026, 12, 21, 9, 0, tzinfo=UTC)
REFERENCE = datetime(2026, 12, 23, 13, 0, tzinfo=UTC)
LEA = Party("recipient", email="lea@example.invalid")
JEANNE = Party("sender", email="jeanne@example.invalid")
DATES = [date(2026, 12, 22), date(2026, 12, 23), date(2026, 12, 24)]


def variant(change):
    policy = json.loads(POLICY_FILE.read_text(encoding="utf-8"))
    change(policy)
    return parse_policy(policy, json.loads(TEMPLATES_FILE.read_text(encoding="utf-8")))


def eta(delta, *, reference=REFERENCE, fresh=True, event="eta-1"):
    return EtaChange("DEMO-001", event, REFERENCE + delta, reference, NOW, fresh=fresh)


def attempt(outcome, *, event="evt-1", warehouse="Entrepot Lyon"):
    return AttemptResult("DEMO-001", event, outcome, NOW - timedelta(minutes=30), warehouse)


def change(**overrides):
    values = {
        "parcel_id": "DEMO-001", "event_id": "route-approved-p1",
        "new_date": date(2026, 12, 24), "previous_date": date(2026, 12, 23),
        "occurred_at": NOW, "reason": "route_fermee", "incident_id": "INC-LYON-1",
        "decision_ref": "p1", "validated_by": "demo-tour",
    }
    values.update(overrides)
    return ForecastChange(**values)


@pytest.mark.parametrize("delta, notified", [
    (timedelta(0), False),
    (timedelta(minutes=15), False),
    (timedelta(minutes=15, seconds=1), True),
    (timedelta(minutes=16), True),
    (timedelta(minutes=-15), False),
    (timedelta(minutes=-16), True),
])
def test_eta_threshold_is_strictly_more_than_15_minutes_in_both_directions(delta, notified):
    plan = plan_eta_change(eta(delta), recipient=LEA, now=NOW)
    assert bool(plan.messages) is notified
    outcomes = [record.outcome for record in plan.records]
    assert outcomes == (["notify"] if notified else ["not_notify"])
    assert plan.records[-1].threshold == {
        "eta_minutes": 15, "comparison": "strictly_greater", "notify_earlier": True,
    }
    assert plan.reference_eta == (REFERENCE + delta if notified else REFERENCE)


def test_eta_message_states_the_direction_in_words_and_the_paris_time():
    later = plan_eta_change(eta(timedelta(minutes=16)), recipient=LEA, now=NOW).messages[0]
    assert "plus tard" in later.body and "14 h 16" in later.body and "14 h 00" in later.body
    earlier = plan_eta_change(eta(timedelta(minutes=-20)), recipient=LEA, now=NOW).messages[0]
    assert "plus tôt" in earlier.body and "13 h 40" in earlier.body
    assert later.kind == earlier.kind == "eta_change.recipient"


def test_earlier_eta_notifications_can_be_switched_off_as_data():
    policy = variant(lambda p: p["eta_change"].update(notify_earlier=False))
    plan = plan_eta_change(eta(timedelta(minutes=-30)), recipient=LEA, now=NOW, policy=policy)
    assert plan.messages == () and plan.records[0].reasons == ("earlier_not_notified",)
    later = plan_eta_change(eta(timedelta(minutes=30)), recipient=LEA, now=NOW, policy=policy)
    assert later.messages


def test_eta_reference_is_kept_until_a_notification_so_small_drifts_add_up():
    first = plan_eta_change(eta(timedelta(minutes=10), event="eta-a"), recipient=LEA, now=NOW)
    assert first.messages == () and first.reference_eta == REFERENCE
    second = plan_eta_change(
        eta(timedelta(minutes=20), reference=first.reference_eta, event="eta-b"),
        recipient=LEA, now=NOW,
    )
    assert second.messages and second.reference_eta == REFERENCE + timedelta(minutes=20)
    third = plan_eta_change(
        eta(timedelta(minutes=25), reference=second.reference_eta, event="eta-c"),
        recipient=LEA, now=NOW,
    )
    assert third.messages == ()


def test_eta_without_reference_or_fresh_position_is_never_invented():
    stale = plan_eta_change(eta(timedelta(minutes=40), fresh=False), recipient=LEA, now=NOW)
    unknown = plan_eta_change(eta(timedelta(minutes=40), reference=None), recipient=LEA,
                              now=NOW)
    assert stale.messages == unknown.messages == ()
    assert stale.records[0].reasons == ("eta_not_fresh",)
    assert unknown.records[0].reasons == ("no_reference_eta",)


def test_eta_moving_to_another_day_repeats_the_previous_date():
    reference = datetime(2026, 12, 23, 16, 30, tzinfo=UTC)
    moved = EtaChange("DEMO-001", "eta-2", reference + timedelta(hours=16), reference, NOW)
    body = plan_eta_change(moved, recipient=LEA, now=NOW).messages[0].body
    assert "mercredi 23 décembre 2026 à 17 h 30" in body
    assert "9 h 30, le jeudi 24 décembre 2026" in body


def test_paris_time_follows_the_summer_time_switches():
    before_spring = to_paris(datetime(2026, 3, 29, 0, 59, tzinfo=UTC))
    assert (before_spring.hour, before_spring.utcoffset(), before_spring.tzname()) == (
        1, timedelta(hours=1), "CET")
    after_spring = to_paris(datetime(2026, 3, 29, 1, 0, tzinfo=UTC))
    assert (after_spring.hour, after_spring.utcoffset(), after_spring.tzname()) == (
        3, timedelta(hours=2), "CEST")
    before_autumn = to_paris(datetime(2026, 10, 25, 0, 59, tzinfo=UTC))
    assert (before_autumn.hour, before_autumn.tzname()) == (2, "CEST")
    after_autumn = to_paris(datetime(2026, 10, 25, 1, 0, tzinfo=UTC))
    assert (after_autumn.hour, after_autumn.tzname()) == (2, "CET")
    assert format_time_fr(datetime(2026, 7, 1, 7, 5, tzinfo=UTC)) == "9 h 05"
    assert format_date_fr(date(2027, 1, 1)) == "vendredi 1er janvier 2027"
    with pytest.raises(ValueError):
        to_paris(datetime(2026, 12, 23, 13, 0))


def test_forecast_change_informs_the_recipient_with_alternatives_and_the_sender_without():
    plan = plan_forecast_change(
        change(), recipient=LEA, sender=JEANNE, now=NOW,
        candidate_dates=[*DATES, date(2026, 12, 28)], warehouse="Entrepot Lyon",
    )
    recipient, sender = plan.messages
    assert (recipient.audience, sender.audience) == ("recipient", "sender")
    assert "Nouvelle date prévue : jeudi 24 décembre 2026." in recipient.body
    assert "Motif : route fermée." in recipient.body
    assert [option["option_id"] for option in recipient.options] == [
        "date-2026-12-22", "date-2026-12-23", "date-2026-12-28",
        "relay-RP-LYO-01", "relay-RP-LYO-02",
    ]
    assert "la nouvelle date prévue est maintenue" in recipient.body
    assert sender.options == () and "Option" not in sender.body
    assert "jeudi 24 décembre 2026" in sender.body
    for record in (r for r in plan.records if r.outcome == "notify"):
        assert record.human_validation == {
            "approved": True, "validated_by": "demo-tour", "decision_ref": "p1",
            "incident_id": "INC-LYON-1",
        }
        assert record.inputs["incident_id"] == "INC-LYON-1"


@pytest.mark.parametrize("previous, reason", [
    (date(2026, 12, 24), "forecast_unchanged"),
    (None, "first_forecast_not_a_change"),
])
def test_forecast_without_a_change_is_not_notified(previous, reason):
    plan = plan_forecast_change(change(previous_date=previous), recipient=LEA, sender=JEANNE,
                                now=NOW)
    assert plan.messages == () and plan.records[0].reasons == (reason,)


def test_forecast_change_reason_comes_from_a_controlled_vocabulary():
    with pytest.raises(ValueError):
        change(reason="Le chauffeur Jean Martin est en retard")
    with pytest.raises(ValueError):
        plan_forecast_change(change(reason="inconnu"), recipient=LEA, now=NOW)


def test_same_event_gives_the_same_keys_and_is_delivered_once(tmp_path):
    first = plan_attempt(attempt(Outcome.ABSENT), recipient=LEA, now=NOW,
                         candidate_dates=DATES)
    replay = plan_attempt(attempt(Outcome.ABSENT), recipient=LEA, now=NOW,
                          candidate_dates=DATES)
    assert [m.idempotency_key for m in first.messages] == [
        m.idempotency_key for m in replay.messages
    ]
    assert [r.record_id for r in first.records] == [r.record_id for r in replay.records]
    channel = SimulatedChannel(path=tmp_path / "outbox.jsonl")
    assert [d.duplicate for d in channel.deliver_plan(first)] == [False]
    assert [d.duplicate for d in channel.deliver_plan(replay)] == [True]
    assert len(channel.messages) == 1
    other = plan_attempt(attempt(Outcome.ABSENT, event="evt-2"), recipient=LEA, now=NOW,
                         candidate_dates=DATES)
    assert other.messages[0].idempotency_key != first.messages[0].idempotency_key
    both = plan_forecast_change(change(), recipient=LEA, sender=JEANNE, now=NOW)
    assert len({m.idempotency_key for m in both.messages}) == 2


@pytest.mark.parametrize("outcome, offer_kinds, kinds, handoff", [
    (Outcome.DELIVERED, None, [], None),
    (Outcome.ABSENT, {"new_date", "relay_point"}, ["attempt_options.recipient"], None),
    (Outcome.ACCESS_IMPOSSIBLE, {"new_date", "relay_point"}, ["attempt_options.recipient"],
     None),
    (Outcome.WRONG_ADDRESS, None, ["attempt_info.recipient", "attempt_info.sender"],
     "support"),
    (Outcome.REFUSED, None, ["attempt_info.sender"], "return_process"),
    (Outcome.DAMAGED, None, ["attempt_info.recipient", "attempt_info.sender"], "support"),
    (Outcome.OTHER, None, ["attempt_info.recipient"], "human"),
])
def test_every_attempt_outcome_follows_the_versioned_table(outcome, offer_kinds, kinds,
                                                           handoff):
    plan = plan_attempt(attempt(outcome), recipient=LEA, sender=JEANNE, now=NOW,
                        candidate_dates=DATES)
    assert [m.kind for m in plan.messages] == kinds
    assert plan.handoff == handoff
    if offer_kinds:
        assert {o.kind for o in plan.offer.options} == offer_kinds
        assert len(plan.offer.options) >= 2
    else:
        assert plan.offer is None
    label = default_policy().templates.outcomes[outcome.value]
    assert all(f"Motif : {label}." in m.body for m in plan.messages)
    if handoff:
        assert any(r.requires_human for r in plan.records)


def test_access_impossible_also_asks_for_access_instructions():
    access = plan_attempt(attempt(Outcome.ACCESS_IMPOSSIBLE), recipient=LEA, now=NOW,
                          candidate_dates=DATES)
    absent = plan_attempt(attempt(Outcome.ABSENT), recipient=LEA, now=NOW,
                          candidate_dates=DATES)
    assert access.offer.access_instructions_requested
    assert "consignes d'accès" in access.messages[0].body
    assert "consignes" not in absent.messages[0].body


def test_too_few_options_hand_over_to_a_human_instead_of_a_partial_proposal():
    plan = plan_attempt(attempt(Outcome.ABSENT, warehouse="Nantes"), recipient=LEA, now=NOW,
                        candidate_dates=[date(2026, 12, 22)])
    assert plan.offer is None and plan.handoff == "human"
    assert [m.kind for m in plan.messages] == ["attempt_info.recipient"]
    assert "Le dépôt va vous contacter" in plan.messages[0].body
    options = next(r for r in plan.records if r.operation == "options")
    assert options.reasons == ("insufficient_options",) and options.requires_human


def test_unreachable_recipient_gets_no_offer_and_a_human_takes_over():
    plan = plan_attempt(attempt(Outcome.ABSENT), recipient=Party("recipient", email="x@x.fr"),
                        now=NOW, candidate_dates=DATES)
    assert plan.messages == () and plan.offer is None and plan.handoff == "human"
    assert [r.outcome for r in plan.records] == ["handoff", "blocked", "not_notify"]
    assert plan.records[1].inputs["contact"] == "x***@x.fr"


def test_only_the_chosen_relay_point_hears_about_the_parcel():
    plan = plan_attempt(attempt(Outcome.ABSENT), recipient=LEA, sender=JEANNE, now=NOW,
                        candidate_dates=DATES)
    assert all(m.audience != "relay_point" for m in plan.messages)
    _, relay_plan = handle_choice(plan.offer, "relay-RP-LYO-02", recipient=LEA,
                                  sender=JEANNE, now=NOW + timedelta(hours=2))
    relay = [m for m in relay_plan.messages if m.audience == "relay_point"]
    assert len(relay) == 1
    assert relay[0].address == default_policy().relay_point("RP-LYO-02").contact_email
    assert "Relais fictif Lyon 2" in relay[0].body and "DEMO-001" in relay[0].body
    assert LEA.email not in relay[0].body and "lea@" not in json.dumps(relay[0].to_dict())
    sender = next(m for m in relay_plan.messages if m.audience == "sender")
    assert "Relais fictif" not in sender.body and "un retrait en point relais" in sender.body
    _, date_plan = handle_choice(plan.offer, "date-2026-12-23", recipient=LEA, sender=JEANNE,
                                 now=NOW + timedelta(hours=2))
    assert [m.audience for m in date_plan.messages] == ["recipient", "sender"]


def test_records_mask_contacts_and_carry_versions_and_decider():
    sender = Party("sender", email="jeanne.martin@example.com")
    plan = plan_forecast_change(change(), recipient=LEA, sender=sender, now=NOW)
    text = json.dumps([r.to_record() for r in plan.records], ensure_ascii=False)
    assert "jeanne.martin" not in text and "lea@" not in text
    blocked = next(r for r in plan.records if r.outcome == "blocked")
    assert blocked.inputs["contact"] == "j***@example.com"
    assert blocked.reasons == ("domain_not_allowlisted",) and blocked.audience == "sender"
    for record in plan.records:
        row = record.to_record()
        assert row["decider"] == "rule" and row["simulated"] is True
        assert row["policy_version"] == "notifications-2026-12-16.v1"
        assert row["templates_version"] == "notification-templates-2026-12-16.v1"


def test_naive_datetimes_and_wrong_party_roles_are_refused():
    with pytest.raises(ValueError):
        plan_eta_change(eta(timedelta(minutes=20)), recipient=LEA, now=datetime(2026, 12, 21))
    with pytest.raises(ValueError):
        AttemptResult("DEMO-001", "evt", Outcome.ABSENT, datetime(2026, 12, 21, 9))
    with pytest.raises(ValueError):
        plan_attempt(attempt(Outcome.ABSENT), recipient=JEANNE, now=NOW)

