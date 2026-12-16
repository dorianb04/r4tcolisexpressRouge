from concurrent.futures import ThreadPoolExecutor
from datetime import date
import json
from uuid import uuid4

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import insert, update
from sqlalchemy.exc import OperationalError

from app.auth import Auth
from app.main import create_app
from app.fixtures import simulation_lot
from app.store import Conflict, Store, lots, plans


def test_fabric_lot_is_replayed_without_modifying_the_source(local, monkeypatch):
    _, store = local
    lot = simulation_lot(date(2026, 12, 24))
    with store.engine.begin() as conn:
        conn.execute(insert(lots).values(id="fixture", payload=json.dumps(lot)))
    monkeypatch.setenv("R4T_SIMULATION_ORDERS_SOURCE", "fabric")
    monkeypatch.setenv("R4T_SIMULATION_LOT_ID", "fixture")
    with TestClient(create_app(store)) as client:
        imported = client.get("/api/orders/demo").json()
        distinct = client.get("/api/orders/demo?distinct=true").json()
        assert imported["data_source"] == "fabric-simulation"
        assert imported["parcels"] == lot["parcels"]
        assert imported["route_stops"] == lot["route_stops"]
        assert imported["service_date"] == "2026-12-24"
        assert {p["id"] for p in distinct["parcels"]}.isdisjoint(
            p["id"] for p in imported["parcels"])
        assert distinct["route_stops"] == imported["route_stops"]
        assert store.read_lot("fixture") == lot
    monkeypatch.setenv("R4T_SIMULATION_LOT_ID", "missing")
    with pytest.raises(RuntimeError, match="Lot de simulation Fabric requis"):
        with TestClient(create_app(store)):
            pass


def test_route_uses_only_selected_stops_and_never_approves_loading(local, payload, monkeypatch):
    client, _ = local
    payload["route_stops"] = [
        {"stop": i, "name": f"Fictif {i}", "longitude": 2.35 + i / 100, "latitude": 48.85}
        for i in range(3)
    ]
    calls = []

    def fake_route(settings, waypoints):
        assert settings.maps_mode == "azure"
        calls.append(waypoints)
        return [list(p) for p in waypoints], 600, "Azure Maps"

    monkeypatch.setattr("mobility.maps.route", fake_route)
    plan = client.post("/api/plans", json=payload).json()
    url = f"/api/plans/{plan['id']}"
    result = client.post(url + "/route", json={})
    assert result.status_code == 200
    data = result.json()
    assert [s["stop"] for s in data["stops"]] == [0, 1, 0]
    assert len(calls) == 1
    assert data["order_optimized"] is False
    restored = client.get(url).json()
    assert restored["status"] == "proposed" and restored["loaded"] == []
    assert restored["version"] == plan["version"]
    payload.pop("route_stops")
    archived = client.post("/api/plans", json=payload).json()
    assert client.post(f"/api/plans/{archived['id']}/route", json={}).status_code == 409
    assert len(calls) == 1


def test_fabric_source_rejects_corrupted_lot_without_generated_fallback(local, monkeypatch):
    _, store = local
    lot = simulation_lot(date(2026, 12, 24))
    with store.engine.begin() as conn:
        conn.execute(insert(lots).values(id="fixture", payload=json.dumps(lot)))
    monkeypatch.setenv("R4T_SIMULATION_ORDERS_SOURCE", "fabric")
    monkeypatch.setenv("R4T_SIMULATION_LOT_ID", "fixture")
    with TestClient(create_app(store)) as client:
        for invalid in ([], {**lot, "simulation": False}, {**lot, "route_stops": []}):
            with store.engine.begin() as conn:
                conn.execute(update(lots).where(lots.c.id == "fixture")
                             .values(payload=json.dumps(invalid)))
            response = client.get("/api/orders/demo")
            assert response.status_code == 503
            assert "parcels" not in response.json()
            assert client.get("/readyz").status_code == 503


