import json
from datetime import date

import httpx
import pytest
from app.automatic_planner import solve_order
from app.main import create_app
from app.models import DailyBudgetRequest
from app.store import Store, lots, planning_catalogs, return_declarations
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import insert, select, update

from mobility.maps import RoadMatrix, parse_matrix


@pytest.fixture
def automatic(monkeypatch, tmp_path):
    monkeypatch.setenv("R4T_ENVIRONMENT", "local")
    monkeypatch.setenv("R4T_AUTH_MODE", "local")
    monkeypatch.setenv("R4T_SIMULATION_ORDERS_SOURCE", "fabric")
    monkeypatch.setenv("R4T_SIMULATION_LOT_ID", "AUTO-TEST")
    monkeypatch.setenv("R4T_SIMULATION_GENERATIVE_EXPLANATION_ENABLED", "1")
    monkeypatch.delenv("CONTAINER_APP_NAME", raising=False)
    source = {
        "simulation": True, "service_date": "2026-12-24",
        "next_presentation_date": "2026-12-26", "planning_source": "provided",
        "parcels": [
            {"id": f"TEST-{index}", "stop": index, "length_cm": 50,
             "width_cm": 30, "height_cm": 20, "weight_kg": 12,
             "revenue_cents": 10_000, "due": "2026-12-24", "fragile": index == 3}
            for index in range(1, 4)
        ],
        "route_stops": [
            {"stop": index, "name": f"Explicit test stop {index}",
             "longitude": 2.3 + index / 100, "latitude": 48.8 + index / 100}
            for index in range(4)
        ],
    }
    durations = ((0, 9, 1, 9), (9, 0, 9, 1), (9, 1, 0, 9), (1, 9, 9, 0))
    matrix = RoadMatrix(
        (0, 1, 2, 3), tuple(tuple(cell * 100 for cell in row) for row in durations),
        durations, "2026-12-16T12:00:00+00:00",
    )
    calls = []

    def provider(client_id, stops):
        calls.append(stops)
        return matrix

    monkeypatch.setattr("mobility.maps.matrix", provider)
    store = Store(f"sqlite:///{tmp_path / 'automatic.db'}", initialize=True)
    with store.engine.begin() as conn:
        conn.execute(insert(lots).values(id="AUTO-TEST", payload=json.dumps(source)))
    store.open_budget("local-simulator", DailyBudgetRequest(
        depot_id="DEPOT-SIM", service_date=date(2026, 12, 24), mode="sensitive",
        reference_cents=20_000, cap_cents=5_000))
    with TestClient(create_app(store)) as client:
        yield client, store, matrix, calls
    store.engine.dispose()


def declaration(**changes):
    return {
        "lot_id": "AUTO-TEST", "reference": "EXPLICIT-RETURN-1", "stop": 1,
        "length_cm": 30, "width_cm": 20, "height_cm": 20, "weight_kg": 2,
        "ready_date": "2026-12-24", "latest_date": "2026-12-24",
        "fragile": False, "transport_authorized": True, **changes,
    }


def test_automatic_selects_sourced_resources_and_preserves_road_loading_consistency(automatic):
    client, store, matrix, calls = automatic
    assert solve_order(matrix, [1, 2, 3]) == [2, 1, 3]
    response = client.post("/api/plans/automatic", json={})
    assert response.status_code == 201, response.text
    saved = response.json()
    result = saved["result"]
    assert saved["request"]["robot_id"] == "atlas"
    assert saved["request"]["vehicle_id"] == "compact-demo"
    assert result["metrics"]["selected"] == 3
    auto = result["automatic"]
    assert auto["source_stop_ids"] == {"1": 2, "2": 1, "3": 3}
    placements = {p["id"]: p for p in result["placements"]}
    assert [placements[item]["stop"] for item in result["unload_order"]] == [1, 2, 3]
    assert auto["route"]["distance_m"] == 400
    assert auto["route"]["duration_seconds"] == 4
    assert saved["emissions"]["distance_method"] == "azure-maps-matrix"
    assert saved["emissions"]["total_distance_km"] == "0.400"
    assert saved["emissions"]["emissions_kgco2e"] == "0.087"
    assert auto["returns"] == [] and auto["return_bay"] is None
    assert auto["solver"]["evaluated_resource_pairs"] == 4
    assert auto["data_readiness"]["customer_churn"] == "not-trained"
    assert len(calls) == 1
    assert client.get(f"/api/plans/{saved['id']}").json()["result"] == result
    assert store.get(saved["id"], "another-owner") is None
    for fields in ({"robot_id": "swift"}, {"parcels": []}, {"churn": 0.9}):
        assert client.post("/api/plans/automatic", json=fields).status_code == 422
    assert len(calls) == 1


