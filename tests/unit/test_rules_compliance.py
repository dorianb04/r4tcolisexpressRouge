from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest

from r4t_rules import (
    ComplianceParcel,
    DeadlineRequest,
    Dimensions,
    IndemnityEntry,
    compute_deadline,
    indemnity_totals,
    monthly_compliance,
)

PARIS = ZoneInfo("Europe/Paris")


def parcels(count, *, on_time, category="small", deadline=date(2026, 12, 3), **facts):
    return [
        ComplianceParcel(
            f"{category}-{index}", category, date(2026, 12, 1), deadline,
            deadline if index < on_time else date(2026, 12, 4), **facts,
        )
        for index in range(count)
    ]


@pytest.mark.parametrize("on_time, rate, meets", [(19, 95.0, True), (18, 90.0, False)])
def test_rate_is_compared_with_the_95_percent_commitment(on_time, rate, meets):
    batch = parcels(20, on_time=on_time)
    report = monthly_compliance(batch, month="2026-12", as_of=date(2027, 1, 5))
    small = report.category("small")
    assert (small.measured, small.on_time, small.rate_percent, small.meets_target) == (
        20, on_time, rate, meets,
    )
    assert report.requires_human is not meets


def test_parcels_count_in_the_month_of_their_deemed_pickup():
    handed_over_late = compute_deadline(DeadlineRequest(
        pickup_at=datetime(2026, 11, 30, 18, tzinfo=PARIS), measured=Dimensions(30, 20, 10),
        distance_km=150, pickup_country="FR", delivery_country="FR",
    ))
    assert handed_over_late.deemed_pickup_date == date(2026, 12, 1)
    november = ComplianceParcel("NOV", "small", date(2026, 11, 30), date(2026, 12, 2))
    report = monthly_compliance([
        ComplianceParcel.from_deadline(handed_over_late, date(2026, 12, 3)), november,
    ], month="2026-12", as_of=date(2027, 1, 5))
    assert report.category("small").picked_up == 1 and report.outside_period == 1


def test_excluded_parcels_are_neutralised_and_undetermined_ones_bound_the_rate():
    batch = parcels(18, on_time=18)
    batch += [ComplianceParcel("EXCLU", "small", date(2026, 12, 1), date(2026, 12, 3),
                               date(2026, 12, 9), excluded=True)]
    batch += [ComplianceParcel("ATTENTE", "small", date(2026, 12, 1), date(2026, 12, 3))]
    batch += [ComplianceParcel("INCALCULABLE", "small", date(2026, 12, 1), None)]
    report = monthly_compliance(batch, month="2026-12", as_of=date(2026, 12, 3))
    small = report.category("small")
    assert (small.picked_up, small.excluded, small.measured) == (21, 1, 20)
    assert (small.pending, small.not_computable, small.provisional) == (1, 1, True)
    assert (small.rate_percent, small.best_case_percent, small.meets_target) == (90.0, 100.0, None)
    assert "HYP-R06" in report.hypotheses


def test_parcel_not_presented_after_its_deadline_is_late():
    report = monthly_compliance(
        [ComplianceParcel("RETARD", "big", date(2026, 12, 1), date(2026, 12, 22))],
        month="2026-12", as_of=date(2026, 12, 23),
    )
    assert (report.category("big").late, report.category("big").meets_target) == (1, False)


def test_parcels_without_pickup_date_or_category_are_reported_not_guessed():
    report = monthly_compliance([
        ComplianceParcel("SANS-DATE", "small", None, None),
        ComplianceParcel("SANS-CATEGORIE", None, date(2026, 12, 1), None),
    ], month="2026-12", as_of=date(2026, 12, 31))
    assert (report.unassigned, report.uncategorized) == (1, 1)
    assert report.category("small").measured == 0 and report.category("small").rate_percent is None


def test_indemnity_totals_split_due_pending_and_validated():
    totals = indemnity_totals([
        IndemnityEntry("A", "due", 300),
        IndemnityEntry("B", "to_validate", 4000),
        IndemnityEntry("C", "to_review", None),
        IndemnityEntry("D", "out_of_window", 800),
        IndemnityEntry("E", "to_validate", 2500, validation="approved"),
        IndemnityEntry("F", "to_validate", 3000, validation="rejected"),
        IndemnityEntry("G", "not_due", 0),
    ])
    assert (totals.due_count, totals.due_cents) == (1, 300)
    assert (totals.pending_count, totals.pending_cents, totals.pending_unknown_amount) == (
        3, 4800, 1,
    )
    assert (totals.validated_count, totals.validated_cents) == (1, 2500)
    assert (totals.rejected_count, totals.not_due_count, totals.payable_cents) == (1, 1, 2800)
    with pytest.raises(ValueError):
        IndemnityEntry("H", "to_validate", None, validation="approved")
