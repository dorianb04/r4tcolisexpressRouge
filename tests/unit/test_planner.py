from copy import deepcopy
from datetime import date

import pytest
from pydantic import ValidationError

from app.models import VEHICLES, Parcel, PlanRequest
from app.packing import Box, loading_sequence, pack, support, unloading_sequence
from app.planner import plan


def test_excludes_unavailable_damage_robot_and_fragile(payload):
    parcels = []
    for identifier, change in (
        ("absent", {"available": False}),
        ("damage", {"damage_hold": True}),
        ("heavy", {"weight_kg": 26}),
        ("large", {"height_cm": 101}),
    ):
        parcels.append({**payload["parcels"][0], "id": identifier, **change})
    payload["parcels"] = parcels
    result = plan(PlanRequest(**payload))
    assert result["metrics"]["selected"] == 0
    assert len({p["reason"] for p in result["excluded"]}) == 4
    payload["robot_id"] = "swift"
    payload["parcels"] = [{**parcels[0], "available": True, "fragile": True}]
    assert "fragiles" in plan(PlanRequest(**payload))["excluded"][0]["reason"]


def test_normal_and_sensitive_have_distinct_tiebreaks(payload):
    payload["parcels"] = [
        {**payload["parcels"][0], "id": "earlier", "due": "2026-12-25"},
        {**payload["parcels"][0], "id": "profit", "revenue_cents": 5_000,
         "due": "2026-12-27"},
    ]
    sensitive = plan(PlanRequest(**payload))
    payload["mode"] = "normal"
    normal = plan(PlanRequest(**payload))
    assert sensitive["placements"][0]["id"] == "earlier"
    assert normal["placements"][0]["id"] == "profit"


def test_engagement_precedes_profit_in_normal_mode(payload):
    payload["mode"] = "normal"
    payload["parcels"].append({
        **payload["parcels"][0], "id": "rich", "due": "2027-01-02",
        "revenue_cents": 100_000,
    })
    assert plan(PlanRequest(**payload))["placements"][0]["id"] == "p1"


def test_two_reports_exclusion_always_requires_arbitration(payload):
    payload["parcels"][0].update(reports=2, due="2027-01-01", available=False)
    result = plan(PlanRequest(**payload))
    assert result["excluded"][0]["arbitration"]
    assert any("reports" in reason for reason in result["blockers"])


def test_scenario_cost_is_not_a_second_daily_envelope(payload):
    payload.update(additional_cost_cents=8001)
    result = plan(PlanRequest(**payload))
    assert not result["blockers"]  # Approval checks the shared depot/day budget.
    assert result["metrics"]["cost_cents"] == 28001


@pytest.mark.parametrize("stacking", [False, True])
def test_geometry_no_overlap_capacity_and_determinism(payload, stacking):
    payload["parcels"] = [
        {**payload["parcels"][0], "id": f"p{i}", "length_cm": 30 + i % 4 * 10,
         "width_cm": 20 + i % 5 * 10, "weight_kg": 20, "revenue_cents": 2000 + i,
         "stackable": stacking, "max_supported_load_kg": 100 if stacking else 0}
        for i in range(100)
    ]
    original = deepcopy(payload)
    result = plan(PlanRequest(**payload))
    vehicle = result["vehicle"]
    assert payload == original
    assert result == plan(PlanRequest(**payload))
    assert result["metrics"]["weight_kg"] <= vehicle["payload_kg"]
    assert result["metrics"]["floor_percent"] <= 100
    assert result["metrics"]["volume_percent"] <= 100
    assert len(result["placements"]) + len(result["excluded"]) == 100
    for i, a in enumerate(result["placements"]):
        assert a["x"] >= 0 and a["y"] >= 0 and a["z"] >= 0
        assert a["x"] + a["length"] <= vehicle["length_cm"]
        assert a["y"] + a["width"] <= vehicle["width_cm"]
        assert a["z"] + a["height"] <= vehicle["height_cm"]
        assert a["supported_load_kg"] <= a["max_supported_load_kg"]
        if not stacking:
            assert a["z"] == 0
        for b in result["placements"][i + 1:]:
            assert (a["x"] + a["length"] <= b["x"]
                    or b["x"] + b["length"] <= a["x"]
                    or a["y"] + a["width"] <= b["y"]
                    or b["y"] + b["width"] <= a["y"]
                    or a["z"] + a["height"] <= b["z"]
                    or b["z"] + b["height"] <= a["z"])


