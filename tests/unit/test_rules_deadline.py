import json
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

import pytest

from r4t_ai.audit import AuditJournal
from r4t_rules import (
    DeadlineRequest,
    Dimensions,
    Suspension,
    compute_deadline,
    sla_met,
    sla_status,
)

PARIS = ZoneInfo("Europe/Paris")
SMALL = Dimensions(30, 20, 10)
BIG = Dimensions(50, 40, 30)


def deadline(pickup_at, dimensions=SMALL, distance_km=150, countries=("FR", "FR"), **facts):
    return compute_deadline(DeadlineRequest(
        pickup_at=pickup_at, measured=dimensions, distance_km=distance_km,
        pickup_country=countries[0], delivery_country=countries[1], **facts,
    ))


MONDAY = datetime(2026, 12, 14, 10, tzinfo=PARIS)


@pytest.mark.parametrize("dimensions, category", [
    (Dimensions(40, 30, 30), "small"),
    # The float sum is 100.00000000000001: the category must use exact decimals.
    (Dimensions(20.1, 44.2, 35.7), "small"),
    (Dimensions(40, 30, 30.1), "big"),
])
def test_exactly_100_cm_is_a_small_parcel(dimensions, category):
    assert deadline(MONDAY, dimensions).category == category


@pytest.mark.parametrize("distance_km, code, due", [
    (199.9, "small_national_lt_200km", date(2026, 12, 16)),
    (200, "small_national_ge_200km", date(2026, 12, 17)),
    (200.0, "small_national_ge_200km", date(2026, 12, 17)),
])
def test_200_km_exactly_takes_three_working_days(distance_km, code, due):
    result = deadline(MONDAY, distance_km=distance_km)
    assert (result.service_code, result.deadline) == (code, due)


@pytest.mark.parametrize("dimensions, distance_km, countries, code, days", [
    (SMALL, 20, ("FR", "BE"), "small_international", 12),
    (SMALL, None, ("FR", "DE"), "small_international", 12),
    (BIG, 20, ("FR", "FR"), "big_national", 15),
    (BIG, 1500, ("FR", "ES"), "big_international", 15),
])
def test_international_and_big_parcels_ignore_distance(
    dimensions, distance_km, countries, code, days,
):
    result = deadline(MONDAY, dimensions, distance_km, countries)
    assert (result.status, result.service_code, result.working_days) == ("computed", code, days)


@pytest.mark.parametrize("utc_time, after_cutoff, deemed", [
    (datetime(2026, 12, 14, 15, 59, 59, tzinfo=UTC), False, date(2026, 12, 14)),
    (datetime(2026, 12, 14, 16, 0, 0, tzinfo=UTC), False, date(2026, 12, 14)),
    (datetime(2026, 12, 14, 16, 0, 1, tzinfo=UTC), True, date(2026, 12, 15)),
    (datetime(2026, 12, 14, 16, 0, 0, 1, tzinfo=UTC), True, date(2026, 12, 15)),
])
def test_cutoff_is_strictly_after_1700_paris_time(utc_time, after_cutoff, deemed):
    result = deadline(utc_time)
    assert (result.after_cutoff, result.deemed_pickup_date) == (after_cutoff, deemed)


@pytest.mark.parametrize("utc_time, after_cutoff, due", [
    # 29/03/2026: summer time starts (UTC+2); 15:00:01 UTC is 17:00:01 in Paris.
    (datetime(2026, 3, 29, 15, 0, 1, tzinfo=UTC), True, date(2026, 4, 1)),
    (datetime(2026, 3, 29, 14, 59, 59, tzinfo=UTC), False, date(2026, 3, 31)),
    # 25/10/2026: winter time resumes (UTC+1); 16:00:00 UTC is exactly 17:00 in Paris.
    (datetime(2026, 10, 25, 16, 0, 0, tzinfo=UTC), False, date(2026, 10, 27)),
    (datetime(2026, 10, 25, 16, 0, 1, tzinfo=UTC), True, date(2026, 10, 28)),
])
def test_dst_change_days_use_the_paris_offset(utc_time, after_cutoff, due):
    result = deadline(utc_time)
    assert (result.after_cutoff, result.deadline) == (after_cutoff, due)


@pytest.mark.parametrize("local, deemed, due, literal", [
    (datetime(2026, 12, 19, 10), date(2026, 12, 19), date(2026, 12, 22), True),
    (datetime(2026, 12, 19, 18), date(2026, 12, 21), date(2026, 12, 23), False),
    (datetime(2026, 12, 25, 10), date(2026, 12, 25), date(2026, 12, 29), True),
    (datetime(2026, 12, 24, 18), date(2026, 12, 28), date(2026, 12, 30), False),
])
def test_saturday_and_holiday_pickups(local, deemed, due, literal):
    result = deadline(local.replace(tzinfo=PARIS))
    assert (result.deemed_pickup_date, result.deadline) == (deemed, due)
    assert ("HYP-R01" in result.hypotheses) is literal


def test_naive_datetime_is_read_as_paris_wall_time():
    naive = deadline(datetime(2026, 12, 18, 17, 30))
    aware = deadline(datetime(2026, 12, 18, 16, 30, tzinfo=UTC))
    assert naive.deadline == aware.deadline == date(2026, 12, 23)
    assert naive.pickup_at_utc == aware.pickup_at_utc
    assert "HYP-006" in naive.hypotheses and "HYP-006" not in aware.hypotheses


