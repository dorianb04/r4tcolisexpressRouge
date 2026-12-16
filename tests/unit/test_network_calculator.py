from datetime import timedelta
from decimal import Decimal

import pytest
from pydantic import ValidationError

from r4t_network.calculator import NotComparable, allocate, compare
from r4t_network.fixture import fixture
from r4t_network.models import Factor, Parameters, Study


def mutate(study, change):
    data = study.model_dump()
    change(data)
    return Study.model_validate(data)


def test_synthetic_oracle_counts_full_paths_empty_returns_costs_and_service():
    result = compare(fixture())
    assert [
        (item.km, item.empty_km, item.emissions_kgco2e, item.cost_eur)
        for item in result.evaluations
    ] == [
        (Decimal(400), Decimal(200), Decimal(120), Decimal(370)),
        (Decimal(280), Decimal(135), Decimal(84), Decimal(277)),
        (Decimal(410), Decimal(205), Decimal(123), Decimal(384)),
    ]
    for item in result.evaluations:
        assert item.feasibility == "feasible"
        assert item.decision_eligible
        assert item.comparison_eligible
        assert item.comparison_reason is None
        assert item.demand_count == item.served_count == item.on_time_count == 24
        assert item.service_percent == 100
        assert not item.unserved_count and not item.late_count and not item.unknown_count
        assert item.intensity_kgco2e_per_served == item.emissions_kgco2e / 24
    assert result.evaluations[1].emissions_saving_kgco2e == 36
    assert result.evaluations[1].emissions_saving_percent == 30
    assert result.evaluations[1].cost_saving_eur == 93
    assert result.evaluations[2].emissions_saving_kgco2e == -3
    assert result.evaluations[2].intensity_saving_kgco2e < 0
    assert result.evaluations[2].cost_saving_eur == -14


@pytest.mark.parametrize("difference", ["count", "mass", "deadline", "horizon"])
def test_network_demand_or_period_changes_refuse_comparison(difference):
    def change(data):
        alternative = data["scenarios"][1]
        if difference == "count":
            alternative["demand"] = alternative["demand"][:20]
        elif difference == "mass":
            alternative["demand"][0]["mass_kg"] += 1
        elif difference == "deadline":
            alternative["demand"][0]["deadline"] += timedelta(hours=1)
        else:
            alternative["horizon"]["end"] += timedelta(hours=1)

    with pytest.raises(NotComparable, match="identiques"):
        compare(mutate(fixture(), change))


def test_network_1100_kg_segment_cannot_fit_1000_kg_or_be_retained():
    def change(data):
        for scenario in data["scenarios"]:
            scenario["demand"][0]["mass_kg"] = Decimal(180)

    result = compare(mutate(fixture(), change))
    assert result.evaluations[0].feasibility == "feasible"
    for item in result.evaluations[1:]:
        assert max(trip.mass_kg for trip in item.trips) == 1100
        assert item.feasibility == "infeasible"
        assert not item.decision_eligible
        assert any(issue.code == "capacity" and "1100" in issue.message for issue in item.issues)
        assert item.unserved_count == 24


def test_network_100_km_loaded_and_100_empty_are_60_not_30_kgco2e():
    reference = compare(fixture()).evaluations[0]
    vehicle = [trip for trip in reference.trips if trip.vehicle_id == "V1"]
    assert [trip.empty for trip in vehicle] == [False, True]
    assert sum(trip.emissions_kgco2e for trip in vehicle) == 60
    assert vehicle[1].unallocated_kgco2e == 30
    assert vehicle[1].factor.synthetic
    assert vehicle[1].distance_source.method == "synthetic-matrix"


def test_network_degraded_reference_keeps_diagnostics_without_comparative_gains():
    def change(data):
        # Reference only serves half the demand; alternatives retain all 24 parcels.
        data["scenarios"][0]["trips"] = data["scenarios"][0]["trips"][:2]

    baseline, alternative, _ = compare(mutate(fixture(), change)).evaluations
    assert baseline.served_count == 12
    assert alternative.served_count == 24
    assert alternative.emissions_kgco2e > baseline.emissions_kgco2e
    for item in (baseline, alternative):
        assert not item.comparison_eligible
        assert item.comparison_reason == "Non comparable — référence non admissible"
        assert item.intensity_kgco2e_per_served is None
        assert item.emissions_saving_kgco2e is None
        assert item.emissions_saving_percent is None
        assert item.intensity_saving_kgco2e is None
        assert item.cost_saving_eur is None