def test_generative_explanation_is_audited_but_cannot_change_the_decision(automatic, monkeypatch):
    client, _, _, _ = automatic
    calls = []

    class Transport:
        def request(self, method, url, **kwargs):
            calls.append(kwargs["json"])
            return {"id": "explicit-response-fixture", "status": "completed", "output": [
                {"type": "message", "content": [{"type": "output_text", "text": json.dumps({
                    "summary": "Le robot et le véhicule sont comparés pour protéger les engagements. "
                               "Il s'agit d'une proposition de simulation, sans départ physique.",
                    "fact_ids": ["resources", "service", "limits"],
                })}]}]}

    monkeypatch.setattr("app.planning_explanation.AzureTransport", lambda **kwargs: Transport())
    plan = client.post("/api/plans/automatic", json={}).json()
    result = client.post(f"/api/plans/{plan['id']}/explanation", json={"version": 0})
    assert result.status_code == 200, result.text
    saved = result.json()
    assert saved["result"] == plan["result"]
    assert saved["emissions"] == plan["emissions"]
    assert saved["version"] == 1 and saved["explanation"]["advisory_only"] is True
    assert saved["events"][-1]["action"] == "planning-explained"
    assert saved["explanation"]["source_plan_version"] == 0
    assert "Explicit test stop" not in json.dumps(calls)
    assert "TEST-1" not in json.dumps(calls)
    assert calls[0]["store"] is False
    assert client.post(f"/api/plans/{plan['id']}/explanation",
                       json={"version": 0}).status_code == 409
    assert len(calls) == 1


def test_generation_disabled_cannot_invoke_the_provider_or_change_a_plan(automatic, monkeypatch):
    client, store, _, _ = automatic
    plan = client.post("/api/plans/automatic", json={}).json()
    monkeypatch.setenv("R4T_SIMULATION_GENERATIVE_EXPLANATION_ENABLED", "0")
    monkeypatch.setattr("app.planning_explanation.explain_plan",
                        lambda *_: pytest.fail("A disabled feature must not invoke Foundry."))
    with TestClient(create_app(store)) as disabled:
        assert disabled.get("/api/config").json()["generative_explanation_enabled"] is False
        assert disabled.post(f"/api/plans/{plan['id']}/explanation",
                             json={"version": 0}).status_code == 503
        assert disabled.get(f"/api/plans/{plan['id']}").json() == plan


@pytest.mark.parametrize("generated", [
    {"summary": "Cette application promet un gain de 95 pour cent.", "fact_ids": ["service"]},
    {"summary": "Explication utilisant une source absente du dossier.", "fact_ids": ["fake-churn"]},
    {"summary": "Une explication qui cherche a remplacer les choix.", "fact_ids": ["service"],
     "robot_id": "untrusted"},
])
def test_invalid_generation_leaves_the_plan_unchanged(automatic, monkeypatch, generated):
    client, _, _, _ = automatic

    class Transport:
        def request(self, *args, **kwargs):
            return {"id": "invalid-generation-fixture", "status": "completed", "output": [
                {"type": "message", "content": [{"type": "output_text",
                                                "text": json.dumps(generated)}]}]}

    monkeypatch.setattr("app.planning_explanation.AzureTransport", lambda **kwargs: Transport())
    plan = client.post("/api/plans/automatic", json={}).json()
    assert client.post(f"/api/plans/{plan['id']}/explanation",
                       json={"version": 0}).status_code == 502
    saved = client.get(f"/api/plans/{plan['id']}").json()
    assert saved == plan and "explanation" not in saved


