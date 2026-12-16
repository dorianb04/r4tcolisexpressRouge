import json
from datetime import UTC, date, datetime
from pathlib import Path

import pytest

import r4t_notify
from r4t_notify import (
    AddressNotAllowed,
    AttemptResult,
    Message,
    Outcome,
    Party,
    SimulatedChannel,
    append_jsonl,
    evidence_entries,
    plan_attempt,
)
from r4t_notify.recipients import EMAIL_CHANNEL, SMS_CHANNEL

NOW = datetime(2026, 12, 21, 9, 0, tzinfo=UTC)
LEA = Party("recipient", email="lea@example.invalid")
DATES = [date(2026, 12, 22), date(2026, 12, 23)]


def absent_plan(recipient=LEA, event="evt-1"):
    attempt = AttemptResult("DEMO-001", event, Outcome.ABSENT, NOW, "Tours")
    return plan_attempt(attempt, recipient=recipient, now=NOW, candidate_dates=DATES)


def forged(address, channel=EMAIL_CHANNEL):
    return Message(
        message_id="m1", idempotency_key="k1", parcel_id="DEMO-001", trigger_event_id="e1",
        kind="eta_change.recipient", audience="recipient", channel=channel,
        address_masked="***", subject="s", body="b", created_at=NOW,
        policy_version="p", templates_version="t", address=address,
    )


def test_jsonl_outbox_is_simulated_masked_and_written_only_where_asked(tmp_path):
    path = tmp_path / "boite" / "outbox.jsonl"
    channel = SimulatedChannel(path=path)
    delivery = channel.deliver_plan(absent_plan())[0]
    assert delivery.simulated and not delivery.duplicate
    lines = path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    row = json.loads(lines[0])
    assert row["simulated"] is True and row["channel"] == EMAIL_CHANNEL
    assert row["address_masked"] == "l***@example.invalid"
    assert "lea@example.invalid" not in lines[0]
    assert len(row["options"]) == 4 and row["offer_id"]
    assert channel.messages[0] == row
    assert channel.inbox("lea@example.invalid") == (row,)
    assert channel.inbox("lea@EXAMPLE.INVALID") == (row,)
    assert channel.inbox("other@example.invalid") == ()


def test_in_memory_channel_writes_no_file(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    channel = SimulatedChannel()
    channel.deliver_plan(absent_plan())
    assert len(channel.messages) == 1 and list(tmp_path.iterdir()) == []


def test_outbox_stays_idempotent_across_restarts(tmp_path):
    path = tmp_path / "outbox.jsonl"
    SimulatedChannel(path=path).deliver_plan(absent_plan())
    restarted = SimulatedChannel(path=path)
    assert [d.duplicate for d in restarted.deliver_plan(absent_plan())] == [True]
    assert [d.duplicate for d in restarted.deliver_plan(absent_plan(event="evt-2"))] == [False]
    assert len(path.read_text(encoding="utf-8").splitlines()) == 2


@pytest.mark.parametrize("address, channel", [
    ("someone@example.com", EMAIL_CHANNEL),
    ("lea@sub.example.invalid", EMAIL_CHANNEL),
    ("lea@example.invalid ", EMAIL_CHANNEL),
    ("", EMAIL_CHANNEL),
    ("06 12 34 56 78", SMS_CHANNEL),
    ("lea@example.invalid", "smtp"),
])
def test_channel_refuses_any_message_outside_the_allowlist(tmp_path, address, channel):
    path = tmp_path / "outbox.jsonl"
    outbox = SimulatedChannel(path=path)
    with pytest.raises(AddressNotAllowed):
        outbox.deliver(forged(address, channel))
    assert outbox.messages == () and not path.exists()


def test_channel_accepts_only_simulated_messages():
    channel = SimulatedChannel()
    with pytest.raises(TypeError):
        channel.deliver({"address": "lea@example.invalid"})
    message = forged("lea@example.invalid")
    object.__setattr__(message, "simulated", False)
    with pytest.raises(TypeError):
        channel.deliver(message)


def test_corrupt_or_unmarked_outbox_fails_visibly(tmp_path):
    corrupt = tmp_path / "corrupt.jsonl"
    corrupt.write_text("{not json}\n", encoding="utf-8")
    with pytest.raises(ValueError, match="line 1"):
        SimulatedChannel(path=corrupt)
    unmarked = tmp_path / "unmarked.jsonl"
    unmarked.write_text(json.dumps({"idempotency_key": "k"}) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="simulated"):
        SimulatedChannel(path=unmarked)


def test_evidence_file_rows_hold_decisions_and_messages_without_clear_addresses(tmp_path):
    plan = absent_plan()
    rows = evidence_entries(plan)
    assert [row["entry"] for row in rows] == ["decision", "decision", "message"]
    path = tmp_path / "dossier-DEMO-001.jsonl"
    assert append_jsonl(path, rows) == 3
    text = path.read_text(encoding="utf-8")
    assert "lea@example.invalid" not in text
    decision = json.loads(text.splitlines()[1])
    assert {"event_id", "recorded_at", "actor", "operation", "input_sha256", "output_sha256",
            "policy_version", "deployment", "metadata", "summary",
            "human_validation"} <= set(decision)
    assert decision["decider"] == "rule" and decision["outcome"] == "notify"
    assert decision["message_id"] == plan.messages[0].message_id


def test_decision_records_fit_the_existing_ai_audit_journal(tmp_path):
    from r4t_ai.audit import AuditJournal

    journal = AuditJournal(tmp_path / "audit.jsonl")
    for record in absent_plan(Party("recipient", email="lea@example.com")).records:
        assert journal.record(**record.audit_kwargs())
    text = (tmp_path / "audit.jsonl").read_text(encoding="utf-8")
    assert "lea@example.com" not in text
    routes = [json.loads(line)["metadata"]["route"] for line in text.splitlines()]
    assert routes == ["handoff", "blocked", "not_notify"]


def test_package_contains_no_sending_capability():
    forbidden = ("smtplib", "socket", "requests", "httpx", "urllib.request", "http.client",
                 "azure", "twilio", "sendgrid")
    for source in Path(r4t_notify.__file__).parent.glob("*.py"):
        lines = source.read_text(encoding="utf-8").splitlines()
        imports = [line for line in lines if line.lstrip().startswith(("import ", "from "))]
        for line in imports:
            assert not any(name in line for name in forbidden), (source.name, line)
