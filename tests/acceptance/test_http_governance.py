"""Synthetic end-to-end HTTP/agent/Decision/audit integration, not live performance evidence."""

import json
from dataclasses import asdict
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from r4t_ai.agents import AgentService
from r4t_ai.audit import AuditJournal
from r4t_ai.decisions import DecisionService, load_policy
from r4t_ai.http import (
    SUPPORT_ROLE,
    EntraSettings,
    Principal,
    ServiceBindings,
    TrustedEvidence,
    build_azure_services,
    create_app,
)
from r4t_ai.knowledge import KnowledgeService
from r4t_ai.settings import Settings
from r4t_ai.workflow import GovernedAI


class DecisionTransport:
    def __init__(self, risk):
        self.risk = risk
        self.calls = []

    def request(self, method, url, *, scope, json=None, **kwargs):
        self.calls.append(json)
        answers = {}
        for name, question in json["questions"].items():
            if "detected" in question["criteria"]:
                probability = 0.95 if name == self.risk else 0.01
                distribution = {"detected": probability, "not_detected": 1 - probability}
            else:
                labels = list(question["criteria"])
                distribution = {label: 0.05 / (len(labels) - 1) for label in labels}
                distribution[labels[0]] = 0.95
            answers[name] = {
                "type": "choice", "choice": max(distribution, key=distribution.get),
                "probabilities": distribution,
            }
        return {"model": "microsoft-decision-1.1", "answers": answers}


@pytest.mark.parametrize("risk,blocked", [(None, False), ("refund_promise", True)])
def test_support_uses_trusted_dossier_real_guard_and_both_audits(
    tmp_path, monkeypatch, risk, blocked,
):
    settings = Settings("https://test.services.ai.azure.com", "", "")
    transport = DecisionTransport(risk)
    decisions = DecisionService(transport, settings)
    agents = AgentService(transport, settings)
    chunk = {
        "id": "sla-1", "content": "Le dossier est en cours de revue.",
        "source_url": "https://example.test/sla", "source_version": "1",
    }
    monkeypatch.setattr(KnowledgeService, "search", lambda self, query: [chunk])
    agent_calls = []

    def run_agent(agent_id, context):
        agent_calls.append((agent_id, context))
        return {
            "status": "completed", "text": json.dumps({
                "draft": "Votre dossier est en cours de revue.",
                "requires_human": False, "reasons": [],
            }),
            "citations": [{"type": "url_citation", "url": chunk["source_url"]}],
            "sendable_text": None, "requires_human": True, "reasons": [],
        }

    monkeypatch.setattr(agents, "run_agent", run_agent)
    journal_path = tmp_path / "workflow.jsonl"
    workflow = GovernedAI(decisions, agents, AuditJournal(journal_path), settings)
    actor_events = []

    def persist_actor(event):
        actor_events.append(event)
        return "persisted-actor-event"

    actor = Principal(
        "11111111-1111-4111-8111-111111111111",
        "33333333-3333-4333-8333-333333333333", frozenset({SUPPORT_ROLE}),
    )
    evidence_reads = []

    def read(principal, kind, resource_id):
        evidence_reads.append((principal, kind, resource_id))
        return TrustedEvidence(kind, resource_id, {"status": "in_review", "picked_up": True})

    bindings = ServiceBindings(
        lambda principal: workflow, SimpleNamespace(read=read),
        SimpleNamespace(permitted_warehouses=lambda principal: {"W1": "Paris"}),
        SimpleNamespace(record=persist_actor), lambda: True,
    )
    app = create_app(identity=EntraSettings(actor.tenant_id,
                     "22222222-2222-4222-8222-222222222222"), services=bindings)
    app.dependency_overrides[app.state.authenticate] = lambda: actor
    response = TestClient(app).post(
        "/ai/parcels/P1/support-draft", json={"message": "Ou est mon colis ?"},
    )
    assert response.status_code == 200
    envelope = response.json()
    result = envelope["result"]
    assert result["guard"]["blocked"] is blocked
    assert result["requires_human"] is blocked
    assert (result["sendable_text"] is None) is blocked
    assert envelope["execution_authorized"] is False
    assert envelope["human_review_status"] == "not_recorded"
    assert evidence_reads == [(actor, "parcel", "P1")]
    assert agent_calls[0][0] == "r4t-support-v1:1"
    assert agent_calls[0][1]["dossier"]["status"] == "in_review"
    assert len(transport.calls) == 1
    audit = json.loads(journal_path.read_text(encoding="utf-8"))
    assert audit["human_validation"] is None
    assert actor_events[0].workflow_event_id == audit["event_id"] == result["audit_event_id"]
    assert actor_events[0].actor_sha256 == actor.audit_subject
    for persisted in (audit, asdict(actor_events[0])):
        serialized = json.dumps(persisted)
        assert "Ou est mon colis" not in serialized
        assert "Votre dossier" not in serialized
        assert actor.object_id not in serialized


def test_production_composition_snapshots_policy_and_binds_verified_actor(tmp_path):
    actor = Principal(
        "11111111-1111-4111-8111-111111111111",
        "33333333-3333-4333-8333-333333333333", frozenset({SUPPORT_ROLE}),
    )
    policy_reads = []

    def active_policy():
        policy = load_policy()
        policy["policy_version"] = f"registry-active-{len(policy_reads) + 1}"
        policy_reads.append(policy)
        return policy

    def journals(principal):
        return AuditJournal(
            tmp_path / ("workflow.jsonl" if principal else "http.jsonl"),
            actor=f"entra:{principal.object_id}" if principal else "service:r4t-http",
        )

    bindings = build_azure_services(
        evidence=SimpleNamespace(read=lambda principal, kind, key: TrustedEvidence(
            kind, key, {"status": "in_review"},
        )),
        warehouses=SimpleNamespace(permitted_warehouses=lambda principal: {"W1": "Paris"}),
        policy_loader=active_policy, ready=lambda: True, journal_factory=journals,
        settings=Settings("https://test.services.ai.azure.com", "", ""),
        transport=DecisionTransport(None),
    )
    app = create_app(identity=EntraSettings(actor.tenant_id,
                     "22222222-2222-4222-8222-222222222222"), services=bindings)
    app.dependency_overrides[app.state.authenticate] = lambda: actor
    client = TestClient(app)
    for version in (1, 2):
        response = client.post("/ai/claims/classify", json={
            "parcel_id": "P1", "text": "Mon colis est abime.",
        })
        assert response.status_code == 200
        assert response.json()["result"]["policy_version"] == f"registry-active-{version}"
    events = [json.loads(line) for line in
              (tmp_path / "workflow.jsonl").read_text(encoding="utf-8").splitlines()]
    links = [json.loads(line) for line in
             (tmp_path / "http.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(events) == len(links) == len(policy_reads) == 2
    assert all(event["actor"] == f"entra:{actor.object_id}" for event in events)
    assert all(event["human_validation"] is None for event in events + links)
    assert [link["metadata"]["decision_id"] for link in links] == [
        event["event_id"] for event in events
    ]
