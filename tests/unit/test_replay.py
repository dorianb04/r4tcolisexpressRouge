from unittest.mock import Mock

import pytest

from r4t_ai.replay import replay_claims


def test_missing_human_labels_stop_before_any_inference():
    workflow = Mock()
    with pytest.raises(ValueError, match="Human-reviewed"):
        replay_claims({"fictitious": True, "cases": []}, workflow)
    workflow.classify_claim.assert_not_called()


def test_replay_measures_abstentions_without_claiming_acceptance():
    workflow = Mock()
    workflow.classify_claim.side_effect = [
        {"motif": "damage", "requires_human": False,
         "audit_event_id": "one", "policy_version": "test"},
        {"requires_human": True, "audit_event_id": "two", "policy_version": "test"},
    ]
    report = replay_claims({
        "fictitious": True, "labels_reviewed_by_human": True,
        "cases": [
            {"case_id": "case-1", "text": "Test damage", "expected_reason": "damage"},
            {"case_id": "case-2", "text": "Test delay", "expected_reason": "delay"},
        ],
    }, workflow)
    assert report["accuracy"] == 0.5
    assert report["abstentions"] == 1
    assert report["ac011_demonstrated"] is False
    assert report["ac035_evaluated"] is False
    assert "case-1" not in str(report)
