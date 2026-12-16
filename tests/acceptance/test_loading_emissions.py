import json
from decimal import Decimal

import pytest
from app.auth import Auth, Principal
from app.emissions import calculate_emissions, default_energy_profiles
from app.init_store import initialize_store
from app.main import create_app
from app.store import Store, energy_profiles
from fastapi.testclient import TestClient
from sqlalchemy import delete, inspect, select, update


def propose(client, payload, vehicle="van-demo"):
    response = client.post("/api/plans", json={**payload, "vehicle_id": vehicle})
    assert response.status_code == 201
    return response.json()


def test_deployment_initializer_seeds_only_missing_profiles_without_identity_tables(
    tmp_path, monkeypatch,
):
    url = "sqlite:///" + str(tmp_path / "simulation.db")
    monkeypatch.setenv("R4T_SIMULATION_DB_URL", url)
    initialize_store()
    store = Store(url)
    try:
        profile = store.energy_profile("van-demo").model_copy(update={"version": "reviewed-v2"})
        with store.engine.begin() as connection:
            connection.execute(update(energy_profiles).where(
                energy_profiles.c.vehicle_id == "van-demo",
            ).values(payload=profile.model_dump_json()))
        initialize_store()
        assert store.energy_profile("van-demo").version == "reviewed-v2"
        assert store.energy_profile("compact-demo").consumption_l_per_100km == 7
        assert not any(name.startswith("r4t_login_") for name in inspect(store.engine).get_table_names())
    finally:
        store.engine.dispose()


def test_missing_coordinates_are_explicit_then_known_round_trip_is_calculated_and_saved(local, payload):
    client, store = local
    plan = propose(client, payload)
    assert plan["emissions"]["status"] == "missing_distance"
    assert plan["emissions"]["emissions_kgco2e"] is None
    url = f"/api/plans/{plan['id']}"
    saved = client.post(url + "/emissions", json={"version": 0, "total_distance_km": "100"})
    assert saved.status_code == 200
    data = saved.json()
    estimate = data["emissions"]
    assert estimate["status"] == "estimated"
    assert estimate["total_distance_km"] == "100.000"
    assert estimate["fuel_l"] == "10.000"
    assert estimate["emissions_kgco2e"] == "31.000"
    assert estimate["kgco2e_per_selected_parcel"] == "31.000"
    assert estimate["empty_return_km"] is None
    assert estimate["distance_method"] == "operator-round-trip"
    assert data["status"] == "proposed" and not data["loaded"]
    assert data["result"] == plan["result"]
    assert data["request"] == plan["request"]
    assert data["execution"] == plan["execution"]
    assert data["version"] == 1
    assert data["events"][-1]["profile_version"] == estimate["profile"]["version"]
    assert client.get(url).json()["emissions"] == estimate
    restarted_store = Store(str(store.engine.url))
    try:
        with TestClient(create_app(restarted_store)) as restarted:
            assert restarted.get(url).json()["emissions"] == estimate
    finally:
        restarted_store.engine.dispose()


def test_selected_vehicle_uses_its_database_profile_not_a_browser_factor(local, payload):
    client, _ = local
    emissions = []
    for vehicle in ("van-demo", "compact-demo"):
        plan = propose(client, payload, vehicle)
        result = client.post(f"/api/plans/{plan['id']}/emissions", json={
            "version": 0, "total_distance_km": "100",
        })
        assert result.status_code == 200
        estimate = result.json()["emissions"]
        assert estimate["profile"]["vehicle_id"] == vehicle
        emissions.append(estimate["emissions_kgco2e"])
    assert emissions == ["31.000", "21.700"]


def test_program_estimates_only_selected_stops_and_counts_the_empty_return(local, payload):
    client, _ = local
    payload["route_stops"] = [
        {"stop": 0, "name": "Depot fictif", "longitude": 0, "latitude": 0},
        {"stop": 1, "name": "Client retenu", "longitude": 1, "latitude": 0},
        {"stop": 2, "name": "Client non retenu", "longitude": 50, "latitude": 40},
    ]
    excluded = {**payload["parcels"][0], "id": "excluded", "stop": 2, "available": False}
    payload["parcels"].append(excluded)
    estimate = propose(client, payload)["emissions"]
    assert estimate["status"] == "estimated"
    assert estimate["distance_method"] == "geographic-road-uplift"
    assert Decimal(estimate["total_distance_km"]) == pytest.approx(Decimal("277.988"), abs=Decimal(".002"))
    assert [(s["origin_stop"], s["destination_stop"], s["empty"]) for s in estimate["segments"]] == [
        (0, 1, False), (1, 0, True),
    ]
    assert estimate["segments"][-1]["parcel_count"] == 0
    assert estimate["empty_return_km"] == estimate["segments"][-1]["km"]
    assert estimate["selected_count"] == estimate["excluded_count"] == 1
    assert estimate["demand_count"] == 2
    assert "Azure Maps" in estimate["reason"]