def test_vehicle_payload_independently_of_floor_area(payload):
    payload["vehicle_id"] = "compact-demo"
    payload["parcels"] = [
        {**payload["parcels"][0], "id": f"p{i}", "length_cm": 10,
         "width_cm": 10, "height_cm": 10, "weight_kg": 25}
        for i in range(20)
    ]
    result = plan(PlanRequest(**payload))
    assert result["metrics"]["weight_kg"] == 400
    assert len(result["excluded"]) == 4
    assert all("Charge utile" in p["reason"] for p in result["excluded"])


def test_priority_for_declared_occasion(payload):
    payload["parcels"][0].update(due="2027-01-03", occasion="2026-12-24")
    assert plan(PlanRequest(**payload))["placements"][0]["priority"] == 2
    payload["parcels"][0]["occasion"] = "2026-12-25"
    assert plan(PlanRequest(**payload))["placements"][0]["priority"] == 4


@pytest.mark.parametrize("change", [
    {"weight_kg": 0}, {"weight_kg": float("nan")}, {"weight_kg": float("inf")},
    {"length_cm": -1}, {"revenue_cents": -1}, {"due": "bad-date"},
    {"reports": -1}, {"influence": 10},
])
def test_invalid_or_unrecognized_data_rejected(payload, change):
    payload["parcels"][0].update(change)
    with pytest.raises(ValidationError):
        PlanRequest(**payload)


def test_duplicate_ids_and_unbounded_lots_rejected(payload):
    payload["parcels"] *= 2
    with pytest.raises(ValidationError):
        PlanRequest(**payload)
    payload["parcels"] *= 51
    with pytest.raises(ValidationError):
        PlanRequest(**payload)


def test_original_deadline_retained(request_model):
    result = plan(request_model)
    assert request_model.parcels[0].due == date(2026, 12, 24)
    assert result["simulation"] is True


@pytest.fixture
def cube_vehicle(monkeypatch):
    for axis in ("length_cm", "width_cm", "height_cm"):
        monkeypatch.setitem(VEHICLES[0], axis, 100)
    return VEHICLES[0]


def test_eight_boxes_fill_exact_cube_with_real_stacking(payload, cube_vehicle):
    payload["parcels"] = [
        {**payload["parcels"][0], "id": f"p{i}", "length_cm": 50,
         "width_cm": 50, "height_cm": 50, "stackable": True,
         "max_supported_load_kg": 20}
        for i in range(8)
    ]
    result = plan(PlanRequest(**payload))
    assert result["metrics"]["selected"] == 8
    assert result["metrics"]["floor_only_selected"] == 4
    assert result["metrics"]["stacked"] == 4
    assert result["metrics"]["volume_percent"] == 100
    assert result["metrics"]["loaded_volume_m3"] == 1
    assert result["metrics"]["vehicle_volume_m3"] == 1
    assert not result["blockers"]
    assert {p["z"] for p in result["placements"]} == {0, 50}
    order = result["load_order"]
    for placed in result["placements"]:
        assert all(order.index(s) < order.index(placed["id"]) for s in placed["supports"])
        if placed["z"]:
            assert placed["supports"]
        for other in result["placements"]:
            if (placed["x"] + placed["length"] <= other["x"]
                    and placed["y"] < other["y"] + other["width"]
                    and other["y"] < placed["y"] + placed["width"]
                    and placed["z"] < other["z"] + other["height"]
                    and other["z"] < placed["z"] + placed["height"]):
                assert order.index(placed["id"]) < order.index(other["id"])

    for p in payload["parcels"]:
        p.update(stackable=False, max_supported_load_kg=0)
    floor = plan(PlanRequest(**payload))
    assert floor["metrics"]["selected"] == 4
    assert floor["metrics"]["volume_percent"] == 50
    assert floor["blockers"]


@pytest.mark.parametrize("capacity,expected", [(19.9999, 2), (20, 3)])
def test_cumulative_load_reaches_all_ancestors(payload, cube_vehicle, capacity, expected):
    payload["parcels"] = [
        {**payload["parcels"][0], "id": f"p{i}", "length_cm": 100,
         "width_cm": 100, "height_cm": 30, "stackable": True,
         "max_supported_load_kg": capacity}
        for i in range(3)
    ]
    result = plan(PlanRequest(**payload))
    assert result["metrics"]["selected"] == expected
    assert sorted(p["supported_load_kg"] for p in result["placements"]) == (
        [0, 10] if expected == 2 else [0, 10, 20])


