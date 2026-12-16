from copy import deepcopy

import pytest
from pydantic import ValidationError

from app.models import PlanRequest
from app.planner import compare_plan, plan
from app.sla import exposure


def test_equality_on_time_and_selected_overdue(payload):
    payload["parcels"][0]["sla_refund_percent"] = 25
    request = PlanRequest.model_validate(payload)
    assert exposure(request, {"p1"})["potential_loss_cents"] == 0
    payload["parcels"][0]["due"] = "2026-12-23"
    result = exposure(PlanRequest.model_validate(payload), {"p1"})
    assert result["selected_loss_cents"] == 500
    assert result["deferred_loss_cents"] == 0
    assert result["rows"][0]["late_days"] == 1


@pytest.mark.parametrize("rate,price,expected", [
    (25, 2, 1), (50, 1, 1), (75, 2, 2), (100, 19, 19), (25, 0, 0),
])
def test_contract_rates_and_half_up_cents(payload, rate, price, expected):
    payload["parcels"][0].update(sla_refund_percent=rate, revenue_cents=price)
    result = exposure(PlanRequest.model_validate(payload), set())
    assert result["potential_loss_cents"] == expected
    assert result["scenario_ceiling_cents"] == expected


def test_provided_planning_crosses_deadline_without_double_count(payload):
    payload["next_presentation_date"] = "2026-12-26"
    base = payload["parcels"][0]
    base.update(sla_refund_percent=50, due="2026-12-23")
    payload["parcels"] = [
        base,
        dict(base, id="p2", due="2026-12-25"),
        dict(base, id="p3", due="2026-12-26"),
    ]
    result = exposure(PlanRequest.model_validate(payload), {"p1"})
    assert result["at_risk"] == 2
    assert {row["id"] for row in result["rows"]} == {"p1", "p2"}
    assert result["selected_loss_cents"] == result["deferred_loss_cents"] == 1000
    assert result["potential_loss_cents"] == result["known_loss_cents"] == 2000
    assert result["rows"][1]["assumed_delivery"] == "2026-12-26"


def test_missing_rate_is_unknown_only_when_late(payload):
    base = payload["parcels"][0]
    payload["parcels"] = [base, dict(base, id="known", sla_refund_percent=25)]
    request = PlanRequest.model_validate(payload)
    result = exposure(request, set())
    assert result["potential_loss_cents"] is None
    assert result["deferred_loss_cents"] is None
    assert result["selected_loss_cents"] == 0
    assert result["known_loss_cents"] == 500
    assert result["scenario_ceiling_cents"] == 2500
    assert result["unpriced"] == 1
    assert result["rows"][0]["loss_cents"] is None
    assert result["rows"][0]["rate_percent"] is None
    assert result["rows"][0]["ceiling_rate_percent"] == 100
    assert exposure(request, {"p1", "known"})["potential_loss_cents"] == 0
    assert exposure(request, {"p1", "known"})["scenario_ceiling_cents"] == 0
    result = exposure(request, {"known"})
    assert result["potential_loss_cents"] is None
    payload["parcels"][0]["due"] = "2026-12-23"
    result = exposure(PlanRequest.model_validate(payload), {"p1", "known"})
    assert result["selected_loss_cents"] is None
    assert result["deferred_loss_cents"] == 0


@pytest.mark.parametrize("change", [
    {"deferral_days": 2}, {"extra_budget_cents": 5000},
    {"next_presentation_date": "2026-12-24"},
])
def test_manual_delay_redundant_cap_and_invalid_planning_rejected(payload, change):
    payload.update(change)
    with pytest.raises(ValidationError):
        PlanRequest.model_validate(payload)


@pytest.mark.parametrize("rate", [0, -25, 20, 101, 25.5, "private"])
def test_invalid_rate_rejected(payload, rate):
    payload["parcels"][0]["sla_refund_percent"] = rate
    with pytest.raises(ValidationError):
        PlanRequest.model_validate(payload)