@pytest.mark.parametrize("parameters", [
    Parameters(capacity_kg=900),
    Parameters(consolidation_delay_hours=8),
])
def test_degraded_alternative_suppresses_gains_and_intensity_but_keeps_absolute_diagnostics(
    parameters,
):
    baseline, alternative, _ = compare(fixture(parameters)).evaluations
    assert baseline.comparison_eligible
    assert not alternative.decision_eligible and not alternative.comparison_eligible
    assert alternative.comparison_reason == "Non comparable — scénario non admissible"
    assert alternative.emissions_kgco2e == 84
    assert alternative.cost_eur == 277
    assert alternative.km == 280
    assert alternative.issues
    assert alternative.intensity_kgco2e_per_served is None
    assert alternative.emissions_saving_kgco2e is None
    assert alternative.emissions_saving_percent is None
    assert alternative.intensity_saving_kgco2e is None
    assert alternative.cost_saving_eur is None


def test_infeasible_reference_blocks_gains_even_when_every_parcel_is_on_time():
    study = mutate(fixture(), lambda data: data["scenarios"][0]["trips"].pop(1))
    result = compare(study).evaluations
    assert result[0].on_time_count == 24
    assert result[0].feasibility == "infeasible"
    assert result[1].decision_eligible
    for item in result:
        assert not item.comparison_eligible
        assert item.comparison_reason == "Non comparable — référence non admissible"
        assert item.intensity_kgco2e_per_served is None
        assert item.emissions_saving_kgco2e is None
        assert item.emissions_saving_percent is None
        assert item.intensity_saving_kgco2e is None
        assert item.cost_saving_eur is None


def test_network_revision_binds_inputs_results_and_calculator_without_mutating_previous():
    first = compare(fixture())
    decision = {"revision": first.revision, "scenario": "S1", "outcome": "retain"}
    second = compare(fixture(Parameters(factor_value=Decimal("0.4"))))
    assert first.revision == compare(fixture()).revision
    assert first.input_hash != second.input_hash
    assert first.revision != second.revision
    assert decision["revision"] == first.revision != second.revision
    assert first.evaluations[0].emissions_kgco2e == 120
    assert second.evaluations[0].emissions_kgco2e == 160
    assert len(second.revision) == 64


@pytest.mark.parametrize("missing", ["absent", "incompatible"])
def test_network_missing_compatible_factor_yields_incomplete_not_zero(missing):
    def change(data):
        if missing == "absent":
            data["factors"] = []
        else:
            data["factors"][0]["scope"] = "transport-co2"

    for item in compare(mutate(fixture(), change)).evaluations:
        assert item.feasibility == "conditional"
        assert not item.decision_eligible
        assert item.emissions_kgco2e is None
        assert item.intensity_kgco2e_per_served is None
        assert item.emissions_saving_kgco2e is None
        assert item.known_emissions_kgco2e == 0
        assert item.cost_eur is not None
        assert any(issue.code == "factor_missing" for issue in item.issues)


def test_zero_reference_has_no_percentage_and_no_served_has_no_intensity():
    assert all(
        item.emissions_saving_percent is None and item.emissions_kgco2e == 0
        for item in compare(fixture(Parameters(factor_value=0))).evaluations
    )
    result = compare(fixture(Parameters(capacity_kg=1)))
    assert all(
        item.served_count == 0 and item.intensity_kgco2e_per_served is None
        and not item.decision_eligible for item in result.evaluations
    )


def test_grams_are_explicitly_converted_to_kg_without_load_multiplier():
    kilograms = compare(fixture())
    grams = compare(fixture(Parameters(factor_value=300, factor_unit="gCO2e/vehicle-km")))
    for left, right in zip(kilograms.evaluations, grams.evaluations, strict=True):
        assert left.emissions_kgco2e == right.emissions_kgco2e
        assert all(trip.normalized_factor_kg == Decimal("0.3") for trip in right.trips)


@pytest.mark.parametrize("value", ["-0.1", "NaN", "Infinity"])
def test_negative_or_nonfinite_factors_are_rejected(value):
    with pytest.raises(ValidationError):
        Parameters(factor_value=value)
    with pytest.raises(ValidationError):
        Factor(id="invalid", value=value, unit="kgCO2e/vehicle-km", version="test")


