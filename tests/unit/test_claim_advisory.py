"""Synthetic P16 advisories; no historical mail, finance identity or cloud dependency."""

import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier

import pytest
import test_claim_cases as claim_fixtures
from sqlalchemy import event, func, select
from sqlalchemy.exc import OperationalError
from test_claim_cases import CASE, PATH, command, confirm_delivery

from parcel_core.database import (
    Access,
    ClaimAdvisory,
    ClaimCommand,
    ClaimInstruction,
    Constraint,
    ExceptionCase,
    Outbox,
    Parcel,
    ParcelEvent,
    Proof,
    sessions_for,
)
from r4t_rules.policy import default_policy, parse_policy

ADVISORIES = PATH + "/advisories"
claims = claim_fixtures.claims
SIMULATION = {
    "transport_price_cents": 803, "sender_kind": "business", "recipient_kind": "individual",
    "key_account": False, "client_parcels_last_12_months": 0, "payer": "sender", "exclusions": [],
}


def late_delivery(claims):
    with sessions_for(claims.engine)() as session:
        session.get(Parcel, "SYNTH-001").contract_due -= timedelta(days=2)
        session.commit()
    confirm_delivery(claims)


def advisory_body(claims, simulation=None):
    context = claims.get(ADVISORIES).json()
    return {
        "event_id": str(uuid.uuid4()), "expected_version": context["snapshot"]["claim_version"],
        "expected_snapshot": context["snapshot"]["fingerprint"],
        "simulated": True, "simulation": SIMULATION if simulation is None else simulation,
    }


@pytest.mark.parametrize("price,sender,key_account,volume,amount,profile", [
    (803, "business", False, 0, 402, "business"),
    (802, "individual", False, 0, 201, "individual"),
    (803, "business", True, 1001, 803, "high_volume"),
    (8000, "business", False, 0, 4000, "business"),
])
def test_complete_simulations_reuse_engine_rounding_never_mutate_p15_or_pay(
    claims, price, sender, key_account, volume, amount, profile,
):
    late_delivery(claims)
    before = claims.get().json()
    body = advisory_body(claims, {
        **SIMULATION, "transport_price_cents": price, "sender_kind": sender,
        "key_account": key_account, "client_parcels_last_12_months": volume,
    })
    response = claims.post(ADVISORIES, body)
    assert response.status_code == 200, response.text
    result = response.json()
    assert response.headers["cache-control"] == "no-store"
    assert result["status"] == "calculated"
    assert result["advisory_only"] is result["simulated"] is True
    assert result["financial_decision"] == "Décision requise"
    assert result["financial_evidence_status"] == "incomplete"
    assert "transport_price_cents" in result["authoritative_missing"]
    assert result["indemnity"]["outcome"]["amount_cents"] == amount
    assert result["indemnity"]["outcome"]["profile"] == profile
    assert result["indemnity"]["outcome"]["price_source"] == "explicit"
    assert result["indemnity"]["policy_version"] == result["policy"]["version"]
    assert result["indemnity"]["contract_refs"]
    assert result["provenance"]["transport_price_cents"]["kind"] == "simulation"
    assert result["provenance"]["delivered_at"]["kind"] == "server_observation"
    assert result["snapshot"]["dates"]["initial_accepted_commitment"] is None
    assert claims.get().json() == before
    tracking = claims.get("/tracking/parcels/SYNTH-001", "client").json()
    assert "advisory" not in str(tracking).lower()
    assert tracking["delay_claim"]["request"]["financial_status"] == "À instruire"
    with sessions_for(claims.engine)() as session:
        assert session.get(ClaimInstruction, CASE) is None
        assert session.scalar(select(func.count()).select_from(ClaimCommand)) == 0
        assert session.scalar(select(func.count()).select_from(Outbox).where(
            Outbox.kind != "delay.claim.requested",
        )) == 0
        assert session.get(ExceptionCase, CASE).status == "À instruire"
        assert session.scalar(select(func.count()).select_from(ClaimAdvisory)) == 1


