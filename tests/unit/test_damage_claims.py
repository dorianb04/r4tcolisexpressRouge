from unittest.mock import Mock
from uuid import uuid4

import pytest

from r4t_ai.damage_claims import escalate_damage


@pytest.mark.parametrize(("scenario", "outcome", "motif", "reason"), [
    ("damaged", {"motif": "damage", "package_reference": "TEST-001", "requires_human": False},
     "damage", "damage_requires_review"),
    ("missing-reference", {"motif": "damage", "requires_human": True},
     "damage", "reference_missing"),
    ("damaged", {"error": {"code": "unavailable"}, "requires_human": True},
     "unknown", "classifier_unavailable"),
])
def test_synthetic_intake_routes_to_durable_human_review(scenario, outcome, motif, reason):
    sql, decisions = Mock(), Mock()
    sql.claim_exists.return_value = False
    sql.enqueue_claim.return_value = {"reason": reason}
    decisions.classify_claim.return_value = {
        **outcome, "decision_id": str(uuid4()), "policy_version": "test-version",
    }
    claim, evidence = uuid4(), uuid4()
    result = escalate_damage(
        sql, decisions, claim_id=claim, parcel_id=8, scenario=scenario, evidence_case=evidence,
    )
    sql.enqueue_claim.assert_called_once_with(
        str(claim), 8, scenario, str(evidence), motif, reason,
        decisions.classify_claim.return_value["decision_id"], "test-version",
    )
    assert result == {"reason": reason, "status": "human_review", "synthetic": True}


@pytest.mark.parametrize("authorized_replay", [True, False])
def test_replay_and_out_of_scope_case_never_call_foundry_or_write(authorized_replay):
    sql, decisions = Mock(), Mock()
    claim = uuid4()
    if authorized_replay:
        sql.claim_exists.return_value = True
        result = escalate_damage(sql, decisions, claim_id=claim, parcel_id=1, scenario="damaged")
        assert result["replayed"]
    else:
        sql.claim_exists.side_effect = PermissionError("Out of scope")
        with pytest.raises(PermissionError):
            escalate_damage(sql, decisions, claim_id=claim, parcel_id=1, scenario="damaged")
    decisions.classify_claim.assert_not_called()
    sql.enqueue_claim.assert_not_called()
