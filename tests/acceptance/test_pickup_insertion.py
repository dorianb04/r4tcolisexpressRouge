import json

import pytest
from sqlalchemy import func, select, update

from app.store import lots, plans, planning_catalogs
from mobility.maps import RoadMatrix
from test_automatic_planning import automatic, declaration  # noqa: F401
from test_fleet_loading import fleet_body, small_vehicles


def use_measured_matrix(monkeypatch):
    def provider(client_id, stops):
        ids = tuple(point["stop"] for point in stops)
        positions = {0: 0, 1: 1000, 2: 2000, 3: 3000, 4: 4000}
        distances = tuple(tuple(abs(positions[a] - positions[b]) for b in ids) for a in ids)
        durations = tuple(tuple(value // 10 for value in row) for row in distances)
        return RoadMatrix(ids, distances, durations, "2026-12-16T12:00:00+00:00")
    monkeypatch.setattr("mobility.maps.matrix", provider)


def home_return(client, **changes):
    response = client.post("/api/returns", json=declaration(
        stop=4, latest_date="2026-12-30",
        pickup_point={"stop": 4, "name": "Explicit home pickup", "longitude": 2.34, "latitude": 48.84},
        **changes))
    assert response.status_code == 201, response.text
    return response.json()


@pytest.mark.parametrize("threshold,accepted", [(2000, True), (1999, False)])
def test_actual_home_detour_respects_requested_threshold_and_preserves_original_plan(
        automatic, monkeypatch, threshold, accepted):  # noqa: F811
    client, store, _, _ = automatic
    use_measured_matrix(monkeypatch)
    original = client.post("/api/plans/automatic", json={}).json()
    pickup = home_return(client)
    response = client.post(f"/api/plans/{original['id']}/pickup-proposal", json={
        "version": original["version"], "return_id": pickup["id"], "max_detour_m": threshold})
    assert response.status_code == 200, response.text
    result = response.json()
    assert client.get(f"/api/plans/{original['id']}").json() == original
    if not accepted:
        assert result["status"] == "alternative-date-to-confirm"
        assert result["alternative"]["date"] == "2026-12-26"
        assert result["alternative"]["availability_confirmation_required"]
        assert "2000 m" in " ".join(result["reasons"])
        with store.engine.connect() as conn:
            assert conn.execute(select(func.count()).select_from(plans)).scalar_one() == 1
        return
    proposal = result["plan"]
    assert proposal["id"] != original["id"] and proposal["status"] == "proposed"
    insertion = proposal["result"]["pickup_insertion"]
    assert insertion["detour_m"] == 2000
    assert insertion["baseline_distance_m"] == 6000 and insertion["distance_m"] == 8000
    assert insertion["live_availability_confirmed"] is False
    assert not insertion["same_delivery_stop"]
    assert {p["id"] for p in proposal["result"]["placements"]} == {
        p["id"] for p in original["result"]["placements"]}
    assert any(step["source_stop"] == 4 and step["collection_ids"] == [pickup["id"]]
               for step in insertion["operations"])
    assert all(0 <= step["load_after_kg"] <= proposal["result"]["vehicle"]["payload_kg"]
               for step in insertion["operations"])
    assert proposal["result"]["automatic"]["return_bay"]["reserved_weight_kg"] == 2
    visits = []

    def route(settings, points):
        visits.extend(points)
        return [list(p) for p in points], 800, "Explicit test provider"
    monkeypatch.setattr("mobility.maps.route", route)
    traced = client.post(f"/api/plans/{proposal['id']}/route")
    assert traced.status_code == 200, traced.text
    assert (2.34, 48.84) in visits
    assert len(visits) == 6
    approved = client.post(f"/api/plans/{proposal['id']}/approve", json={"version": 0})
    assert approved.status_code == 200, approved.text
    assert approved.json()["execution"]["reserved"]


def test_same_delivery_stop_has_zero_detour_and_explicit_collection_operation(automatic, monkeypatch):  # noqa: F811
    client, _, _, _ = automatic
    use_measured_matrix(monkeypatch)
    original = client.post("/api/plans/automatic", json={}).json()
    pickup = client.post("/api/returns", json=declaration()).json()
    result = client.post(f"/api/plans/{original['id']}/pickup-proposal", json={
        "version": original["version"], "return_id": pickup["id"], "max_detour_m": 0})
    assert result.status_code == 200, result.text
    insertion = result.json()["plan"]["result"]["pickup_insertion"]
    assert insertion["same_delivery_stop"] and insertion["detour_m"] == 0
    operation = next(step for step in insertion["operations"] if step["source_stop"] == 1)
    assert operation["delivery_ids"] == ["TEST-1"]
    assert operation["collection_ids"] == [pickup["id"]]


def test_no_missing_home_coordinate_or_infeasible_robot_is_treated_as_compatible(automatic, monkeypatch):  # noqa: F811
    client, _, _, _ = automatic
    use_measured_matrix(monkeypatch)
    original = client.post("/api/plans/automatic", json={}).json()
    assert client.post("/api/returns", json=declaration(stop=4)).status_code == 422
    pickup = home_return(client, weight_kg=500)
    result = client.post(f"/api/plans/{original['id']}/pickup-proposal", json={
        "version": original["version"], "return_id": pickup["id"], "max_detour_m": 100_000})
    assert result.status_code == 200, result.text
    assert result.json()["status"] == "alternative-date-to-confirm"
    assert "chargeable" in " ".join(result.json()["reasons"])


def test_matching_chooses_a_fleet_trip_that_preserves_its_deliveries_and_capacity(automatic, monkeypatch):  # noqa: F811
    client, store, _, _ = automatic
    use_measured_matrix(monkeypatch)
    small_vehicles(store)
    with store.engine.begin() as conn:
        catalog = json.loads(conn.execute(select(planning_catalogs.c.payload)).scalar_one())
        for vehicle in catalog["vehicles"]:
            vehicle.update(width_cm=60, payload_kg=24)
        conn.execute(update(planning_catalogs).values(payload=json.dumps(catalog)))
    response = client.post("/api/plans/automatic", json={"trucks": fleet_body()["trucks"][:2]})
    assert response.status_code == 201, response.text
    original = response.json()
    assert len(original["result"]["fleet"]["routes"]) == 2
    pickup = home_return(client)
    matched = client.post(f"/api/plans/{original['id']}/pickup-proposal", json={
        "version": original["version"], "return_id": pickup["id"], "max_detour_m": 100_000})
    assert matched.status_code == 200, matched.text
    result = matched.json()
    assert result["status"] == "proposed", result
    proposal = result["plan"]
    truck = proposal["result"]["pickup_insertion"]["truck_id"]
    source_trip = next(trip for trip in original["result"]["fleet"]["routes"] if trip["truck_id"] == truck)
    assert len(source_trip["selected_ids"]) == 1
    assert {p["id"] for p in proposal["result"]["placements"]} == set(source_trip["selected_ids"])
    assert client.get(f"/api/plans/{original['id']}").json() == original


def test_no_alternative_date_is_invented_when_calendar_is_unknown(automatic, monkeypatch):  # noqa: F811
    client, store, _, _ = automatic
    use_measured_matrix(monkeypatch)
    with store.engine.begin() as conn:
        source = json.loads(conn.execute(select(lots.c.payload)).scalar_one())
        source["next_presentation_date"] = None
        conn.execute(update(lots).values(payload=json.dumps(source)))
    original = client.post("/api/plans/automatic", json={}).json()
    pickup = home_return(client)
    result = client.post(f"/api/plans/{original['id']}/pickup-proposal", json={
        "version": original["version"], "return_id": pickup["id"], "max_detour_m": 0})
    assert result.status_code == 200, result.text
    assert result.json()["status"] == "unavailable"
    assert result.json()["alternative"] is None
