import json
import pytest

from sqlalchemy import select, update

from app.store import lots, plans, reservations
from test_automatic_planning import automatic  # noqa: F401


def small_vehicles(store):
    from app.store import planning_catalogs

    with store.engine.begin() as conn:
        catalog = json.loads(conn.execute(select(planning_catalogs.c.payload)).scalar_one())
        for vehicle in catalog["vehicles"]:
            vehicle.update(length_cm=50, width_cm=30, height_cm=20, payload_kg=12,
                           reference_cost_cents=100)
        conn.execute(update(planning_catalogs).values(payload=json.dumps(catalog)))


def fleet_body():
    return {"trucks": [
        {"id": "DECLARED-A", "vehicle_profile_id": "van-demo"},
        {"id": "DECLARED-B", "vehicle_profile_id": "van-demo"},
        {"id": "DECLARED-C", "vehicle_profile_id": "compact-demo"},
    ]}


def test_identified_fleet_has_disjoint_trips_persistence_and_atomic_reservations(automatic):  # noqa: F811
    client, store, _, calls = automatic
    small_vehicles(store)
    response = client.post("/api/plans/automatic", json=fleet_body())
    assert response.status_code == 201, response.text
    saved = response.json()
    fleet = saved["result"]["fleet"]
    assert len(fleet["routes"]) == 3
    assert {t["truck_id"] for t in fleet["routes"]} == {"DECLARED-A", "DECLARED-B", "DECLARED-C"}
    ids = [p for t in fleet["routes"] for p in t["selected_ids"]]
    assert len(ids) == len(set(ids)) == 3
    assert saved["result"]["metrics"]["cost_cents"] == 300
    assert saved["result"]["metrics"]["margin_cents"] == 29_700
    assert saved["result"]["sla"]["at_risk"] == 0
    assert saved["result"]["blockers"] == []
    assert len(calls) == 1
    assert saved["result"]["automatic"]["solver"]["evaluated_candidates"] == sum(
        s["evaluated_candidates"] for s in fleet["searches"])
    assert {s["truck_id"] for s in saved["result"]["automatic"]["route"]["segments"]} == {
        "DECLARED-A", "DECLARED-B", "DECLARED-C"}
    assert saved["result"]["optimizer"]["scope"] == "retained-trips-only"
    assert client.get(f"/api/plans/{saved['id']}").json()["result"] == saved["result"]
    decisions = saved["result"]["decisions"]
    assert all(d["selected"] and d["truck_id"] for d in decisions)
    assert all(any(f["value"] is None for f in d["facts"]) for d in decisions)
    approved = client.post(f"/api/plans/{saved['id']}/approve", json={"version": 0})
    assert approved.status_code == 200, approved.text
    with store.engine.connect() as conn:
        assert len(conn.execute(select(reservations)).all()) == 3
        assert len(conn.execute(select(plans)).all()) == 1
    duplicate = client.post("/api/plans/automatic", json=fleet_body()).json()
    assert client.post(f"/api/plans/{duplicate['id']}/approve",
                       json={"version": 0}).status_code == 409
    assert client.post(f"/api/plans/{saved['id']}/cancel",
                       json={"version": 1}).status_code == 200
    with store.engine.connect() as conn:
        assert not conn.execute(select(reservations)).all()


def test_fleet_validation_and_per_truck_road_manifest(automatic, monkeypatch):  # noqa: F811
    client, store, _, calls = automatic
    for body in ({"trucks": []}, {"trucks": fleet_body()["trucks"] * 2},
                 {"trucks": [{"id": "A", "vehicle_profile_id": "unknown"}]}):
        assert client.post("/api/plans/automatic", json=body).status_code == 422
    assert not calls
    small_vehicles(store)
    saved = client.post("/api/plans/automatic", json=fleet_body()).json()
    visits = []

    def provider(settings, points):
        visits.append(points)
        return points, 1, "explicit-route-test"

    monkeypatch.setattr("mobility.maps.route", provider)
    trip = saved["result"]["fleet"]["routes"][0]
    route = client.post(f"/api/plans/{saved['id']}/route?truck_id={trip['truck_id']}")
    assert route.status_code == 200, route.text
    assert len(route.json()["stops"]) == 3
    assert len(visits[0]) == 3
    assert client.post(f"/api/plans/{saved['id']}/route").status_code == 422
    assert client.post(f"/api/plans/{saved['id']}/route?truck_id=NOT-MINE").status_code == 422
    assert client.post(f"/api/plans/{saved['id']}/emissions",
                       json={"version": 0, "total_distance_km": 10}).status_code == 409