def test_missing_values_never_default_to_zero_profile_exclusion_or_fictitious_invoice(claims):
    confirm_delivery(claims)
    body = advisory_body(claims, {})
    response = claims.post(ADVISORIES, body)
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["status"] == "incomplete"
    assert set(result["missing"]) == set(SIMULATION)
    assert result["indemnity"] is None
    assert "transport_price_cents" not in result["inputs"]
    assert "key_account" not in result["inputs"]
    assert "exclusions" not in result["inputs"]
    assert result["financial_decision"] == "À instruire"
    body = advisory_body(claims, {k: v for k, v in SIMULATION.items()
                                  if k != "transport_price_cents"})
    assert claims.post(ADVISORIES, body).json()["missing"] == ["transport_price_cents"]


@pytest.mark.parametrize("overrides", [
    {"simulated": False}, {"simulated": 1}, {"expected_version": True},
    {"expected_snapshot": "injected evidence"}, {"paid": True},
])
def test_command_shape_requires_explicit_simulation_and_server_snapshot(claims, overrides):
    assert claims.post(ADVISORIES, {**advisory_body(claims), **overrides}).status_code == 422
    assert claims.get(ADVISORIES).json()["history"] == []


def test_known_ontime_delivery_and_uncovered_flow_remain_technical_not_financial(claims):
    confirm_delivery(claims)
    result = claims.post(ADVISORIES, advisory_body(claims)).json()
    assert result["indemnity"]["outcome"]["status"] == "not_due"
    assert result["indemnity"]["outcome"]["amount_cents"] == 0
    assert result["financial_decision"] == "Décision requise"
    with sessions_for(claims.engine)() as session:
        session.get(Parcel, "SYNTH-001").contract_due -= timedelta(days=2)
        session.commit()
    body = advisory_body(claims, {**SIMULATION, "sender_kind": "individual",
                                  "recipient_kind": "business"})
    result = claims.post(ADVISORIES, body).json()
    assert result["indemnity"]["outcome"]["status"] == "to_review"
    assert result["indemnity"]["outcome"]["amount_cents"] is None
    assert "flow_not_covered" in result["indemnity"]["outcome"]["reasons"]
    assert claims.get().json()["financial_status"] == "À instruire"


def test_missing_delivery_and_presentation_remain_incomplete_despite_delivered_stage(claims):
    confirm_delivery(claims, valid_proof=False)
    result = claims.post(ADVISORIES, advisory_body(claims)).json()
    assert set(result["missing"]) == {"first_presented_at", "first_attempt_result", "delivered_at"}
    assert result["indemnity"] is None


def test_later_verified_delivery_does_not_replace_an_earlier_unproven_attempt(claims):
    late_delivery(claims)
    with sessions_for(claims.engine)() as session:
        delivery = session.get(ParcelEvent, "synthetic-delivery")
        session.add(ParcelEvent(
            id="unproven-first-attempt", parcel_id="SYNTH-001", action="fail",
            actor="synthetic-driver", occurred_at=delivery.occurred_at - timedelta(days=3),
            data={"note": "Absent", "proof_id": str(uuid.uuid4())},
        ))
        session.commit()
    result = claims.post(ADVISORIES, advisory_body(claims)).json()
    assert set(result["missing"]) == {"first_presented_at", "first_attempt_result"}
    assert "delivered_at" in result["snapshot"]["values"]
    assert "first_presented_at" not in result["snapshot"]["values"]
    assert result["indemnity"] is None