def test_route_provider_failure_is_not_replaced_by_a_synthetic_route(local, payload, monkeypatch):
    from fastapi import HTTPException

    client, _ = local
    payload["route_stops"] = [
        {"stop": i, "name": f"Fictif {i}", "longitude": 2.35 + i / 100, "latitude": 48.85}
        for i in range(2)
    ]

    def unavailable(*args):
        raise HTTPException(502, "Calcul Azure Maps indisponible")

    monkeypatch.setattr("mobility.maps.route", unavailable)
    plan = client.post("/api/plans", json=payload).json()
    response = client.post(f"/api/plans/{plan['id']}/route", json={})
    assert response.status_code == 502
    assert "geometry" not in response.json()


def test_persistent_end_to_end_and_stale_action_rejected(local, payload):
    client, store = local
    response = client.post("/api/plans", json=payload)
    assert response.status_code == 201
    data = response.json()
    url = f"/api/plans/{data['id']}"
    assert client.post(url + "/load", json={"version": 0, "parcel_id": "p1"}).status_code == 409
    approved = client.post(url + "/approve", json={"version": 0})
    assert approved.status_code == 200
    assert client.post(url + "/approve", json={"version": 0}).status_code == 409
    assert client.post(url + "/load", json={"version": 1, "parcel_id": "other"}).status_code == 409
    loaded = client.post(url + "/load", json={"version": 1, "parcel_id": "p1"})
    assert loaded.json()["status"] == "complete"
    assert client.post(url + "/load", json={"version": 1, "parcel_id": "p1"}).status_code == 409
    assert loaded.headers["Cache-Control"] == "no-store"
    second_store = Store(str(store.engine.url))
    with TestClient(create_app(second_store)) as restarted:
        restored = restarted.get(url).json()
        assert restored["loaded"] == ["p1"]
        assert [e["action"] for e in restored["events"]] == ["proposed", "approve", "load"]
        assert restored["request"]["parcels"][0]["due"] == "2026-12-24"
    second_store.engine.dispose()


def test_blockers_prevent_approval(local, payload):
    client, _ = local
    payload["additional_cost_cents"] = 9000
    data = client.post("/api/plans", json=payload).json()
    assert client.post(f"/api/plans/{data['id']}/approve", json={"version": 0}).status_code == 409


def test_request_validation_and_catalog(local, payload):
    client, _ = local
    payload["robot_id"] = "forged-super-robot"
    assert client.post("/api/plans", json=payload).status_code == 422
    assert client.post("/api/plans", content=b"a" * 131_073).status_code == 413
    assert client.get("/api/catalog").json()["robots"]
    assert len(client.get("/api/orders/demo").json()["parcels"]) == 56
    assert client.get("/readyz").status_code == 200
    assert client.get("/api/plans/not-a-uuid").status_code == 422
    assert client.get(f"/api/plans/{uuid4()}").status_code == 404


def test_ownership_filter_and_concurrent_approval(local, payload):
    client, store = local
    data = client.post("/api/plans", json=payload).json()
    assert store.get(data["id"], "someone-else") is None
    assert store.mutate(data["id"], "someone-else", 0, "approve") is None

    def approve():
        try:
            store.mutate(data["id"], "local-simulator", 0, "approve")
            return True
        except Conflict:
            return False

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(lambda _: approve(), range(2))) == [False, True]


@pytest.mark.parametrize("environment", ["dev", "pro", "stg", ""])
def test_local_auth_forbidden_outside_local(monkeypatch, environment):
    monkeypatch.setenv("R4T_AUTH_MODE", "local")
    monkeypatch.setenv("R4T_ENVIRONMENT", environment)
    with pytest.raises(RuntimeError):
        Auth()


def test_local_auth_forbidden_in_container_apps(monkeypatch):
    monkeypatch.setenv("R4T_AUTH_MODE", "local")
    monkeypatch.setenv("R4T_ENVIRONMENT", "local")
    monkeypatch.setenv("CONTAINER_APP_NAME", "ca-api")
    with pytest.raises(RuntimeError):
        Auth()