def test_volume_resource_overlap_hours_and_unknown_capacity_are_not_ignored():
    volume = compare(fixture(Parameters(capacity_m3=Decimal(2))))
    assert all(item.feasibility == "infeasible" for item in volume.evaluations)

    def change(data):
        data["scenarios"][0]["trips"][2]["vehicle_id"] = "V1"
        data["nodes"][6]["close_at"] = data["scenarios"][0]["trips"][0]["departure"]

    result = compare(mutate(fixture(), change)).evaluations[0]
    codes = {issue.code for issue in result.issues}
    assert {"vehicle_overlap", "vehicle_continuity", "node_hours"} <= codes
    assert not result.decision_eligible

    unknown = mutate(fixture(), lambda data: data["vehicles"][0].update(capacity_kg=None))
    result = compare(unknown).evaluations[0]
    assert result.feasibility == "conditional" and result.unknown_count == 12
    assert not result.decision_eligible


@pytest.mark.parametrize("capacity, expected", [(None, "conditional"), (0, "infeasible")])
def test_unknown_or_exceeded_node_capacity_affects_service_not_only_the_badge(capacity, expected):
    study = mutate(
        fixture(), lambda data: data["nodes"][0].update(handling_capacity=capacity),
    )
    result = compare(study).evaluations[1]
    assert result.feasibility == expected
    assert not result.decision_eligible
    assert result.on_time_count == 0
    assert (result.unknown_count if capacity is None else result.unserved_count) == 24


def test_eight_hours_wait_misses_original_deadlines_and_cannot_be_retained():
    result = compare(fixture(Parameters(consolidation_delay_hours=8))).evaluations
    assert result[0].on_time_count == result[2].on_time_count == 24
    assert result[1].late_count == result[1].served_count == 24
    assert result[1].on_time_count == 0
    assert result[1].unserved_count == 0
    assert result[1].feasibility == "infeasible" and not result[1].decision_eligible


def test_missing_empty_return_is_detected_and_missing_distance_is_not_zero():
    omitted = mutate(fixture(), lambda data: data["scenarios"][0]["trips"].pop(1))
    result = compare(omitted).evaluations[0]
    assert any(issue.code == "return_missing" for issue in result.issues)
    assert result.feasibility == "infeasible"
    missing = mutate(fixture(), lambda data: data["distances"].pop(0))
    result = compare(missing).evaluations[0]
    assert result.km is None and result.cost_eur is None and result.emissions_kgco2e is None
    assert result.known_emissions_kgco2e == 90
    assert not result.decision_eligible


def test_parcel_teleportation_transfer_time_and_omitted_handling_are_rejected():
    def change(data):
        trip = data["scenarios"][1]["trips"][2]
        trip["departure"] = data["scenarios"][1]["trips"][0]["arrival"]
        data["scenarios"][1]["handling_count"] = 0

    result = compare(mutate(fixture(), change)).evaluations[1]
    assert result.unserved_count == 12
    assert {"handling_omitted", "parcel_path"} <= {item.code for item in result.issues}
    assert not result.decision_eligible


def test_allocation_rounding_reconciles_every_trip_and_keeps_empty_emissions():
    allocated = allocate(Decimal("0.1"), {"C": Decimal(1), "A": Decimal(1), "B": Decimal(1)})
    assert sum(allocated.values()) == Decimal("0.1")
    assert min(allocated.values()) >= 0
    for scenario in compare(fixture()).evaluations:
        for trip in scenario.trips:
            assert (
                sum(trip.allocated_kgco2e.values(), Decimal(0)) + trip.unallocated_kgco2e
                == trip.emissions_kgco2e
            )
    assert allocate(Decimal(3), {}) == {}
    with pytest.raises(ValueError):
        allocate(Decimal(3), {"invalid": Decimal(0)})


def test_empty_demand_has_undefined_intensity_service_and_no_approval():
    def change(data):
        for scenario in data["scenarios"]:
            scenario.update(demand=[], trips=[], handling_count=0)

    for item in compare(mutate(fixture(), change)).evaluations:
        assert item.emissions_kgco2e == item.cost_eur == item.km == 0
        assert item.intensity_kgco2e_per_served is None and item.service_percent is None
        assert not item.decision_eligible


def test_duplicates_unsupported_units_and_naive_dates_are_explicitly_invalid():
    for collection in ("vehicles", "nodes", "factors"):
        with pytest.raises(ValidationError, match="dupliqués"):
            mutate(
                fixture(),
                lambda data, collection=collection: data[collection].append(data[collection][0]),
            )
    with pytest.raises(ValidationError):
        Parameters(factor_unit="kgCO2e/t-km")
    with pytest.raises(ValidationError):
        mutate(fixture(), lambda data: data["scenarios"][0]["trips"][0].update(
            departure="2026-12-16T08:00:00",
        ))
