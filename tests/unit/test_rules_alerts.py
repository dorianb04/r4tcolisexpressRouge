from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from r4t_rules import (
    RegisteredParcel,
    RiskRequest,
    assess_deadline_risk,
    assess_deadline_risks,
    unpicked_parcels,
)

PARIS = ZoneInfo("Europe/Paris")
NOW = datetime(2026, 12, 14, 10, tzinfo=PARIS)


def test_unpicked_alert_is_strictly_more_than_24_hours_and_oldest_first():
    report = unpicked_parcels([
        RegisteredParcel("EXACT-24H", NOW - timedelta(hours=24)),
        RegisteredParcel("24H-1S", NOW - timedelta(hours=24, seconds=1), warehouse="DEPOT-A"),
        RegisteredParcel("17-JOURS", NOW - timedelta(days=17)),
        RegisteredParcel("ANNULE", NOW - timedelta(days=3), cancelled=True),
        RegisteredParcel("ENLEVE", NOW - timedelta(days=2), picked_up_at=NOW - timedelta(days=1)),
        RegisteredParcel("ENLEVE-PLUS-TARD", NOW - timedelta(days=2), picked_up_at=NOW + timedelta(
            hours=1,
        )),
    ], NOW)
    assert [alert.parcel_id for alert in report.alerts] == [
        "17-JOURS", "ENLEVE-PLUS-TARD", "24H-1S",
    ]
    assert report.examined == 6 and report.alerts[-1].age_seconds == 24 * 3600 + 1
    assert report.to_record()["outcome"]["count"] == 3


@pytest.mark.parametrize("registered, as_of, alerted", [
    # Clocks go back on 25/10/2026: 23 h 30 on the wall clock are 24 h 30 of real time.
    (datetime(2026, 10, 24, 12), datetime(2026, 10, 25, 11, 30), True),
    # Clocks go forward on 29/03/2026: 24 h 30 on the wall clock are 23 h 30 of real time.
    (datetime(2026, 3, 28, 10), datetime(2026, 3, 29, 10, 30), False),
])
def test_unpicked_age_uses_real_elapsed_time_across_dst(registered, as_of, alerted):
    report = unpicked_parcels([RegisteredParcel("COLIS", registered)], as_of)
    assert bool(report.alerts) is alerted
    assert "HYP-006" in report.hypotheses


@pytest.mark.parametrize("forecast, status, working, calendar_days, decision", [
    (date(2027, 1, 6), "at_limit", 0, 0, "keep_priority_and_monitor"),
    (date(2027, 1, 4), "on_time", -2, -2, "no_action"),
    (datetime(2027, 1, 8, 16, tzinfo=UTC), "at_risk", 2, 2, "replan_priority_and_notify"),
    (date(2027, 1, 9), "at_risk", 2, 3, "replan_priority_and_notify"),
])
def test_risk_status_gap_and_deterministic_proposal(
    forecast, status, working, calendar_days, decision,
):
    result = assess_deadline_risk(RiskRequest(deadline=date(2027, 1, 6), forecast=forecast))
    assert (result.status, result.gap_working_days, result.gap_calendar_days) == (
        status, working, calendar_days,
    )
    assert result.proposed_decision == decision
    assert result.requires_human is (status == "at_risk")


def test_forecast_on_saturday_after_a_friday_deadline_is_at_risk():
    result = assess_deadline_risk(RiskRequest(deadline=date(2027, 1, 8), forecast=date(2027, 1, 9)))
    assert (result.status, result.gap_working_days, result.gap_calendar_days) == ("at_risk", 0, 1)


@pytest.mark.parametrize("request_facts, reason", [
    (dict(deadline=None, forecast=date(2027, 1, 8)), "deadline_not_computable"),
    (dict(deadline=date(2027, 1, 6), forecast=None), "forecast_missing"),
])
def test_missing_deadline_or_forecast_is_signalled(request_facts, reason):
    result = assess_deadline_risk(RiskRequest(**request_facts))
    assert (result.status, result.proposed_decision) == ("unknown", "complete_data")
    assert reason in result.reasons and result.requires_human


def test_exposure_is_estimated_only_from_known_price_and_profile():
    known = assess_deadline_risk(RiskRequest(
        deadline=date(2027, 1, 6), forecast=date(2027, 1, 8), service_code="big_national",
        sender_kind="business", recipient_kind="individual", client_parcels_last_12_months=10,
    ))
    assert (known.exposure.amount_cents, known.exposure.rate_percent) == (1000, 50)
    unknown = assess_deadline_risk(RiskRequest(
        deadline=date(2027, 1, 6), forecast=date(2027, 1, 8), service_code="big_national",
    ))
    assert unknown.exposure.amount_cents is None
    assert "non estimable" in unknown.explanation
    assert assess_deadline_risk(RiskRequest(
        deadline=date(2027, 1, 6), forecast=date(2027, 1, 8),
    )).exposure is None


def test_risks_are_sorted_most_urgent_first():
    results = assess_deadline_risks([
        RiskRequest("A", date(2027, 1, 6), date(2027, 1, 5)),
        RiskRequest("B", date(2027, 1, 6), date(2027, 1, 7)),
        RiskRequest("C", None, date(2027, 1, 7)),
        RiskRequest("D", date(2027, 1, 6), date(2027, 1, 12)),
        RiskRequest("E", date(2027, 1, 6), date(2027, 1, 6)),
    ])
    assert [result.request.parcel_id for result in results] == ["D", "B", "C", "E", "A"]
