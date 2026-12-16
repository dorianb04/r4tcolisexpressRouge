"""Executable acceptance criteria of the contractual rules (docs/specification.md, Paris time)."""

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from r4t_rules import (
    ComplianceParcel,
    DeadlineRequest,
    Dimensions,
    IndemnityEntry,
    IndemnityRequest,
    RegisteredParcel,
    RiskRequest,
    assess_deadline_risk,
    compute_deadline,
    evaluate_indemnity,
    monthly_compliance,
    sla_met,
    unpicked_parcels,
)

PARIS = ZoneInfo("Europe/Paris")
SMALL = Dimensions(30, 20, 10)
BIG = Dimensions(50, 40, 30)


def paris(*parts):
    return datetime(*parts, tzinfo=PARIS)


def deadline_for(dimensions, distance_km, pickup_at, *, declared=None, parcel_id=None):
    return compute_deadline(DeadlineRequest(
        pickup_at=pickup_at, measured=dimensions, declared=declared, distance_km=distance_km,
        pickup_country="FR", delivery_country="FR", parcel_id=parcel_id,
    ))


def late_claim(result, **facts):
    """First presented and delivered the day after the deadline, claimed two days later."""
    day_after = result.deadline + timedelta(days=1)
    base = dict(
        first_presented_at=datetime.combine(day_after, time(11), PARIS),
        first_attempt_result="delivered",
        claim_received_at=day_after + timedelta(days=2),
        sender_kind="individual", recipient_kind="individual",
        client_parcels_last_12_months=4, payer="sender",
    )
    return evaluate_indemnity(IndemnityRequest.from_deadline(result, **{**base, **facts}))


def test_ac001_small_parcel_150km_due_wednesday():
    result = deadline_for(SMALL, 150, paris(2026, 12, 14, 10))
    assert result.category == "small" and result.working_days == 2
    assert result.deadline == date(2026, 12, 16)


def test_ac002_after_1700_on_friday_deemed_monday_and_due_thursday():
    result = deadline_for(SMALL, 450, paris(2026, 12, 18, 17, 30))
    assert result.after_cutoff is True
    assert result.deemed_pickup_date == date(2026, 12, 21)
    assert result.deadline == date(2026, 12, 24)


def test_ac003_christmas_and_weekend_are_not_working_days():
    result = deadline_for(SMALL, 50, paris(2026, 12, 23, 10))
    assert result.deadline == date(2026, 12, 28)


def test_ac004_handover_at_exactly_1700_is_dated_the_same_day():
    result = deadline_for(SMALL, 150, paris(2026, 12, 14, 17, 0, 0))
    assert result.after_cutoff is False
    assert result.deemed_pickup_date == date(2026, 12, 14)
    assert "HYP-007" in result.hypotheses


def test_ac005_big_parcel_due_6_january_2027():
    result = deadline_for(BIG, 150, paris(2026, 12, 14, 10))
    assert result.category == "big" and result.working_days == 15
    assert result.deadline == date(2027, 1, 6)


def test_ac006_parcel_registered_over_24h_without_pickup_is_alerted():
    report = unpicked_parcels([
        RegisteredParcel("COLIS-ATTENTE", paris(2026, 12, 13, 9), warehouse="DEPOT-TOURS"),
        RegisteredParcel("COLIS-RECENT", paris(2026, 12, 13, 11), warehouse="DEPOT-TOURS"),
        RegisteredParcel(
            "COLIS-ENLEVE", paris(2026, 12, 12, 9), picked_up_at=paris(2026, 12, 12, 15),
        ),
    ], paris(2026, 12, 14, 10))
    assert [alert.parcel_id for alert in report.alerts] == ["COLIS-ATTENTE"]
    assert report.alerts[0].age_hours == 25.0 and report.requires_human


def test_ac014_c2c_late_parcel_priced_12_eur_gives_3_eur():
    result = late_claim(deadline_for(SMALL, 450, paris(2026, 12, 14, 10)))
    assert result.transport_price_cents == 1200 and result.price_source == "tariff_grid"
    assert (result.status, result.rate_percent, result.amount_cents) == ("due", 25, 300)
    assert result.beneficiary == "sender" and not result.requires_human