def test_business_priorities_beat_recipe_and_ineligible_parcels_stay_visible(automatic):  # noqa: F811
    client, store, _, _ = automatic
    small_vehicles(store)
    with store.engine.begin() as conn:
        source = json.loads(conn.execute(select(lots.c.payload)).scalar_one())
        source["parcels"][0].update(due="2026-12-24", revenue_cents=1)
        source["parcels"][1].update(due="2026-12-30", revenue_cents=100_000)
        source["parcels"][2].update(available=False)
        conn.execute(update(lots).values(payload=json.dumps(source)))
    saved = client.post("/api/plans/automatic", json={
        "mode": "normal", "trucks": fleet_body()["trucks"][:1]}).json()
    assert saved["result"]["placements"][0]["id"] == "TEST-1"
    decisions = {d["id"]: d for d in saved["result"]["decisions"]}
    assert decisions["TEST-1"]["priority"] == 1
    assert decisions["TEST-2"]["priority"] == 4
    assert not decisions["TEST-3"]["selected"]
    assert "disponible" in decisions["TEST-3"]["reason"]
    assert len(saved["request"]["parcels"]) == 3


def test_twenty_two_declared_trucks_can_each_receive_a_distinct_trip(automatic):  # noqa: F811
    client, store, _, calls = automatic
    small_vehicles(store)
    with store.engine.begin() as conn:
        source = json.loads(conn.execute(select(lots.c.payload)).scalar_one())
        template = source["parcels"][0]
        source["parcels"] = [
            {**template, "id": f"EXPLICIT-{i}", "stop": 1 + i % 3} for i in range(22)]
        conn.execute(update(lots).values(payload=json.dumps(source)))
    response = client.post("/api/plans/automatic", json={"trucks": [
        {"id": f"DECLARED-{i}", "vehicle_profile_id": "van-demo"} for i in range(22)]})
    assert response.status_code == 201, response.text
    saved = response.json()
    assert len(saved["result"]["fleet"]["routes"]) == 22
    assert len({p["id"] for p in saved["result"]["placements"]}) == 22
    assert len(calls) == 1


@pytest.mark.parametrize("mode", ["normal", "sensitive"])
def test_sourced_demo_client_value_guides_tied_loads_without_overriding_promises(automatic, mode):  # noqa: F811
    client, store, _, _ = automatic
    small_vehicles(store)
    with store.engine.begin() as conn:
        source = json.loads(conn.execute(select(lots.c.payload)).scalar_one())
        for parcel in source["parcels"]:
            parcel.update(due="2026-12-30", sla_refund_percent=25)
        source["parcels"][0]["revenue_cents"] = 500_000
        source["demo_clients"] = {
            "version": "demo-customers-v1", "simulation": True,
            "source": "explicit-user-authorized-demo-fixture",
            "clients": [
                {"id": "DEMO-A", "name": "Explicit individual fixture", "kind": "individual",
                 "annual_revenue_cents": 0, "at_risk": False},
                {"id": "DEMO-B", "name": "Explicit business fixture", "kind": "business",
                 "annual_revenue_cents": 10_000_000, "at_risk": True},
            ],
            "parcel_clients": {"TEST-1": "DEMO-A", "TEST-2": "DEMO-B", "TEST-3": "DEMO-A"},
        }
        conn.execute(update(lots).values(payload=json.dumps(source)))
    response = client.post("/api/plans/automatic", json={"mode": mode, **{
        "trucks": fleet_body()["trucks"][:1]}})
    assert response.status_code == 201, response.text
    saved = response.json()
    assert [p["id"] for p in saved["result"]["placements"]] == ["TEST-2"]
    scores = saved["result"]["customer_scores"]
    assert scores["clients"][1]["score_cents"] == 1_007_500
    assert sum(scores["values_cents"].values()) == sum(c["score_cents"] for c in scores["clients"])
    assert "not-churn" in scores["score_kind"]
    with store.engine.begin() as conn:
        source["parcels"][0]["due"] = "2026-12-24"
        conn.execute(update(lots).values(payload=json.dumps(source)))
    protected = client.post("/api/plans/automatic", json={"mode": mode, **{
        "trucks": fleet_body()["trucks"][:1]}}).json()
    assert [p["id"] for p in protected["result"]["placements"]] == ["TEST-1"]
    assert client.get(f"/api/plans/{saved['id']}").json()["result"]["customer_scores"] == scores


def test_explicit_value_policy_rejects_unqualified_clients_before_maps(automatic):  # noqa: F811
    client, _, _, calls = automatic
    response = client.post("/api/plans/automatic", json={"objective_policy": "value-first-v1"})
    assert response.status_code == 422
    assert not calls