@pytest.mark.parametrize("price", [-1, 1.5, 1_000_001, float("nan")])
def test_invalid_transport_base_rejected(payload, price):
    payload["parcels"][0]["revenue_cents"] = price
    with pytest.raises(ValidationError):
        PlanRequest.model_validate(payload)


def test_comparison_same_immutable_request_and_no_fabricated_difference(payload):
    original = deepcopy(payload)
    request = PlanRequest.model_validate(payload)
    result = compare_plan(request)
    assert payload == original
    assert request.model_dump() == PlanRequest.model_validate(original).model_dump()
    assert result["comparison"]["same_selection"]
    assert result["comparison"]["shared_count"] == 1
    for mode in ("normal", "sensitive"):
        expected = plan(request.model_copy(update={"mode": mode}))
        summary = result["comparison"][mode]
        assert summary["metrics"] == expected["metrics"]
        assert summary["blockers"] == expected["blockers"]
        assert summary["exclusive_ids"] == []
        assert summary["sla"]["potential_loss_cents"] == expected["sla"]["potential_loss_cents"]
    assert result["metrics"]["margin_cents"] == -18000  # Before conditional SLA.


def test_comparison_does_not_invent_a_separate_budget_per_period(payload):
    payload["additional_cost_cents"] = 3000
    result = compare_plan(PlanRequest.model_validate(payload))
    assert not result["blockers"]
    assert not result["comparison"]["sensitive"]["blockers"]
    assert not result["comparison"]["normal"]["blockers"]


@pytest.mark.parametrize("next_date,delivery,late_days", [
    ("2026-12-25", "2026-12-25", 1),
    ("2027-01-04", "2027-01-04", 11),
    (None, None, None),
])
def test_sla_uses_source_date_not_an_implicit_two_day_delay(payload, next_date, delivery, late_days):
    payload.update(next_presentation_date=next_date)
    payload["parcels"][0]["sla_refund_percent"] = 25
    result = exposure(PlanRequest(**payload), set())
    assert result["rows"][0]["assumed_delivery"] == delivery
    assert result["rows"][0]["late_days"] == late_days
    assert result["unknown_delivery"] == (1 if delivery is None else 0)
    assert result["potential_loss_cents"] == (500 if delivery else None)
    assert result["scenario_ceiling_cents"] == 500


@pytest.mark.parametrize("change", [{"available": False}, {"damage_hold": True},
                                   {"weight_kg": 26}, {"height_cm": 101}])
def test_unresolved_inadmissible_parcel_has_no_fictional_delivery_date(payload, change):
    payload["parcels"][0].update(change, sla_refund_percent=25)
    result = plan(PlanRequest(**payload))["sla"]
    assert result["unknown_delivery"] == 1
    assert result["rows"][0]["assumed_delivery"] is None
    assert result["potential_loss_cents"] is None
    assert result["known_loss_cents"] == 0
    assert result["scenario_ceiling_cents"] == 500


def test_scenario_ceiling_distinguishes_known_loss_and_two_kinds_of_uncertainty(payload):
    base = {**payload["parcels"][0], "sla_refund_percent": 25, "due": "2026-12-23"}
    payload["parcels"] = [
        base,
        dict(base, id="unknown-date", available=False, due="2027-01-04"),
        dict(base, id="unknown-rate", sla_refund_percent=None, revenue_cents=101),
    ]
    result = exposure(PlanRequest(**payload), {"p1", "unknown-rate"})
    assert result["potential_loss_cents"] is None
    assert result["known_loss_cents"] == 500
    assert result["scenario_ceiling_cents"] == 1101
    assert result["selected_ceiling_cents"] == 601
    assert result["deferred_ceiling_cents"] == 500
    assert sum(row["ceiling_cents"] for row in result["rows"]) == 1101
    by_id = {row["id"]: row for row in result["rows"]}
    assert by_id["unknown-date"]["assumed_delivery"] is None
    assert by_id["unknown-date"]["ceiling_rate_percent"] == 25
    assert by_id["unknown-rate"]["rate_percent"] is None
    assert by_id["unknown-rate"]["ceiling_rate_percent"] == 100
