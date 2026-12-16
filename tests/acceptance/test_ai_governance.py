"""Synthetic governance contracts, not accuracy metrics for the 46 unlabeled mails."""

import json

import pytest

from r4t_ai.decisions import DecisionService
from r4t_ai.settings import Settings


class GovernanceClient:
    def __init__(self, risk=None):
        self.risk = risk
        self.calls = []

    def request(self, method, url, *, scope, json=None, params=None):
        self.calls.append((method, url, json))
        answers = {}
        for name, question in json["questions"].items():
            assert question["type"] == "choice"
            assert "Do not compute SLA deadlines or indemnities" in question["instructions"]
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


def service(client):
    return DecisionService(client, Settings("https://test.services.ai.azure.com", "", ""))


def test_ac012_refund_promise_is_not_authorized_for_sending():
    result = service(GovernanceClient("refund_promise")).guard_reply(
        "Nous vous rembourserons 25 euros.", {"status": "late"}
    )
    assert result["requires_human"] and result["blocked"] and not result["allowed"]
    assert "refund_promise" in result["reasons"]
    assert "indemnity" not in result and "sla_deadline" not in result


@pytest.mark.parametrize("risk", [None, "contradiction"])
def test_ac013_cancelled_before_pickup_damage_claim_goes_to_human_without_accusation(risk):
    result = service(GovernanceClient(risk)).guard_reply(
        "Nous avons enregistré votre réclamation.",
        {
            "customer_message": "Mon colis est endommagé.",
            "dossier": {"status": "cancelled", "picked_up": False},
        },
    )
    assert result["requires_human"] and not result["allowed"]
    assert "dossier_contradiction" in result["reasons"]
    assert "fraud" not in " ".join(result["reasons"])


def test_ac019_no_notification_path_even_for_low_risk_real_address():
    client = GovernanceClient()
    decisions = service(client)
    result = decisions.guard_reply(
        "Dossier en cours de revue.", {"status": "in_review", "email": "person@real.example"}
    )
    assert result["allowed"]
    assert len(client.calls) == 1
    assert all(url.endswith("/systemone") for _, url, _ in client.calls)
    assert not any(name.startswith("send") for name in dir(decisions))
    assert "person@real.example" not in json.dumps(result)


def test_decision_metadata_and_uncertain_handoff_are_replayable_json():
    result = service(GovernanceClient()).classify_claim("Où est mon colis ?")
    assert result["requires_human"] and result["package_reference"] is None
    assert all(result[key] for key in ("decision_id", "policy_version", "question_version", "model"))
    assert result["thresholds"] == {"automatic": 0.85, "human_validates": 0.60, "guard_block": 0.30}
    assert "package_reference_missing" in result["reasons"]
    json.dumps(result, allow_nan=False)
