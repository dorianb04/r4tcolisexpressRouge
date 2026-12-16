import pytest
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.testclient import TestClient

from r4t_rules.api import build_router

DEADLINE = {
    "parcel_id": "COLIS-1", "pickup_at": "2026-12-14T10:00:00+01:00",
    "measured": {"length_cm": 30, "width_cm": 20, "height_cm": 10}, "distance_km": 150,
    "pickup_country": "FR", "delivery_country": "FR",
}


@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(build_router(prefix="/rules"))
    with TestClient(app) as test_client:
        yield test_client


def test_policy_and_deadline_are_exposed_as_journal_records(client):
    policy = client.get("/rules/policy").json()
    assert policy["policy_version"] == "contract-rules-2026-12-15.v1"
    assert policy["covered_years"] == [2026, 2027, 2028]
    assert policy["document"]["tariff_grid"]["status"] == "configured"
    record = client.post("/rules/deadline", json=DEADLINE).json()
    assert (record["decision_id"], record["outcome"]["deadline"]) == ("DEC-001", "2026-12-16")
    assert record["explanation"].startswith("Petit colis")


def test_indemnity_recomputes_the_deadline_from_parcel_facts(client):
    response = client.post("/rules/indemnity", json={
        "parcel": {**DEADLINE, "distance_km": 450}, "first_presented_at": "2026-12-18T11:00:00",
        "first_attempt_result": "Livré", "claim_received_at": "2026-12-21",
        "sender_kind": "individual", "recipient_kind": "individual",
        "client_parcels_last_12_months": 2, "payer": "sender",
    })
    body = response.json()
    assert body["deadline"]["outcome"]["deadline"] == "2026-12-17"
    outcome = body["indemnity"]["outcome"]
    assert (outcome["status"], outcome["amount_cents"]) == ("due", 300)
    assert body["indemnity"]["inputs"]["parcel_id"] == "COLIS-1"


def test_risk_unpicked_and_compliance_endpoints(client):
    risk = client.post("/rules/risk", json={"parcels": [
        {"parcel_id": "A", "deadline": "2027-01-06", "forecast": "2027-01-05"},
        {"parcel_id": "B", "deadline": "2027-01-06", "forecast": "2027-01-08"},
    ]}).json()["results"]
    assert [item["inputs"]["parcel_id"] for item in risk] == ["B", "A"]
    assert risk[0]["outcome"]["gap_working_days"] == 2
    unpicked = client.post("/rules/unpicked", json={
        "as_of": "2026-12-14T10:00:00+01:00",
        "parcels": [{"parcel_id": "A", "registered_at": "2026-12-13T08:59:59+01:00"}],
    }).json()
    assert unpicked["outcome"]["count"] == 1
    compliance = client.post("/rules/compliance", json={
        "month": "2026-12", "as_of": "2026-12-31",
        "parcels": [{"category": "small", "pickup_date": "2026-12-01", "deadline": "2026-12-03",
                     "first_presented_at": "2026-12-04"}],
        "indemnities": [{"status": "due", "amount_cents": 300}],
    }).json()
    assert compliance["outcome"]["categories"][0]["meets_target"] is False
    assert compliance["outcome"]["indemnities"]["due"]["amount_cents"] == 300


@pytest.mark.parametrize("path, body", [
    ("/rules/deadline", {**DEADLINE, "pickup_at": "2026-12-14"}),
    ("/rules/deadline", {**DEADLINE, "colour": "red"}),
    ("/rules/deadline", {**DEADLINE, "distance_km": True}),
    ("/rules/deadline", {**DEADLINE, "pickup_country": "F1"}),
    ("/rules/indemnity", {"parcel": DEADLINE, "deadline": "2026-12-16"}),
    ("/rules/indemnity", {"deadline": "2026-12-16T10:00:00"}),
    ("/rules/indemnity", {"first_attempt_result": "Perdu"}),
    ("/rules/compliance", {"month": "2026-13", "as_of": "2026-12-31", "parcels": []}),
])
def test_ambiguous_or_invalid_input_is_rejected(client, path, body):
    response = client.post(path, json=body)
    assert response.status_code == 422


def test_router_applies_the_caller_dependencies():
    def require_token(authorization: str | None = Header(default=None)):
        if authorization != "Bearer test":
            raise HTTPException(401, "Authentification requise.")

    app = FastAPI()
    app.include_router(build_router([Depends(require_token)]))
    with TestClient(app) as test_client:
        assert test_client.get("/policy").status_code == 401
        authorized = test_client.get("/policy", headers={"Authorization": "Bearer test"})
        assert authorized.status_code == 200