def test_authentication_default_is_fail_closed(monkeypatch):
    monkeypatch.delenv("R4T_AUTH_MODE", raising=False)
    monkeypatch.delenv("R4T_TENANT_ID", raising=False)
    with pytest.raises(ValueError):
        Auth()


def test_azure_does_not_fall_back_to_sqlite(monkeypatch):
    monkeypatch.setenv("R4T_AUTH_MODE", "entra")
    monkeypatch.setenv("R4T_TENANT_ID", str(uuid4()))
    monkeypatch.setenv("R4T_SPA_CLIENT_ID", str(uuid4()))
    monkeypatch.setenv("R4T_API_AUDIENCE", str(uuid4()))
    monkeypatch.setenv("R4T_API_SCOPE", "api://test/Simulation.Access")
    monkeypatch.setenv("R4T_SIMULATION_DB_URL", "sqlite:///:memory:")
    with pytest.raises(RuntimeError, match="SQL persistant"):
        create_app()


def test_entra_signature_scopes_role_and_ownership(monkeypatch, local, payload):
    from cryptography.hazmat.primitives.asymmetric import rsa
    from datetime import datetime, timedelta, timezone
    from types import SimpleNamespace

    _, store = local
    tenant, client_id, oid = str(uuid4()), str(uuid4()), str(uuid4())
    monkeypatch.setenv("R4T_AUTH_MODE", "entra")
    monkeypatch.setenv("R4T_TENANT_ID", tenant)
    monkeypatch.setenv("R4T_SPA_CLIENT_ID", client_id)
    monkeypatch.setenv("R4T_API_AUDIENCE", client_id)
    monkeypatch.setenv("R4T_API_SCOPE", f"api://{client_id}/Simulation.Access")
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    monkeypatch.setattr(jwt.PyJWKClient, "get_signing_key_from_jwt",
                        lambda self, token: SimpleNamespace(key=key.public_key()))
    now = datetime.now(timezone.utc)
    claims = {"iss": f"https://login.microsoftonline.com/{tenant}/v2.0",
              "aud": client_id, "oid": oid, "sub": oid, "tid": tenant,
              "exp": now + timedelta(minutes=5), "nbf": now - timedelta(seconds=5),
              "iat": now, "scp": "Simulation.Access", "azp": client_id}

    def headers(**overrides):
        return {"Authorization": f"Bearer {jwt.encode({**claims, **overrides}, key, algorithm='RS256')}"}

    with TestClient(create_app(store)) as api:
        assert api.get("/api/catalog").status_code == 401
        assert api.get("/api/maps-token").status_code == 401
        assert api.post(f"/api/plans/{uuid4()}/route").status_code == 401
        assert api.get("/api/catalog", headers={"Authorization": "Bearer forged"}).status_code == 401
        assert api.get("/api/catalog", headers=headers(aud="wrong")).status_code == 401
        assert api.get("/api/catalog", headers=headers(scp="Other.Scope")).status_code == 403
        assert api.get("/api/catalog", headers=headers(tid=str(uuid4()))).status_code == 403
        assert api.get("/api/catalog", headers=headers(azp=str(uuid4()))).status_code == 403
        assert api.get("/api/catalog", headers=headers(exp=now - timedelta(minutes=1))).status_code == 401
        data = api.post("/api/plans", json=payload, headers=headers()).json()
        url = f"/api/plans/{data['id']}"
        assert api.get(url, headers=headers(oid=str(uuid4()))).status_code == 404
        assert api.post(url + "/route", headers=headers(oid=str(uuid4()))).status_code == 404
        assert api.post(url + "/approve", json={"version": 0}, headers=headers()).status_code == 403
        assert api.post(url + "/approve", json={"version": 0},
                        headers=headers(roles=["Simulation.Supervisor"])).status_code == 200


def test_storage_failure_is_not_success_or_sensitive_error(local, monkeypatch):
    client, store = local

    def unavailable():
        raise OperationalError("private connection", {}, Exception("secret"))

    monkeypatch.setattr(store, "check", unavailable)
    response = client.get("/readyz")
    assert response.status_code == 503
    assert "private" not in response.text and "secret" not in response.text