def test_incident_is_not_an_exclusion_and_simulated_exclusion_always_needs_human(claims):
    late_delivery(claims)
    with sessions_for(claims.engine)() as session:
        session.add(Constraint(id="SYNTH-INCIDENT", parcel_id="SYNTH-001", reason="Emballage",
                               source="synthetic", active=True))
        session.commit()
    complete = claims.post(ADVISORIES, advisory_body(claims)).json()
    assert complete["inputs"]["exclusions"] == []
    assert complete["indemnity"]["outcome"]["status"] == "due"
    assert complete["indemnity"]["outcome"]["reasons"] != ["exclusion_recorded"]
    body = advisory_body(claims, {**SIMULATION, "exclusions": ["force_majeure"]})
    result = claims.post(ADVISORIES, body).json()
    assert result["indemnity"]["outcome"]["status"] == "to_review"
    assert result["financial_decision"] == "Décision requise"
    assert result["provenance"]["exclusions"]["kind"] == "simulation"


def test_replay_is_durable_actor_payload_bound_and_revalidated_for_scope(claims):
    confirm_delivery(claims)
    body = advisory_body(claims)
    first = claims.post(ADVISORIES, body).json()
    for _ in range(10):
        assert claims.post(ADVISORIES, body).json() == {**first, "duplicate": True}
    assert claims.post(ADVISORIES, {**body, "simulation": {}}).status_code == 409
    assert claims.post(ADVISORIES, body, "superviseur").status_code == 409
    with sessions_for(claims.engine)() as session:
        assert session.scalar(select(func.count()).select_from(ClaimAdvisory)) == 1
        session.delete(session.get(Access, ("demo-support", "warehouse", "DEPOT-A")))
        session.commit()
    assert claims.get(ADVISORIES).status_code == 404
    assert claims.post(ADVISORIES, body).status_code == 404
    assert claims.get(ADVISORIES, "superviseur").json()["history"][0]["id"] == body["event_id"]


@pytest.mark.parametrize("actor,status", [
    ("client", 403), ("expediteur", 403), ("atelier", 403), ("chauffeur", 403),
])
def test_private_advisories_require_scoped_support_or_tour(claims, actor, status):
    body = advisory_body(claims)
    assert claims.get(ADVISORIES, actor).status_code == status
    assert claims.post(ADVISORIES, body, actor).status_code == status
    for scoped in ("support", "superviseur"):
        hidden = "/operations/claims/claim-delay-SYNTH-002/advisories"
        assert claims.get(hidden, scoped).status_code == 404
        assert claims.post(hidden, body, scoped).status_code == 404
    assert claims.client.get(ADVISORIES).status_code == 401


@pytest.mark.parametrize("change", ["parcel", "proof", "event", "constraint", "instruction", "policy"])
def test_source_changes_mark_prior_snapshot_stale_and_reject_new_stale_request(
    claims, change, monkeypatch,
):
    confirm_delivery(claims)
    body = advisory_body(claims)
    assert claims.post(ADVISORIES, body).status_code == 200
    with sessions_for(claims.engine)() as session:
        if change == "parcel":
            session.get(Parcel, "SYNTH-001").reference_eta = session.get(
                Parcel, "SYNTH-001").contract_due + timedelta(days=1)
        elif change == "proof":
            session.scalar(select(Proof).where(Proof.parcel_id == "SYNTH-001")).digest = "b" * 64
        elif change == "event":
            session.get(ParcelEvent, "synthetic-delivery").occurred_at += timedelta(minutes=1)
        elif change == "constraint":
            session.add(Constraint(id="new", parcel_id="SYNTH-001", reason="Incident",
                                   source="synthetic", active=True))
        session.commit()
    if change == "instruction":
        assert command(claims, "assign").status_code == 200
    if change == "policy":
        document = default_policy().document()
        document["policy_version"] = "synthetic-policy-v2"
        policy = parse_policy(document)
        monkeypatch.setattr("operations.claim_advisory.default_policy", lambda: policy)
    assert claims.get(ADVISORIES).json()["history"][0]["stale"] is True
    replay = claims.post(ADVISORIES, body).json()
    assert replay["duplicate"] is replay["stale"] is True
    assert claims.post(ADVISORIES, {**body, "event_id": str(uuid.uuid4())}).status_code == 409