def test_declared_return_is_separate_and_atomically_reserved_then_released(automatic):
    client, store, _, _ = automatic
    declared = client.post("/api/returns", json=declaration())
    assert declared.status_code == 201, declared.text
    identifier = declared.json()["id"]
    assert store.declared_returns("another-owner", "AUTO-TEST") == []
    assert client.post("/api/returns", json=declaration()).status_code == 409
    first = client.post("/api/plans/automatic", json={}).json()
    auto = first["result"]["automatic"]
    assert [item["id"] for item in auto["returns"]] == [identifier]
    assert auto["returns"][0]["appointment_confirmed"] is False
    bay = auto["return_bay"]
    assert all(p["y"] + p["width"] <= bay["y"] for p in first["result"]["placements"])
    assert all(p["y"] >= bay["y"] for p in auto["return_placements"])
    assert first["result"]["metrics"]["weight_kg"] + bay["reserved_weight_kg"] <= 400
    assert first["emissions"]["empty_return_km"] == "0.000"
    assert first["emissions"]["segments"][-1]["return_count"] == 1
    second = client.post("/api/plans/automatic", json={}).json()
    assert client.post(f"/api/plans/{first['id']}/approve", json={"version": 0}).status_code == 200
    context = client.get(f"/api/plans/{second['id']}").json()["execution"]
    assert context["conflicting_return_ids"] == [identifier]
    assert client.post(f"/api/plans/{second['id']}/approve", json={"version": 0}).status_code == 409
    assert client.post(f"/api/plans/{first['id']}/cancel", json={"version": 1}).status_code == 200
    assert client.post(f"/api/plans/{second['id']}/approve", json={"version": 0}).status_code == 200


def test_missing_source_coordinates_prevent_planning_and_return_declaration(automatic):
    client, store, _, calls = automatic
    source = store.read_lot("AUTO-TEST")
    source["route_stops"] = None
    with store.engine.begin() as conn:
        conn.execute(update(lots).where(lots.c.id == "AUTO-TEST").values(
            payload=json.dumps(source)))
    assert client.post("/api/plans/automatic", json={}).status_code == 422
    assert client.post("/api/returns", json=declaration()).status_code == 422
    assert client.get("/api/returns").status_code == 422
    assert calls == []
    assert store.declared_returns("local-simulator", "AUTO-TEST") == []


@pytest.mark.parametrize("changes", [
    {"lot_id": "OTHER"}, {"stop": 99}, {"transport_authorized": False},
    {"ready_date": "2026-12-25", "latest_date": "2026-12-24"}, {"weight_kg": -1},
])
def test_invalid_return_is_not_written(automatic, changes):
    client, store, _, _ = automatic
    assert client.post("/api/returns", json=declaration(**changes)).status_code == 422
    with store.engine.connect() as conn:
        assert conn.execute(select(return_declarations.c.id)).first() is None


def test_expired_or_oversized_returns_are_explicitly_excluded(automatic):
    client, _, _, _ = automatic
    assert client.post("/api/returns", json=declaration(
        ready_date="2026-12-20", latest_date="2026-12-23")).status_code == 201
    assert client.post("/api/returns", json=declaration(
        reference="TOO-HEAVY", weight_kg=30)).status_code == 201
    result = client.post("/api/plans/automatic", json={}).json()["result"]["automatic"]
    assert result["returns"] == []
    assert {item["reference"] for item in result["excluded_returns"]} == {
        "EXPLICIT-RETURN-1", "TOO-HEAVY"}


def test_catalog_is_authoritative_insert_only_and_new_vehicle_types_are_not_assets(automatic):
    client, store, _, _ = automatic
    catalog = client.get("/api/planning/catalog").json()
    assert {"electric-van", "cargo-bike"} <= {item["id"] for item in catalog["vehicle_types"]}
    assert {item["id"] for item in catalog["vehicles"]} == {"van-demo", "compact-demo"}
    assert all(model["status"] != "trained" for model in catalog["predictive_models"])
    stored = store.planning_catalog().model_dump(mode="json")
    stored["vehicles"][1]["reference_cost_cents"] = 5_000
    with store.engine.begin() as conn:
        conn.execute(update(planning_catalogs).values(payload=json.dumps(stored)))
    store.seed_planning_catalog()
    saved = client.post("/api/plans/automatic", json={}).json()
    assert saved["result"]["metrics"]["cost_cents"] == 5_000