@pytest.mark.parametrize("approved", [False, True])
def test_legacy_2d_plan_readable_but_all_mutations_refused(local, payload, approved):
    client, store = local
    data = client.post("/api/plans", json=payload).json()
    url = f"/api/plans/{data['id']}"
    if approved:
        data = client.post(url + "/approve", json={"version": 0}).json()
    del data["result"]["packing_version"]
    with store.engine.begin() as conn:
        conn.execute(update(plans).where(plans.c.id == data["id"]).values(payload=json.dumps(data)))
    assert client.get(url).status_code == 200
    for action, body in (("approve", {"version": data["version"]}),
                         ("load", {"version": data["version"], "parcel_id": "p1"})):
        response = client.post(url + "/" + action, json=body)
        assert response.status_code == 409
        assert "2D" in response.text
    assert client.get(url).json() == data


def test_dense_demo_has_persistent_volumetric_loading(local, payload):
    client, store = local
    demo = client.get("/api/orders/demo").json()
    payload.update(parcels=demo["parcels"], service_date=demo["service_date"],
                   next_presentation_date=demo["next_presentation_date"])
    data = client.post("/api/plans", json=payload).json()
    result = data["result"]
    assert result["packing_version"] == "3d-v1"
    by_id = {p["id"]: p for p in result["placements"]}
    stops = [by_id[identifier]["stop"] for identifier in result["unload_order"]]
    assert len(stops) == result["metrics"]["selected"]
    assert stops == sorted(stops)
    assert result["metrics"]["stacked"] > 0
    assert result["metrics"]["selected"] > result["metrics"]["floor_only_selected"]
    assert result["metrics"]["loaded_volume_m3"] > 0
    assert not result["blockers"]
    url = f"/api/plans/{data['id']}"
    data = client.post(url + "/approve", json={"version": 0}).json()
    upper = next(p for p in result["placements"] if p["z"] > 0)
    assert client.post(url + "/load", json={
        "version": data["version"], "parcel_id": upper["id"],
    }).status_code == 409
    for identifier in result["load_order"]:
        response = client.post(url + "/load", json={
            "version": data["version"], "parcel_id": identifier,
        })
        assert response.status_code == 200
        data = response.json()
    reopened = Store(str(store.engine.url))
    assert reopened.get(data["id"], "local-simulator") == data
    assert data["status"] == "complete"
    assert data["result"] == result
    reopened.engine.dispose()


