import json
from datetime import UTC, date, datetime, timedelta

import pytest

from r4t_notify import (
    AttemptResult,
    ForecastChange,
    Outcome,
    Party,
    default_policy,
    handle_choice,
    plan_attempt,
    propose_options,
    record_choice,
)
from r4t_notify.options import offer_from_dict, resolve_candidate_dates
from r4t_notify.policy import POLICY_FILE, TEMPLATES_FILE, parse_policy

NOW = datetime(2026, 12, 21, 9, 0, tzinfo=UTC)
LEA = Party("recipient", email="lea@example.invalid")
DATES = [date(2026, 12, 22), date(2026, 12, 23), date(2026, 12, 24)]


def attempt(outcome=Outcome.ABSENT):
    return AttemptResult("DEMO-001", "evt-1", outcome, NOW - timedelta(minutes=30), "Lyon")


def offer(outcome=Outcome.ABSENT, dates=DATES):
    return propose_options(attempt(outcome), now=NOW, candidate_dates=dates).offer


def test_candidate_dates_are_future_distinct_sorted_and_limited():
    after = date(2026, 12, 21)
    dates = [date(2026, 12, 28), date(2026, 12, 21), date(2026, 12, 20),
             date(2026, 12, 22), date(2026, 12, 22), date(2026, 12, 23)]
    assert resolve_candidate_dates(dates, after=after, count=3) == (
        date(2026, 12, 22), date(2026, 12, 23), date(2026, 12, 28),
    )
    assert resolve_candidate_dates(None, after=after, count=3) == ()
    with pytest.raises(TypeError):
        resolve_candidate_dates([datetime(2026, 12, 22, tzinfo=UTC)], after=after, count=3)
    with pytest.raises(TypeError):
        resolve_candidate_dates("2026-12-22", after=after, count=3)


def test_a_working_day_calendar_can_be_plugged_in_as_a_callable():
    calls = []

    def working_days(after, count):
        calls.append((after, count))
        day = after
        while True:
            day += timedelta(days=1)
            if day.weekday() < 5 and day != date(2026, 12, 25):
                yield day

    decision = propose_options(attempt(), now=NOW, candidate_dates=working_days)
    dates = [o.day for o in decision.offer.options if o.kind == "new_date"]
    assert dates == [date(2026, 12, 22), date(2026, 12, 23), date(2026, 12, 24)]
    assert calls == [(date(2026, 12, 21), 4)]
    late = AttemptResult("DEMO-001", "evt-2", Outcome.ABSENT,
                         datetime(2026, 12, 24, 15, tzinfo=UTC), "Lyon")
    decision = propose_options(late, now=datetime(2026, 12, 24, 16, tzinfo=UTC),
                               candidate_dates=working_days)
    assert [o.day for o in decision.offer.options if o.day] == [
        date(2026, 12, 28), date(2026, 12, 29), date(2026, 12, 30),
    ]


def test_forecast_alternatives_exclude_the_new_forecast_date():
    from r4t_notify.options import propose_after_forecast_change

    change = ForecastChange("DEMO-001", "route-approved-p1", date(2026, 12, 23),
                            date(2026, 12, 22), NOW)
    decision = propose_after_forecast_change(change, now=NOW, candidate_dates=DATES,
                                             warehouse="Paris")
    assert [o.option_id for o in decision.offer.options] == [
        "date-2026-12-22", "date-2026-12-24", "relay-RP-PAR-01", "relay-RP-PAR-02",
    ]
    assert decision.record.outcome == "options_proposed"


def test_offer_round_trip_is_stable_and_alterations_are_detected():
    original = offer()
    data = original.to_dict(default_policy())
    assert offer_from_dict(json.loads(json.dumps(data))) == original
    for alter in (
        lambda d: d["options"][0].update(date="2026-12-25"),
        lambda d: d["options"].append({"option_id": "relay-RP-PAR-01", "kind": "relay_point",
                                       "relay_point_id": "RP-PAR-01"}),
        lambda d: d.update(expires_at="2027-01-31T00:00:00+00:00"),
        lambda d: d.update(parcel_id="DEMO-002"),
        lambda d: d.pop("options"),
    ):
        altered = json.loads(json.dumps(data))
        alter(altered)
        result = record_choice(altered, "date-2026-12-22", now=NOW)
        assert (result.accepted, result.code) == (False, "offer_unrecognised")
        assert result.record.outcome == "choice_refused"