def test_automatic_margin_is_not_discarded_by_the_manual_volume_objective(automatic):
    client, store, _, _ = automatic
    catalog = store.planning_catalog().model_dump(mode="json")
    catalog["robots"] = catalog["robots"][:1]
    catalog["vehicles"] = [{**catalog["vehicles"][1], "length_cm": 10, "width_cm": 10,
                            "height_cm": 10, "payload_kg": 10, "reference_cost_cents": 100}]
    source = store.read_lot("AUTO-TEST")
    source["parcels"] = [
        {"id": identifier, "stop": 1, "length_cm": 10, "width_cm": 10,
         "height_cm": height, "weight_kg": 1, "revenue_cents": revenue,
         "due": "2026-12-24", "can_rotate": False, "stackable": False}
        for identifier, height, revenue in [("BIG", 10, 0), ("SMALL", 5, 10_000)]
    ]
    with store.engine.begin() as conn:
        conn.execute(update(planning_catalogs).values(payload=json.dumps(catalog)))
        conn.execute(update(lots).where(lots.c.id == "AUTO-TEST").values(
            payload=json.dumps(source)))
    response = client.post("/api/plans/automatic", json={"mode": "sensitive"})
    assert response.status_code == 201, response.text
    saved = response.json()
    assert [parcel["id"] for parcel in saved["result"]["placements"]] == ["SMALL"]
    assert saved["result"]["metrics"]["margin_cents"] == 9_900
    assert saved["result"]["automatic"]["solver"]["search_truncated"] is False
    decisions = {item["id"]: item for item in saved["result"]["decisions"]}
    assert "effectivement calcules" in decisions["BIG"]["comparison"]
    assert "Recette de transport" in decisions["BIG"]["comparison"]
    assert "10000" in decisions["BIG"]["comparison"]
    manual = client.post("/api/plans", json=saved["request"])
    assert manual.status_code == 201, manual.text
    assert [parcel["id"] for parcel in manual.json()["result"]["placements"]] == ["BIG"]


def test_incomplete_road_provider_never_creates_a_plan(automatic, monkeypatch):
    client, _, _, _ = automatic

    def failed(*args):
        raise HTTPException(502, "Provider failed: explicit test fixture")

    monkeypatch.setattr("mobility.maps.matrix", failed)
    response = client.post("/api/plans/automatic", json={})
    assert response.status_code == 502


def test_matrix_contract_and_rejection_of_partial_or_ambiguous_provider_cells(monkeypatch):
    from mobility.maps import matrix

    cells = [
        {"originIndex": i, "destinationIndex": j, "statusCode": 200,
         "distanceInMeters": 0 if i == j else 150,
         "durationInSeconds": 0 if i == j else 30}
        for i in range(2) for j in range(2)
    ]
    body = {"properties": {"matrix": cells}}
    requests = []

    def handler(request):
        requests.append(request)
        return httpx.Response(200, json=body)

    real_client = httpx.Client
    monkeypatch.setattr("mobility.maps.azure_headers", lambda _: {"Authorization": "test-only"})
    monkeypatch.setattr("mobility.maps.httpx.Client",
                        lambda **kwargs: real_client(transport=httpx.MockTransport(handler), **kwargs))
    result = matrix("explicit-test", [
        {"stop": 0, "longitude": 2.3, "latitude": 48.8},
        {"stop": 8, "longitude": 2.4, "latitude": 48.9},
    ])
    assert result.tour([8])["distance_m"] == 300
    request = requests[0]
    payload = json.loads(request.content)
    assert request.url.params["api-version"] == "2025-01-01"
    assert payload["travelMode"] == "truck" and payload["traffic"] == "historical"
    assert [f["properties"]["pointType"] for f in payload["features"]] == [
        "origins", "destinations"]
    for invalid in (cells[:-1], [*cells, cells[0]],
                    [{**cell, "statusCode": 400} for cell in cells],
                    [{**cell, "distanceInMeters": -1} for cell in cells]):
        with pytest.raises(ValueError):
            parse_matrix({"properties": {"matrix": invalid}}, (0, 8))


def test_matrix_accepts_provider_decimals_and_rounds_up_for_integer_routing():
    cells = [
        {"originIndex": i, "destinationIndex": j, "statusCode": 200,
         "distanceInMeters": 0.0 if i == j else 150.25,
         "durationInSeconds": 0.0 if i == j else 30.75}
        for i in range(2) for j in range(2)
    ]
    result = parse_matrix({"properties": {"matrix": cells}}, (0, 8))
    assert result.distance_m == ((0, 151), (151, 0))
    assert result.duration_s == ((0, 31), (31, 0))
    assert result.tour([8])["duration_seconds"] == 62


@pytest.mark.parametrize("field", ["distanceInMeters", "durationInSeconds"])
@pytest.mark.parametrize("value", [True, "150", float("nan"), float("inf"), -0.1])
def test_matrix_decimal_support_still_rejects_invalid_costs(field, value):
    cells = [
        {"originIndex": i, "destinationIndex": j, "statusCode": 200,
         "distanceInMeters": 0.0 if i == j else 150.25,
         "durationInSeconds": 0.0 if i == j else 30.75}
        for i in range(2) for j in range(2)
    ]
    cells[1][field] = value
    with pytest.raises(ValueError):
        parse_matrix({"properties": {"matrix": cells}}, (0, 8))