@pytest.mark.parametrize("vehicle", ["van-demo", "compact-demo"])
def test_same_lot_comparison_is_persistent_safe_and_honest(local, payload, vehicle):
    client, _ = local
    demo = client.get("/api/orders/demo").json()
    payload.update(parcels=demo["parcels"], service_date=demo["service_date"], vehicle_id=vehicle,
                   next_presentation_date=demo["next_presentation_date"])
    saved = {}
    for mode in ("sensitive", "normal"):
        payload["mode"] = mode
        response = client.post("/api/plans", json=payload)
        assert response.status_code == 201
        data = response.json()
        saved[mode] = data
        result = data["result"]
        chosen = {p["id"] for p in result["placements"]}
        assert {f"COLIS-{i:03}" for i in range(1, 7)} <= chosen
        assert not {"COLIS-055", "COLIS-056"} & chosen
        assert not result["blockers"]
        boxes = result["placements"]
        dimensions = result["vehicle"]
        sequence = {identifier: index for index, identifier in enumerate(result["load_order"])}
        assert len(sequence) == len(boxes)
        assert sum(box["weight_kg"] for box in boxes) <= dimensions["payload_kg"]
        for box in boxes:
            for axis, side in (("x", "length"), ("y", "width"), ("z", "height")):
                assert 0 <= box[axis] < box[axis] + box[side] <= dimensions[side + "_cm"]
            assert box["supported_load_kg"] <= box["max_supported_load_kg"]
            assert not box["fragile"] or box["supported_load_kg"] == 0
            assert all(sequence[support] < sequence[box["id"]] for support in box["supports"])
        for index, box in enumerate(boxes):
            for other in boxes[index + 1:]:
                assert any(
                    box[axis] + box[side] <= other[axis]
                    or other[axis] + other[side] <= box[axis]
                    for axis, side in (("x", "length"), ("y", "width"), ("z", "height")))
        assert result["comparison"][mode]["metrics"] == result["metrics"]
        assert result["sla"]["potential_loss_cents"] is None
        assert result["sla"]["deferred_loss_cents"] is None
        assert result["sla"]["unknown_delivery"] == 2
        assert result["sla"]["scenario_ceiling_cents"] == 1500
        assert result["sla"]["selected_ceiling_cents"] == 500
        assert result["sla"]["deferred_ceiling_cents"] == 1000
        url = f"/api/plans/{data['id']}"
        assert client.get(url).json() == data
        assert client.post(url + "/approve", json={"version": 0}).status_code == (
            200 if mode == "sensitive" else 409)
    sensitive, normal = [saved[mode]["result"] for mode in ("sensitive", "normal")]
    assert sensitive["comparison"] == normal["comparison"]
    comparison = sensitive["comparison"]
    for mode, other in (("normal", "sensitive"), ("sensitive", "normal")):
        ids = {p["id"] for p in saved[mode]["result"]["placements"]}
        others = {p["id"] for p in saved[other]["result"]["placements"]}
        assert comparison[mode]["exclusive_ids"] == sorted(ids - others)
    if vehicle == "van-demo":
        assert not comparison["same_selection"]
        assert sensitive["metrics"]["selected"] > normal["metrics"]["selected"]
        assert normal["metrics"]["margin_cents"] > sensitive["metrics"]["margin_cents"]


def test_global_assignment_prevents_double_execution_and_rolls_back_budget(local, payload):
    client, store = local
    payload["additional_cost_cents"] = 1000
    first = client.post("/api/plans", json=payload).json()
    second = store.create("another-owner", first["request"], first["result"])
    approved = client.post(f"/api/plans/{first['id']}/approve", json={"version": 0}).json()
    assert approved["execution"]["reserved"]
    with pytest.raises(Conflict, match="affectes"):
        store.mutate(second["id"], "another-owner", 0, "approve")
    assert store.daily_budget("DEPOT-SIM", date.fromisoformat(payload["service_date"]))[
        "committed_cents"] == 1000
    other = store.get(second["id"], "another-owner")
    assert other["version"] == 0 and other["status"] == "proposed"
    assert other["execution"]["conflicting_ids"] == ["p1"]
    assert client.post(f"/api/plans/{first['id']}/load", json={
        "version": 1, "parcel_id": "p1",
    }).json()["status"] == "complete"
    with pytest.raises(Conflict):
        store.mutate(second["id"], "another-owner", 0, "approve")


def test_shared_daily_cap_survives_replanning_cancellation_and_restart(local, payload):
    client, store = local
    payload["additional_cost_cents"] = 4000
    first = client.post("/api/plans", json=payload).json()
    payload["parcels"][0]["id"] = "p2"
    second = client.post("/api/plans", json=payload).json()
    first_url = f"/api/plans/{first['id']}"
    second_url = f"/api/plans/{second['id']}"
    assert client.post(first_url + "/approve", json={"version": 0}).status_code == 200
    assert client.post(second_url + "/approve", json={"version": 0}).status_code == 409
    day_url = "/api/budgets/DEPOT-SIM/2026-12-24"
    budget = client.get(day_url).json()["budget"]
    assert budget["committed_cents"] == 4000 and budget["remaining_cents"] == 1000
    assert client.post("/api/budgets", json={
        "depot_id": "DEPOT-SIM", "service_date": "2026-12-24", "mode": "sensitive",
        "reference_cents": 100_000, "cap_cents": 50_000,
    }).status_code == 409
    cancelled = client.post(first_url + "/cancel", json={"version": 1}).json()
    assert cancelled["status"] == "cancelled" and not cancelled["execution"]["reserved"]
    assert cancelled["execution"]["projected_cents"] == 0
    assert cancelled["events"][-1]["action"] == "cancel"
    second = client.post(second_url + "/approve", json={"version": 0}).json()
    assert second["status"] == "approved"
    loaded = client.post(second_url + "/load", json={"version": 1, "parcel_id": "p2"}).json()
    assert client.post(second_url + "/cancel", json={"version": loaded["version"]}).status_code == 409
    restarted = Store(str(store.engine.url))
    try:
        assert restarted.daily_budget("DEPOT-SIM", date(2026, 12, 24))["committed_cents"] == 4000
        assert restarted.get(second["id"], "local-simulator")["execution"]["reserved"]
    finally:
        restarted.engine.dispose()