@pytest.mark.parametrize("facts, missing", [
    (dict(pickup_at=None), ("pickup_at",)),
    (dict(dimensions=None), ("dimensions",)),
    (dict(distance_km=None), ("distance_km",)),
    (dict(countries=(None, "FR")), ("pickup_country",)),
    (dict(countries=(None, None), distance_km=None),
     ("pickup_country", "delivery_country", "distance_km")),
])
def test_missing_data_makes_the_deadline_not_computable(facts, missing):
    arguments = {"pickup_at": MONDAY, **facts}
    result = deadline(**arguments)
    assert (result.status, result.deadline, result.missing) == ("not_computable", None, missing)
    assert result.requires_human
    assert "non calculable" in result.explanation


def test_big_parcel_without_countries_keeps_its_15_days_but_no_tariff_code():
    result = deadline(MONDAY, BIG, None, (None, None))
    assert (result.status, result.deadline, result.service_code) == (
        "computed", date(2027, 1, 6), None,
    )


@pytest.mark.parametrize("pickup_at", [
    datetime(2028, 12, 20, 10, tzinfo=PARIS), datetime(2025, 12, 30, 10, tzinfo=PARIS),
])
def test_uncovered_calendar_year_is_not_computable(pickup_at):
    result = deadline(pickup_at, BIG)
    assert result.status == "not_computable" and "calendar_not_covered" in result.reasons
    assert result.deadline is None


def test_declared_dimensions_are_a_flagged_fallback():
    result = compute_deadline(DeadlineRequest(
        pickup_at=MONDAY, declared=SMALL, distance_km=150,
        pickup_country="FR", delivery_country="FR",
    ))
    assert (result.dimension_source, result.provisional) == ("declared", True)
    assert "declared_dimensions_only" in result.reasons and result.deadline == date(2026, 12, 16)


def test_suspension_neutralises_covered_working_days_only():
    blizzard = Suspension("force_majeure", datetime(2026, 12, 15, 8), datetime(2026, 12, 16, 9))
    result = deadline(MONDAY, suspensions=(blizzard,))
    assert (result.base_deadline, result.deadline) == (date(2026, 12, 16), date(2026, 12, 18))
    assert result.suspended_working_days == 2 and "HYP-R02" in result.hypotheses
    weekend = Suspension("customs_hold", date(2026, 12, 19), date(2026, 12, 20))
    later = Suspension("delivery_change_requested", date(2026, 12, 17), date(2026, 12, 17))
    unchanged = deadline(MONDAY, suspensions=(weekend, later))
    assert unchanged.deadline == date(2026, 12, 16) and unchanged.suspended_working_days == 0


def test_deadline_is_met_until_the_end_of_the_last_day_in_paris():
    assert sla_met(date(2026, 12, 16), datetime(2026, 12, 16, 23, 30, tzinfo=PARIS))
    assert not sla_met(date(2026, 12, 16), datetime(2026, 12, 16, 23, 30, tzinfo=UTC))
    assert sla_status(date(2026, 12, 16), as_of=date(2026, 12, 16)) == "pending"
    assert sla_status(date(2026, 12, 16), as_of=date(2026, 12, 17)) == "breached"
    assert sla_status(None, date(2026, 12, 15)) == "unknown"


@pytest.mark.parametrize("build", [
    lambda: Dimensions(-1, 20, 10),
    lambda: Dimensions(True, 20, 10),
    lambda: DeadlineRequest(pickup_at=date(2026, 12, 14)),
    lambda: DeadlineRequest(distance_km=float("nan")),
    lambda: DeadlineRequest(pickup_country="FRA"),
    lambda: Suspension("strike", date(2026, 12, 15), date(2026, 12, 16)),
    lambda: deadline(MONDAY, suspensions=(
        Suspension("force_majeure", date(2026, 12, 16), date(2026, 12, 15)),
    )),
])
def test_malformed_inputs_are_rejected(build):
    with pytest.raises((TypeError, ValueError)):
        build()


def test_record_is_journal_ready(tmp_path):
    record = deadline(MONDAY, parcel_id="COLIS-1").to_record()
    json.dumps(record, allow_nan=False)
    assert (record["decision_id"], record["decider"], record["requires_human"]) == (
        "DEC-001", "rule", False,
    )
    assert record["policy_version"] == "contract-rules-2026-12-15.v1"
    assert record["inputs"]["pickup_at_utc"] == "2026-12-14T09:00:00+00:00"
    assert record["thresholds"]["working_days"] == 2
    assert record["outcome"]["deadline"] == "2026-12-16"
    journal = AuditJournal(tmp_path / "journal.jsonl")
    journal.record(
        "r4t_rules.deadline", record["inputs"], record["outcome"],
        policy_version=record["policy_version"], deployment="r4t-rules",
        summary={"requires_human": record["requires_human"]},
        metadata={"decision_id": record["decision_id"], "thresholds": record["thresholds"]},
    )
    event = json.loads((tmp_path / "journal.jsonl").read_text(encoding="utf-8"))
    assert event["metadata"]["decision_id"] == "DEC-001"