def test_full_support_and_shared_ancestors_not_double_counted(payload, cube_vehicle):
    base = {**payload["parcels"][0], "length_cm": 100, "width_cm": 100,
            "height_cm": 10, "stackable": True, "max_supported_load_kg": 25}
    parcels = [
        Parcel(**{**base, "id": "base"}),
        Parcel(**{**base, "id": "left", "length_cm": 50, "max_supported_load_kg": 5}),
        Parcel(**{**base, "id": "right", "length_cm": 50, "max_supported_load_kg": 5}),
        Parcel(**{**base, "id": "top", "weight_kg": 5, "stackable": False,
                  "max_supported_load_kg": 0}),
    ]
    boxes, excluded = pack(parcels, cube_vehicle, compact=False)
    assert not excluded
    assert boxes[-1].supports == ("left", "right")
    assert [b.above_g for b in boxes] == [25_000, 5_000, 5_000, 0]
    assert loading_sequence(boxes)[-1] == "top"
    # One missing half-support must not be accepted as a floating bridge.
    candidate = Box(parcels[-1], 0, 0, 20, 100, 100, 10)
    assert support(candidate, boxes[:2]) is None
    # Touching a fragile/non-stackable support is forbidden even when coverage is full.
    boxes[1].parcel = parcels[1].model_copy(update={"stackable": False, "fragile": True})
    assert support(candidate, boxes[:3]) is None


def test_rounding_never_overstates_support_capacity(payload, cube_vehicle):
    payload["parcels"] = [
        {**payload["parcels"][0], "id": f"p{i}", "length_cm": 100,
         "width_cm": 100, "height_cm": 50, "stackable": True,
         "weight_kg": 1.0001, "max_supported_load_kg": 1.0009}
        for i in range(2)
    ]
    assert plan(PlanRequest(**payload))["metrics"]["selected"] == 1


@pytest.mark.parametrize("change", [
    {"stackable": True},
    {"stackable": True, "max_supported_load_kg": 10, "fragile": True},
    {"max_supported_load_kg": 10},
    {"max_supported_load_kg": float("nan")},
    {"max_supported_load_kg": -1},
    {"can_tilt": True, "can_rotate": False},
])
def test_unsafe_stacking_declarations_rejected(payload, change):
    payload["parcels"][0].update(change)
    with pytest.raises(ValidationError):
        PlanRequest(**payload)


def test_vertical_tilt_requires_explicit_permission(payload, cube_vehicle, monkeypatch):
    monkeypatch.setitem(cube_vehicle, "height_cm", 40)
    payload["parcels"][0].update(length_cm=40, width_cm=60, height_cm=100)
    assert not plan(PlanRequest(**payload))["placements"]
    payload["parcels"][0]["can_tilt"] = True
    placement = plan(PlanRequest(**payload))["placements"][0]
    assert placement["height"] == 40
    assert placement["tilted"]
    assert placement["length"] * placement["width"] * placement["height"] == 240_000


def test_tilt_permission_does_not_certify_side_wall_load_capacity(payload):
    parcel = Parcel(**{**payload["parcels"][0], "length_cm": 40,
                       "width_cm": 100, "height_cm": 100, "can_tilt": True,
                       "stackable": True, "max_supported_load_kg": 100})
    tilted = Box(parcel, 0, 0, 0, 100, 100, 40)
    top = Box(parcel.model_copy(update={"id": "top"}), 0, 0, 40, 100, 100, 40)
    assert support(top, [tilted]) is None
    assert tilted.serialize(4)["max_supported_load_kg"] == 0


def test_horizontal_rotation_permission_respected(payload, cube_vehicle, monkeypatch):
    monkeypatch.setitem(cube_vehicle, "width_cm", 60)
    payload["parcels"][0].update(length_cm=60, width_cm=100, height_cm=40, can_rotate=False)
    assert not plan(PlanRequest(**payload))["placements"]
    payload["parcels"][0]["can_rotate"] = True
    placement = plan(PlanRequest(**payload))["placements"][0]
    assert (placement["length"], placement["width"], placement["height"]) == (100, 60, 40)


def test_multistart_places_support_before_priority_box_without_dropping_it(payload, cube_vehicle):
    payload["parcels"] = [
        {**payload["parcels"][0], "id": "promise", "length_cm": 50,
         "width_cm": 100, "height_cm": 50},
        {**payload["parcels"][0], "id": "base", "length_cm": 100,
         "width_cm": 100, "height_cm": 50, "due": "2027-01-02",
         "stackable": True, "max_supported_load_kg": 10},
    ]
    request = PlanRequest(**payload)
    naive, _ = pack(request.parcels, cube_vehicle, compact=True)
    assert len(naive) == 1
    result = plan(request)
    assert result["metrics"]["selected"] == 2
    assert result["metrics"]["volume_percent"] == 75
    assert result["load_order"] == ["base", "promise"]
    assert not result["blockers"]