@pytest.mark.parametrize("same_parcel", [False, True])
def test_concurrent_distinct_plan_approvals_do_not_overbook(local, payload, same_parcel):
    client, store = local
    payload["additional_cost_cents"] = 4000 if not same_parcel else 1000
    first = client.post("/api/plans", json=payload).json()
    if not same_parcel:
        payload["parcels"][0]["id"] = "p2"
    second = client.post("/api/plans", json=payload).json()

    def approve(identifier):
        try:
            store.mutate(identifier, "local-simulator", 0, "approve")
            return True
        except Conflict:
            return False

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(approve, [first["id"], second["id"]])) == [False, True]
    budget = store.daily_budget("DEPOT-SIM", date(2026, 12, 24))
    assert budget["committed_cents"] == payload["additional_cost_cents"]
    assert sorted(store.get(p["id"], "local-simulator")["status"]
                  for p in (first, second)) == ["approved", "proposed"]


def test_old_policy_cannot_be_executed_even_when_budget_is_optional(local, payload):
    client, store = local
    payload["depot_id"] = "NEW-DEPOT"
    proposed = client.post("/api/plans", json=payload).json()
    url = f"/api/plans/{proposed['id']}"
    assert proposed["execution"]["budget"] is None
    budget = {"depot_id": "NEW-DEPOT", "service_date": "2026-12-24",
              "mode": "sensitive", "reference_cents": 20_000, "cap_cents": 5000}
    assert client.post("/api/budgets", json=budget).status_code == 201
    assert client.post("/api/budgets", json=budget).status_code == 201
    assert client.get(url).json()["result"] == proposed["result"]
    proposed.pop("execution")
    proposed["result"]["policy_version"] = "seasonal-draft-0.1"
    with store.engine.begin() as conn:
        conn.execute(update(plans).where(plans.c.id == proposed["id"]).values(
            payload=json.dumps(proposed)))
    assert "Anciennes regles" in client.post(url + "/approve", json={"version": 0}).text


@pytest.mark.parametrize("extra", [0, 2000])
def test_approval_without_envelope_reserves_parcels_without_creating_financial_authorization(
        local, payload, extra):
    client, store = local
    payload.update(depot_id="OPTIONAL-BUDGET", additional_cost_cents=extra)
    proposed = client.post("/api/plans", json=payload).json()
    url = f"/api/plans/{proposed['id']}"
    assert proposed["execution"]["budget"] is None
    assert all(rule["status"] == "passed" for rule in proposed["execution"]["rule_checks"])
    response = client.post(url + "/approve", json={"version": proposed["version"]})
    assert response.status_code == 200, response.text
    approved = response.json()
    assert approved["execution"]["reserved"]
    assert approved["budget_charge_cents"] == 0
    assert store.daily_budget("OPTIONAL-BUDGET", date(2026, 12, 24)) is None
    assert "sans autorisation financiere reelle" in approved["execution"]["rule_checks"][-1]["detail"]
    other = client.post("/api/plans", json=payload).json()
    assert client.post(f"/api/plans/{other['id']}/approve",
                       json={"version": other["version"]}).status_code == 409
    assert client.post("/api/budgets", json={
        "depot_id": "OPTIONAL-BUDGET", "service_date": "2026-12-24",
        "mode": "sensitive", "reference_cents": 20_000, "cap_cents": 5000,
    }).status_code == 201
    cancelled = client.post(url + "/cancel", json={"version": approved["version"]})
    assert cancelled.status_code == 200, cancelled.text
    assert not cancelled.json()["execution"]["reserved"]
    assert store.daily_budget("OPTIONAL-BUDGET", date(2026, 12, 24))["committed_cents"] == 0