def test_missing_profile_never_substitutes_a_generic_factor_or_zero(local, payload):
    client, store = local
    with store.engine.begin() as conn:
        conn.execute(delete(energy_profiles).where(energy_profiles.c.vehicle_id == "van-demo"))
    plan = propose(client, payload)
    assert plan["emissions"]["status"] == "missing_profile"
    assert plan["emissions"]["profile"] is None
    assert plan["emissions"]["emissions_kgco2e"] is None
    result = client.post(f"/api/plans/{plan['id']}/emissions", json={
        "version": 0, "total_distance_km": "100",
    })
    assert result.status_code == 409
    assert client.get(f"/api/plans/{plan['id']}").json()["version"] == 0


def test_profile_seed_is_insert_only_and_existing_plan_keeps_its_snapshot(local, payload):
    client, store = local
    first = propose(client, payload)
    url = f"/api/plans/{first['id']}/emissions"
    initial = client.post(url, json={"version": 0, "total_distance_km": "100"}).json()
    changed = store.energy_profile("van-demo").model_copy(update={
        "consumption_l_per_100km": Decimal(12), "version": "reviewed-v2",
    })
    with store.engine.begin() as conn:
        conn.execute(update(energy_profiles).where(energy_profiles.c.vehicle_id == "van-demo")
                     .values(payload=changed.model_dump_json()))
    store.seed_energy_profiles()
    assert store.energy_profile("van-demo").version == "reviewed-v2"
    restored = client.get(f"/api/plans/{first['id']}").json()
    assert restored["emissions"] == initial["emissions"]
    revised = client.post(url, json={"version": 1, "total_distance_km": "100"}).json()
    assert revised["emissions"]["profile"]["version"] == "reviewed-v2"
    assert revised["emissions"]["emissions_kgco2e"] == "37.200"
    assert revised["events"][-2]["profile_version"] == "diesel-assumptions-2026-12-v1"
    assert revised["events"][-1]["profile_version"] == "reviewed-v2"


@pytest.mark.parametrize("distance", ["0", "-1", "NaN", "Infinity", "10000.001", "0.0001"])
def test_invalid_or_nonfinite_mileage_is_rejected_without_writing(local, payload, distance):
    client, _ = local
    plan = propose(client, payload)
    response = client.post(f"/api/plans/{plan['id']}/emissions", json={
        "version": 0, "total_distance_km": distance,
    })
    assert response.status_code == 422
    assert client.get(f"/api/plans/{plan['id']}").json()["version"] == 0


def test_recalculation_requires_current_plan_version_and_forbids_profile_injection(local, payload):
    client, _ = local
    plan = propose(client, payload)
    url = f"/api/plans/{plan['id']}/emissions"
    assert client.post(url, json={
        "version": 0, "total_distance_km": "100", "consumption_l_per_100km": "0",
    }).status_code == 422
    assert client.post(url, json={"version": 0, "total_distance_km": "100"}).status_code == 200
    assert client.post(url, json={"version": 0, "total_distance_km": "1"}).status_code == 409
    assert client.get(f"/api/plans/{plan['id']}").json()["emissions"]["emissions_kgco2e"] == "31.000"


def test_foreign_plan_is_not_read_and_profile_is_not_looked_up(local, payload, monkeypatch):
    client, store = local
    plan = propose(client, payload)
    monkeypatch.setattr(Auth, "principal", lambda self: Principal("foreign-simulator", True))

    def forbidden(*args):
        raise AssertionError("Profile must not be read before plan ownership")

    monkeypatch.setattr(store, "energy_profile", forbidden)
    with TestClient(create_app(store)) as outsider:
        assert outsider.post(f"/api/plans/{plan['id']}/emissions", json={
            "version": 0, "total_distance_km": "100",
        }).status_code == 404


def test_corrupt_database_profile_is_an_explicit_failure_without_exposing_payload(local, payload):
    client, store = local
    with store.engine.begin() as conn:
        conn.execute(update(energy_profiles).where(energy_profiles.c.vehicle_id == "van-demo")
                     .values(payload=json.dumps({"secret-looking-field": "not-returned"})))
    response = client.post("/api/plans", json=payload)
    assert response.status_code == 503
    assert response.json() == {"detail": "Profil energetique invalide en base ; aucun calcul invente."}


def test_no_loaded_parcel_and_zero_geographic_route_are_not_zero_emissions():
    profile = default_energy_profiles()[0]
    request = {
        "vehicle_id": "van-demo", "parcels": [{"id": "p1"}],
        "route_stops": [
            {"stop": 0, "latitude": 0, "longitude": 0},
            {"stop": 1, "latitude": 0, "longitude": 0},
        ],
    }
    empty = calculate_emissions(request, {"placements": []}, profile)
    assert empty["status"] == "unavailable" and empty["emissions_kgco2e"] is None
    zero = calculate_emissions(request, {"placements": [{"stop": 1}]}, profile)
    assert zero["status"] == "missing_distance" and zero["emissions_kgco2e"] is None


def test_profiles_are_really_persisted_and_survive_local_initialization(local):
    _, store = local
    with store.engine.connect() as conn:
        rows = conn.execute(select(energy_profiles)).all()
    assert len(rows) == 2
    assert {row.vehicle_id for row in rows} == {"van-demo", "compact-demo"}
    reopened = Store(str(store.engine.url), initialize=True)
    try:
        assert reopened.energy_profile("van-demo").consumption_l_per_100km == 10
        assert reopened.energy_profile("compact-demo").consumption_l_per_100km == 7
    finally:
        reopened.engine.dispose()
