import json
from unittest.mock import Mock

import pytest

from r4t_ai.audit import AuditJournal, BlobAuditJournal


def test_journal_preserves_traceability_without_customer_text(tmp_path):
    path = tmp_path / "audit.jsonl"
    journal = AuditJournal(path)
    event_id = journal.record(
        "claim", {"text": "PRIVATE CUSTOMER MESSAGE"}, {"reason": "loss"},
        policy_version="test-policy", deployment="decision",
        summary={"requires_human": True, "confidence": 0.7},
    )
    serialized = path.read_text(encoding="utf-8")
    event = json.loads(serialized)
    assert "PRIVATE CUSTOMER MESSAGE" not in serialized
    assert event["event_id"] == event_id
    assert len(event["input_sha256"]) == len(event["output_sha256"]) == 64
    assert event["human_validation"] is None
    assert event["policy_version"] == "test-policy"
    journal.record("claim", {}, {}, policy_version="test-policy", deployment="decision")
    assert len(path.read_text(encoding="utf-8").splitlines()) == 2


def test_unapproved_audit_fields_fail_instead_of_leaking_text(tmp_path):
    with pytest.raises(ValueError, match="Unapproved audit summary"):
        AuditJournal(tmp_path / "audit.jsonl").record(
            "claim", {}, {}, policy_version="test", deployment="decision",
            summary={"reason": "Private text"},
        )


def test_blob_journal_is_append_only_and_keeps_authenticated_actor():
    container = Mock()
    journal = BlobAuditJournal(
        "https://r4tdemo.blob.core.windows.net", "audit-ia",
        actor="entra:verified-operator-id", container_client=container,
    )
    event_id = journal.record(
        "claim", {"text": "PRIVATE BODY"}, {"motif": "damage"},
        policy_version="test", deployment="decision",
    )
    call = container.upload_blob.call_args.kwargs
    event = json.loads(call["data"])
    assert call["overwrite"] is False
    assert call["name"].endswith(f"/{event_id}.json")
    assert event["actor"] == "entra:verified-operator-id"
    assert b"PRIVATE BODY" not in call["data"]


def test_blob_failure_cannot_be_a_successful_audit():
    container = Mock()
    container.upload_blob.side_effect = OSError("Storage unavailable")
    journal = BlobAuditJournal(
        "https://r4tdemo.blob.core.windows.net", "audit-ia", container_client=container,
    )
    with pytest.raises(OSError, match="Storage unavailable"):
        journal.record("claim", {}, {}, policy_version="test", deployment="decision")


def test_human_review_records_verified_actor_without_executing_an_action(tmp_path):
    path = tmp_path / "audit.jsonl"
    journal = AuditJournal(path, actor="entra:verified-operator")
    prior = "a22ed5f6-50c5-4588-ae94-4c962edc236c"
    journal.record(
        "human_review", {}, {"approved": False}, policy_version="test",
        deployment="human", human_validation=False, reviewed_event_id=prior,
    )
    event = json.loads(path.read_text(encoding="utf-8"))
    assert event["human_validation"] == {"approved": False, "reviewed_event_id": prior}
    assert event["actor"] == "entra:verified-operator"


def test_service_cannot_record_a_human_approval(tmp_path):
    with pytest.raises(ValueError, match="authenticated actor"):
        AuditJournal(tmp_path / "audit.jsonl").record(
            "human_review", {}, {}, policy_version="test", deployment="human",
            human_validation=True, reviewed_event_id="a22ed5f6-50c5-4588-ae94-4c962edc236c",
        )