def test_distinct_fictitious_receipts_do_not_reuse_parcel_identifiers(local):
    client, _ = local
    reference = client.get("/api/orders/demo").json()
    first = client.get("/api/orders/demo?distinct=true").json()
    second = client.get("/api/orders/demo?distinct=true").json()
    batches = [{p["id"] for p in lot["parcels"]} for lot in (reference, first, second)]
    assert not batches[0] & batches[1] and not batches[1] & batches[2]
    assert [{**p, "id": "ignored"} for p in reference["parcels"]] == [
        {**p, "id": "ignored"} for p in first["parcels"]]


@pytest.mark.parametrize("extra,mode,cap,expected", [
    (2000, "normal", 10_000, 200), (2001, "normal", 10_000, 409),
    (5000, "sensitive", 10_000, 200), (5001, "sensitive", 10_000, 409),
    (8001, "sensitive", 10_000, 409), (101, "sensitive", 100, 409),
])
def test_one_authoritative_daily_envelope(local, payload, extra, mode, cap, expected):
    client, _ = local
    payload.update(depot_id="BOUNDARY", mode=mode, additional_cost_cents=extra)
    assert client.post("/api/budgets", json={
        "depot_id": "BOUNDARY", "service_date": payload["service_date"], "mode": mode,
        "reference_cents": 20_000, "cap_cents": cap,
    }).status_code == 201
    proposed = client.post("/api/plans", json=payload).json()
    assert not proposed["result"]["blockers"]
    assert client.post(f"/api/plans/{proposed['id']}/approve",
                       json={"version": 0}).status_code == expected


def test_shared_reference_not_replaced_by_individual_vehicle_cost(local, payload):
    client, _ = local
    payload.update(vehicle_id="compact-demo", additional_cost_cents=4000)
    proposed = client.post("/api/plans", json=payload).json()
    assert proposed["execution"]["budget"]["limit_cents"] == 5000
    assert client.post(f"/api/plans/{proposed['id']}/approve",
                       json={"version": 0}).status_code == 200


def test_policy_upgrade_still_allows_safe_release_of_old_reservations(local, payload):
    client, store = local
    payload["additional_cost_cents"] = 1000
    proposed = client.post("/api/plans", json=payload).json()
    url = f"/api/plans/{proposed['id']}"
    approved = client.post(url + "/approve", json={"version": 0}).json()
    approved.pop("execution")
    approved["result"]["policy_version"] = "seasonal-draft-0.2"
    approved["request"].update(deferral_days=2, extra_budget_cents=5000)
    with store.engine.begin() as conn:
        conn.execute(update(plans).where(plans.c.id == proposed["id"]).values(
            payload=json.dumps(approved)))
    assert client.post(url + "/load", json={"version": 1, "parcel_id": "p1"}).status_code == 409
    cancelled = client.post(url + "/cancel", json={"version": 1}).json()
    assert cancelled["status"] == "cancelled"
    assert not cancelled["execution"]["reserved"]
    assert cancelled["execution"]["budget"]["committed_cents"] == 0


@pytest.mark.parametrize("service,next_date", [
    ("2026-12-15", "2026-12-16"), ("2026-12-18", "2026-12-21"),
    ("2026-12-23", "2026-12-28"), ("2026-12-31", "2027-01-04"),
])
def test_explicit_fictitious_timetable_not_constant_deferral(service, next_date):
    from app.main import demo_next_presentation

    assert str(demo_next_presentation(date.fromisoformat(service))) == next_date
