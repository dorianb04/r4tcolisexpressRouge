from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from r4t_ai.decisions import load_policy
from r4t_ai.workflow import GovernedAI


def test_support_always_uses_guarded_agent_boundary_and_persists_audit():
    decisions, agents, journal = Mock(), Mock(), Mock()
    decisions.policy = load_policy()
    agents.draft_support.return_value = {"requires_human": True, "sendable_text": None}
    journal.record.return_value = "event-1"
    settings = SimpleNamespace(model_deployment="llm", decision_deployment="decision")
    workflow = GovernedAI(decisions, agents, journal, settings)
    evidence = {"parcel_id": "DEMO-1"}
    result = workflow.draft_support("Un colis manque.", evidence, "asst_test")
    agents.draft_support.assert_called_once_with(
        "Un colis manque.", evidence, decisions, assistant_id="asst_test",
    )
    assert result["audit_event_id"] == "event-1"
    assert result["sendable_text"] is None
    assert journal.record.call_args.kwargs["summary"]["risk_threshold"] == 0.3


def test_audit_failure_is_not_reported_as_success():
    decisions, agents, journal = Mock(), Mock(), Mock()
    decisions.policy = load_policy()
    decisions.classify_claim.return_value = {"requires_human": True}
    journal.record.side_effect = OSError("Journal unavailable")
    settings = SimpleNamespace(model_deployment="llm", decision_deployment="decision")
    with pytest.raises(OSError, match="Journal unavailable"):
        GovernedAI(decisions, agents, journal, settings).classify_claim("Un colis manque.")