def test_valid_choice_is_recorded_with_its_trace():
    result = record_choice(offer().to_dict(), "date-2026-12-23", now=NOW + timedelta(hours=1))
    assert (result.accepted, result.code) == (True, "recorded")
    assert result.message == "Votre choix est enregistré : livraison le mercredi 23 décembre 2026."
    record = result.record.to_record()
    assert record["outcome"] == "choice_recorded" and record["decider"] == "rule"
    assert record["parcel_id"] == "DEMO-001"
    assert record["output"]["option_id"] == "date-2026-12-23"
    assert record["metadata"]["decision_id"] == "DEC-010"


@pytest.mark.parametrize("option_id, now, code, text", [
    ("date-2026-12-31", NOW, "unknown_option", "Option inconnue"),
    ("relay-RP-PAR-01", NOW, "unknown_option", "Option inconnue"),
    ("date-2026-12-22", NOW + timedelta(days=1), "date_expired", "n'est plus disponible"),
    ("relay-RP-LYO-01", NOW + timedelta(hours=48), "offer_expired",
     "a expiré le mercredi 23 décembre 2026 à 10 h 00"),
])
def test_invalid_or_expired_choices_are_refused_in_french(option_id, now, code, text):
    result = record_choice(offer(), option_id, now=now)
    assert (result.accepted, result.code) == (False, code)
    assert text in result.message
    assert result.record.outcome == "choice_refused" and result.record.reasons == (code,)


def test_removed_relay_point_cannot_be_chosen_anymore():
    raw = json.loads(POLICY_FILE.read_text(encoding="utf-8"))
    raw["relay_points"]["Lyon"].pop(0)
    policy = parse_policy(raw, json.loads(TEMPLATES_FILE.read_text(encoding="utf-8")))
    result = record_choice(offer(), "relay-RP-LYO-01", now=NOW, policy=policy)
    assert (result.accepted, result.code) == (False, "relay_unavailable")


def test_one_choice_per_offer_and_replays_are_idempotent():
    proposed = offer()
    first, plan = handle_choice(proposed, "relay-RP-LYO-01", recipient=LEA, now=NOW)
    assert first.accepted and len(plan.messages) == 2
    again, replay = handle_choice(proposed, "relay-RP-LYO-01", recipient=LEA,
                                  now=NOW + timedelta(days=5), already_chosen="relay-RP-LYO-01")
    assert (again.accepted, again.code) == (True, "duplicate") and replay.messages == ()
    other = record_choice(proposed, "date-2026-12-23", now=NOW,
                          already_chosen="relay-RP-LYO-01")
    assert (other.accepted, other.code) == (False, "already_chosen")
    assert "contactez le service client" in other.message


def test_access_instructions_go_with_a_new_date_and_are_never_journaled_in_clear():
    proposed = offer(Outcome.ACCESS_IMPOSSIBLE)
    result = record_choice(proposed, "date-2026-12-22", now=NOW,
                           access_instructions="  Code 4821B, 3e étage  ")
    assert result.accepted and result.access_instructions == "Code 4821B, 3e étage"
    row = json.dumps(result.record.to_record(), ensure_ascii=False)
    assert "4821B" not in row and result.record.inputs["access_instructions_sha256"]
    relay = record_choice(proposed, "relay-RP-LYO-01", now=NOW, access_instructions="Code 1")
    assert relay.code == "instructions_not_applicable"
    for bad in ("x" * 301, "   ", "Code\u200b1234"):
        refused = record_choice(proposed, "date-2026-12-22", now=NOW, access_instructions=bad)
        assert refused.code == "invalid_instructions" and "300 caractères" in refused.message


def test_refused_choice_sends_nothing():
    _, plan = handle_choice(offer(), "date-2026-12-31", recipient=LEA, now=NOW)
    assert plan.messages == ()
    assert [r.outcome for r in plan.records] == ["choice_refused", "not_notify"]


def test_outcomes_without_automatic_proposal_never_build_an_offer():
    for outcome in (Outcome.DELIVERED, Outcome.REFUSED, Outcome.WRONG_ADDRESS,
                    Outcome.DAMAGED, Outcome.OTHER):
        decision = propose_options(attempt(outcome), now=NOW, candidate_dates=DATES)
        assert decision.offer is None
        assert decision.record.outcome in {"handoff", "not_proposed"}
    plan = plan_attempt(attempt(Outcome.REFUSED), recipient=LEA, now=NOW, candidate_dates=DATES)
    assert plan.offer is None and plan.messages == ()
