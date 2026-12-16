import pytest
from fastapi import Depends, FastAPI, HTTPException
from fastapi.testclient import TestClient

from r4t_notify.api import build_router

NOW = "2026-12-21T09:00:00+00:00"
LEA = {"email": "lea@example.invalid"}


@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(build_router())
    with TestClient(app) as test_client:
        yield test_client


def attempt(**overrides):
    body = {
        "parcel_id": "DEMO-001", "event_id": "evt-1", "outcome": "Absent",
        "occurred_at": "2026-12-21T08:30:00+00:00", "warehouse": "Entrepot Lyon",
        "recipient": LEA, "sender": {"email": "jeanne@example.invalid"},
        "candidate_dates": ["2026-12-22", "2026-12-23"], "now": NOW,
    }
    body.update(overrides)
    return body


def test_policy_summary_is_public_and_contact_free(client):
    response = client.get("/notifications/policy")
    assert response.status_code == 200
    body = response.json()
    assert body["policy_version"] == "notifications-2026-12-16.v1"
    assert body["thresholds"]["eta_minutes"] == 15
    assert "relais-" not in response.text and "contact_email" not in response.text


def test_attempt_then_choice_round_trip_without_any_clear_address(client):
    planned = client.post("/notifications/attempts", json=attempt())
    assert planned.status_code == 200, planned.text
    plan = planned.json()
    assert plan["simulated"] is True and len(plan["offer"]["options"]) == 4
    assert [m["kind"] for m in plan["messages"]] == ["attempt_options.recipient"]
    assert plan["messages"][0]["address_masked"] == "l***@example.invalid"
    assert "lea@example.invalid" not in planned.text
    chosen = client.post("/notifications/choices", json={
        "offer": plan["offer"], "option_id": "relay-RP-LYO-01", "recipient": LEA,
        "sender": {"email": "jeanne@example.invalid"}, "now": "2026-12-21T10:00:00+00:00",
    })
    assert chosen.status_code == 200, chosen.text
    result = chosen.json()
    assert result["result"]["accepted"] and result["result"]["code"] == "recorded"
    assert [m["audience"] for m in result["plan"]["messages"]] == [
        "recipient", "sender", "relay_point",
    ]
    assert "jeanne@example.invalid" not in chosen.text and "relais-lyon-1@" not in chosen.text


def test_forecast_and_eta_endpoints_apply_the_rules(client):
    forecast = client.post("/notifications/forecast-changes", json={
        "parcel_id": "DEMO-001", "event_id": "route-approved-p1", "new_date": "2026-12-24",
        "previous_date": "2026-12-23", "occurred_at": NOW, "reason": "meteo",
        "validated_by": "demo-tour", "recipient": LEA,
        "sender": {"email": "expediteur@example.com"}, "now": NOW,
    })
    assert forecast.status_code == 200, forecast.text
    outcomes = [r["outcome"] for r in forecast.json()["records"]]
    assert outcomes == ["not_proposed", "notify", "blocked", "not_notify"]
    assert "expediteur@example.com" not in forecast.text
    eta = {"parcel_id": "DEMO-001", "event_id": "eta-1", "new_eta": "2026-12-23T13:15:00Z",
           "reference_eta": "2026-12-23T13:00:00Z", "occurred_at": NOW, "recipient": LEA,
           "now": NOW}
    assert client.post("/notifications/eta-changes", json=eta).json()["messages"] == []
    eta["new_eta"] = "2026-12-23T13:16:00Z"
    assert len(client.post("/notifications/eta-changes", json=eta).json()["messages"]) == 1


def test_options_endpoint_proposes_without_planning_any_message(client):
    body = {key: value for key, value in attempt().items() if key not in {"recipient", "sender"}}
    proposed = client.post("/notifications/options", json=body)
    assert proposed.status_code == 200, proposed.text
    assert len(proposed.json()["offer"]["options"]) == 4
    assert proposed.json()["record"]["outcome"] == "options_proposed"
    refused = client.post("/notifications/options", json={**body, "outcome": "Refus"}).json()
    assert refused["offer"] is None and refused["handoff"] == "return_process"


def test_invalid_choice_is_refused_with_a_french_message(client):
    plan = client.post("/notifications/attempts", json=attempt()).json()
    refused = client.post("/notifications/choices", json={
        "offer": plan["offer"], "option_id": "date-2026-12-31", "recipient": LEA, "now": NOW,
    }).json()
    assert refused["result"]["accepted"] is False
    assert refused["result"]["message"].startswith("Option inconnue")
    assert refused["plan"]["messages"] == []


@pytest.mark.parametrize("body", [
    attempt(recipient={"email": 123456789}),
    attempt(recipient={"email": "x@example.com", "lea.secret@example.com": "x"}),
    attempt(occurred_at="2026-12-21T08:30:00", sender={"phone": "0612345678"}),
    attempt(candidate_dates=["lea.secret@example.com"]),
])
def test_validation_errors_never_echo_the_submitted_values(client, body):
    response = client.post("/notifications/attempts", json=body)
    assert response.status_code == 422
    for secret in ("123456789", "lea.secret", "0612345678", "x@example.com"):
        assert secret not in response.text
    assert all(item["msg"] == "Valeur refusée." for item in response.json()["detail"])


def test_domain_errors_are_422_without_details(client):
    unknown = client.post("/notifications/attempts", json=attempt(outcome="Il dormait"))
    assert unknown.status_code == 422 and "examen humain" in unknown.json()["detail"]
    bad_id = client.post("/notifications/attempts", json=attempt(parcel_id="DEMO 001 <script>"))
    assert bad_id.status_code == 422 and "<script>" not in bad_id.text


def test_host_dependencies_protect_every_route():
    def deny():
        raise HTTPException(403, "Rôle requis")

    app = FastAPI()
    app.include_router(build_router(dependencies=[Depends(deny)]))
    with TestClient(app) as client:
        assert client.get("/notifications/policy").status_code == 403
        assert client.post("/notifications/attempts", json=attempt()).status_code == 403