@pytest.mark.parametrize("mode,expected", [
    ("normal", {"big"}), ("sensitive", {"small-0", "small-1"}),
])
def test_seasonal_objective_under_real_capacity(payload, cube_vehicle, mode, expected):
    payload.update(mode=mode)
    common = {**payload["parcels"][0], "width_cm": 100, "height_cm": 100,
              "due": "2027-01-02"}
    payload["parcels"] = [
        {**common, "id": "big", "length_cm": 100, "revenue_cents": 100_000},
        *[{**common, "id": f"small-{i}", "length_cm": 50} for i in range(2)],
    ]
    assert {p["id"] for p in plan(PlanRequest(**payload))["placements"]} == expected
    payload["parcels"][0].update(due="2026-12-24", revenue_cents=1)
    assert {p["id"] for p in plan(PlanRequest(**payload))["placements"]} == {"big"}


def test_volume_is_optimized_when_service_and_revenue_are_equal(payload, cube_vehicle):
    payload.update(mode="normal")
    common = {**payload["parcels"][0], "width_cm": 100, "height_cm": 100,
              "due": "2027-01-02"}
    payload["parcels"] = [
        {**common, "id": "small", "length_cm": 50},
        {**common, "id": "big", "length_cm": 100},
    ]
    result = plan(PlanRequest(**payload))
    assert [p["id"] for p in result["placements"]] == ["big"]
    assert result["metrics"]["volume_percent"] == 100


@pytest.mark.parametrize("mode", ["normal", "sensitive"])
def test_last_feasible_departure_protects_tomorrows_promise(payload, mode):
    payload.update(mode=mode, vehicle_id="compact-demo", next_presentation_date="2026-12-26")
    common = {**payload["parcels"][0], "length_cm": 100, "width_cm": 100,
              "height_cm": 100, "can_rotate": False}
    payload["parcels"] = [
        {**common, "id": "last-chance", "height_cm": 90, "due": "2026-12-25"},
        {**common, "id": "can-wait", "due": "2027-01-03", "revenue_cents": 5000},
    ]
    result = plan(PlanRequest(**payload))
    assert [p["id"] for p in result["placements"]] == ["last-chance"]
    assert result["placements"][0]["priority"] == 1
    assert "2026-12-26" in result["placements"][0]["priority_reason"]
    assert not result["blockers"]
    payload["parcels"][0]["available"] = False
    assert plan(PlanRequest(**payload))["rule_checks"][0]["status"] == "blocked"


def test_unknown_planning_does_not_invent_a_presentation(payload):
    payload.update(next_presentation_date=None)
    result = plan(PlanRequest(**payload))
    assert result["rule_checks"][0]["status"] == "pending"
    assert any("inconnue" in reason for reason in result["blockers"])
    payload.update(next_presentation_date="2026-12-25")
    payload["parcels"][0].update(due="2026-12-25")
    assert plan(PlanRequest(**payload))["placements"][0]["priority"] == 4
    payload["next_presentation_date"] = "2026-12-24"
    with pytest.raises(ValidationError, match="apres le depart"):
        PlanRequest(**payload)


def test_first_stop_has_a_clear_rear_door_extraction_path(payload):
    common = {**payload["parcels"][0], "length_cm": 80, "width_cm": 100,
              "height_cm": 100, "can_rotate": False}
    first = Parcel(**{**common, "id": "first-stop", "stop": 1})
    later = Parcel(**{**common, "id": "later-stop", "stop": 2})
    assert unloading_sequence([
        Box(first, 0, 0, 0, 80, 100, 100),
        Box(later, 80, 0, 0, 80, 100, 100),
    ]) is None
    payload["parcels"] = [first.model_dump(), later.model_dump()]
    result = plan(PlanRequest(**payload))
    assert result["metrics"]["selected"] == 2
    assert result["unload_order"] == ["first-stop", "later-stop"]
    by_id = {p["id"]: p for p in result["placements"]}
    assert by_id["first-stop"]["x"] > by_id["later-stop"]["x"]
    assert result["load_order"] == ["later-stop", "first-stop"]
    assert not result["blockers"]


def test_future_stop_cannot_rest_on_first_stop_parcel(payload, cube_vehicle):
    base = {**payload["parcels"][0], "length_cm": 100, "width_cm": 100,
            "height_cm": 50, "stackable": True, "max_supported_load_kg": 20}
    early = Parcel(**{**base, "id": "early", "stop": 1})
    late = Parcel(**{**base, "id": "late", "stop": 2})
    assert unloading_sequence([
        Box(early, 0, 0, 0, 100, 100, 50),
        Box(late, 0, 0, 50, 100, 100, 50, supports=("early",)),
    ]) is None
    payload["parcels"] = [early.model_dump(), late.model_dump()]
    result = plan(PlanRequest(**payload))
    assert result["unload_order"] == ["early", "late"]
    assert result["load_order"] == ["late", "early"]
    assert next(p for p in result["placements"] if p["id"] == "early")["z"] == 50