def test_change_during_computation_is_a_conflict_not_a_fresh_result(claims, monkeypatch):
    import operations.claim_advisory as module

    late_delivery(claims)
    original = module.evaluate_indemnity

    def calculate_and_change(*args):
        with sessions_for(claims.engine)() as session:
            session.get(Parcel, "SYNTH-001").stage = "À réconcilier"
            session.commit()
        return original(*args)

    monkeypatch.setattr(module, "evaluate_indemnity", calculate_and_change)
    assert claims.post(ADVISORIES, advisory_body(claims)).status_code == 409
    assert claims.get(ADVISORIES).json()["history"] == []


def test_concurrent_same_key_has_one_audit_effect_then_replays(claims, monkeypatch):
    import operations.claim_advisory as module

    late_delivery(claims)
    body = advisory_body(claims)
    barrier = Barrier(2)
    original = module.evaluate_indemnity

    def concurrent_calculation(*args):
        barrier.wait(timeout=10)
        return original(*args)

    monkeypatch.setattr(module, "evaluate_indemnity", concurrent_calculation)
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(lambda _: claims.post(ADVISORIES, body), range(2)))
    assert sorted(response.status_code for response in responses) == [200, 409]
    replay = claims.post(ADVISORIES, body)
    assert replay.status_code == 200
    assert replay.json()["duplicate"] is True
    assert len(claims.get(ADVISORIES).json()["history"]) == 1


@pytest.mark.parametrize("override", [
    {"deadline": "2026-01-01"}, {"delivered_at": "2026-12-01T10:00:00Z"},
    {"claim_received_at": "2026-12-01T10:00:00Z"}, {"service_code": "big_national"},
    {"transport_price_cents": True}, {"key_account": "false"},
    {"client_parcels_last_12_months": False}, {"exclusions": ["incident"]},
    {"first_presented_at": "2026-12-01T10:00:00"},
])
def test_rejects_authoritative_overrides_invalid_inputs_and_grid_fallback(claims, override):
    confirm_delivery(claims)
    body = advisory_body(claims, {**SIMULATION, **override})
    assert claims.post(ADVISORIES, body).status_code == 422
    assert claims.get(ADVISORIES).json()["history"] == []


def test_deadline_adapter_uses_existing_calendar_without_its_tariff_grid(claims):
    confirm_delivery(claims)
    with sessions_for(claims.engine)() as session:
        session.get(Parcel, "SYNTH-001").contract_due = None
        session.commit()
    body = advisory_body(claims, {
        **SIMULATION, "deadline_inputs": {
            "pickup_at": "2026-12-07T10:00:00+01:00",
            "measured": {"length_cm": 30, "width_cm": 20, "height_cm": 10},
            "distance_km": 100, "pickup_country": "FR", "delivery_country": "FR",
        },
    })
    result = claims.post(ADVISORIES, body).json()
    assert result["deadline"]["outcome"]["deadline"] == "2026-12-09"
    assert result["inputs"]["deadline"] == "2026-12-09"
    assert result["indemnity"]["outcome"]["transport_price_cents"] == 803
    assert result["indemnity"]["outcome"]["price_source"] == "explicit"
    assert "service_code" not in result["inputs"]
    assert result["provenance"]["deadline"]["kind"] == "simulation"


def test_unavailable_persistence_does_not_return_success_or_change_claim(claims):
    body = advisory_body(claims)

    def deny_insert(connection, cursor, statement, parameters, context, executemany):
        if statement.startswith("INSERT INTO r4t_claim_advisory"):
            raise OperationalError(statement, parameters, RuntimeError("synthetic outage"))

    event.listen(claims.engine, "before_cursor_execute", deny_insert)
    try:
        assert claims.post(ADVISORIES, body).status_code == 503
    finally:
        event.remove(claims.engine, "before_cursor_execute", deny_insert)
    assert claims.get(ADVISORIES).json()["history"] == []
    assert claims.get().json()["version"] == 0