def test_ac015_key_account_with_more_than_1000_parcels_gets_100_percent():
    result = late_claim(
        deadline_for(SMALL, 450, paris(2026, 12, 14, 10)),
        sender_kind="business", recipient_kind="business", key_account=True,
        client_parcels_last_12_months=1500,
    )
    assert ("key_account", 75) in result.applicable_profiles
    assert (result.profile, result.rate_percent, result.amount_cents) == ("high_volume", 100, 1200)


def test_ac016_business_to_individual_gets_50_percent():
    result = late_claim(
        deadline_for(SMALL, 450, paris(2026, 12, 14, 10)),
        sender_kind="business", recipient_kind="individual",
    )
    assert (result.flow, result.profile, result.rate_percent) == ("B2C", "business", 50)
    assert "HYP-003" in result.hypotheses


def test_ac017_presented_before_deadline_with_absent_recipient_is_met_and_not_due():
    deadline = deadline_for(SMALL, 150, paris(2026, 12, 14, 10))
    presented = paris(2026, 12, 15, 14)
    assert sla_met(deadline.deadline, presented)
    result = evaluate_indemnity(IndemnityRequest.from_deadline(
        deadline, first_presented_at=presented, first_attempt_result="Absent",
        claim_received_at=date(2026, 12, 18), sender_kind="individual",
        recipient_kind="individual", client_parcels_last_12_months=1, payer="sender",
    ))
    assert (result.sla_status, result.status, result.amount_cents) == ("met", "not_due", 0)
    assert not result.requires_human


def test_ac018_claim_31_days_after_delivery_is_out_of_window_for_a_human():
    deadline = deadline_for(SMALL, 450, paris(2026, 12, 14, 10))
    result = late_claim(deadline, claim_received_at=date(2027, 1, 18))
    assert result.claim_days_after_delivery == 31 and result.claim_in_window is False
    assert result.status == "out_of_window" and result.requires_human
    assert result.payment_due_by is None


def test_ac021_measured_dimensions_prevail_and_requalify_as_big():
    result = deadline_for(
        Dimensions(60, 40, 20), 150, paris(2026, 12, 14, 10), declared=SMALL,
    )
    assert result.declared_category == "small" and result.category == "big"
    assert result.requalified and result.dimension_source == "measured"
    assert result.working_days == 15 and result.deadline == date(2027, 1, 6)


def test_ac024_forecast_after_deadline_is_at_risk_with_working_day_gap_and_proposal():
    lea = deadline_for(BIG, 450, paris(2026, 12, 14, 10), parcel_id="COLIS-LEA")
    result = assess_deadline_risk(RiskRequest.from_deadline(
        lea, date(2027, 1, 8), sender_kind="individual", recipient_kind="individual",
        client_parcels_last_12_months=1,
    ))
    assert result.status == "at_risk" and result.gap_working_days == 2
    assert result.proposed_decision == "replan_priority_and_notify" and result.requires_human
    assert result.exposure.amount_cents == 500
    assert "DEC-005" in result.to_record()["related_decisions"]


def test_ac027_monthly_compliance_per_category_against_95_percent_and_indemnities():
    pickup = paris(2026, 12, 1, 10)
    small = deadline_for(SMALL, 150, pickup, parcel_id="PETIT")
    parcels = [
        ComplianceParcel.from_deadline(small, small.deadline if index < 19 else date(2026, 12, 4))
        for index in range(20)
    ]
    big = deadline_for(BIG, 150, pickup, parcel_id="GROS")
    parcels += [
        ComplianceParcel.from_deadline(big, big.deadline if index < 8 else date(2026, 12, 23))
        for index in range(10)
    ]
    pending = late_claim(
        big, sender_kind="business", recipient_kind="business", transport_price_cents=4000,
        client_parcels_last_12_months=2000,
    )
    report = monthly_compliance(parcels, month="2026-12", as_of=date(2027, 1, 15), indemnities=[
        IndemnityEntry.from_result(late_claim(small)),
        IndemnityEntry.from_result(pending),
        IndemnityEntry.from_result(pending, validation="approved"),
    ])
    assert report.category("small").rate_percent == 95.0
    assert report.category("small").meets_target is True
    assert report.category("big").rate_percent == 80.0
    assert report.category("big").meets_target is False
    totals = report.indemnities
    assert pending.status == "to_validate"
    assert (totals.due_cents, totals.pending_cents, totals.validated_cents) == (200, 4000, 4000)
