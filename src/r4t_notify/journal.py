"""Decision records (NFR-008) for the parcel evidence file (FR-022), aligned with r4t_ai.audit.

Every decision (notify, not notify, block, options proposed, choice recorded or refused)
yields one record: masked inputs, decider ``rule``, policy and templates versions, the
threshold used and the outcome. Identifiers are deterministic, so replaying the same event
produces the same records and the journal owner can deduplicate them.
"""

import hashlib
import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

DEPLOYMENT = "r4t-notify:simulated-channel"


def fingerprint(value) -> str:
    """Same canonical SHA-256 as ``r4t_ai.audit.fingerprint``."""
    return hashlib.sha256(
        json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False).encode()
    ).hexdigest()


@dataclass(frozen=True)
class DecisionRecord:
    record_id: str
    recorded_at: datetime
    operation: str
    decision_id: str
    outcome: str
    parcel_id: str
    trigger: Mapping
    inputs: Mapping
    output: Mapping
    reasons: tuple[str, ...]
    policy_version: str
    templates_version: str
    threshold: Mapping | None
    actor: str
    decider: str = "rule"
    audience: str | None = None
    channel: str | None = None
    message_id: str | None = None
    idempotency_key: str | None = None
    requires_human: bool = False
    human_validation: Mapping | None = None

    def to_record(self) -> dict:
        """Journal row: the ``AuditJournal`` fields plus the evidence-file details."""
        inputs, output = _plain(self.inputs), _plain(self.output)
        return {
            "event_id": self.record_id,
            "recorded_at": self.recorded_at.isoformat(),
            "actor": self.actor,
            "operation": f"notifications.{self.operation}",
            "input_sha256": fingerprint(inputs),
            "output_sha256": fingerprint(output),
            "policy_version": self.policy_version,
            "deployment": DEPLOYMENT,
            "metadata": {
                "decision_id": self.decision_id,
                "route": self.outcome,
                "thresholds": _plain(self.threshold) if self.threshold else {},
            },
            "summary": {
                "blocked": self.outcome == "blocked",
                "requires_human": self.requires_human,
            },
            "human_validation": _plain(self.human_validation) if self.human_validation else None,
            "parcel_id": self.parcel_id,
            "decider": self.decider,
            "outcome": self.outcome,
            "reasons": list(self.reasons),
            "trigger": _plain(self.trigger),
            "inputs": inputs,
            "output": output,
            "templates_version": self.templates_version,
            "audience": self.audience,
            "channel": self.channel,
            "message_id": self.message_id,
            "idempotency_key": self.idempotency_key,
            "simulated": True,
        }

    def audit_kwargs(self) -> dict:
        """Arguments for ``r4t_ai.audit.AuditJournal.record`` (allowed fields only)."""
        return {
            "operation": f"notifications.{self.operation}.{self.outcome}",
            "inputs": _plain(self.inputs),
            "result": _plain(self.output),
            "policy_version": self.policy_version,
            "deployment": DEPLOYMENT,
            "summary": {
                "blocked": self.outcome == "blocked",
                "requires_human": self.requires_human,
            },
            "metadata": {
                "decision_id": self.decision_id,
                "route": self.outcome,
                "thresholds": _plain(self.threshold) if self.threshold else {},
            },
        }


def _plain(value):
    if isinstance(value, Mapping):
        return {str(key): _plain(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(item) for item in value]
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return value


def new_record(
    policy, *, now: datetime, operation: str, decision_id: str, outcome: str, parcel_id: str,
    trigger: Mapping, inputs: Mapping, output: Mapping | None = None,
    reasons: Iterable[str] = (), threshold: Mapping | None = None, audience: str | None = None,
    channel: str | None = None, message_id: str | None = None,
    idempotency_key: str | None = None, requires_human: bool = False,
    human_validation: Mapping | None = None,
) -> DecisionRecord:
    reasons = tuple(reasons)
    output = dict(output or {})
    record_id = fingerprint({
        "operation": operation, "outcome": outcome, "parcel": parcel_id,
        "trigger": _plain(trigger), "audience": audience, "channel": channel,
        "message": message_id, "reasons": list(reasons), "inputs": _plain(inputs),
        "policy": policy.policy_version,
    })[:32]
    return DecisionRecord(
        record_id=record_id, recorded_at=now, operation=operation, decision_id=decision_id,
        outcome=outcome, parcel_id=parcel_id, trigger=dict(trigger), inputs=dict(inputs),
        output=output, reasons=reasons, policy_version=policy.policy_version,
        templates_version=policy.templates_version, threshold=threshold, actor=policy.actor,
        decider=policy.decider, audience=audience, channel=channel, message_id=message_id,
        idempotency_key=idempotency_key, requires_human=requires_human,
        human_validation=human_validation,
    )


def append_jsonl(path, rows: Iterable[Mapping]) -> int:
    """The only side effect of the package: an explicit append to a caller-chosen file."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with target.open("a", encoding="utf-8", newline="\n") as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False, sort_keys=True, allow_nan=False))
            stream.write("\n")
            count += 1
    return count


def evidence_entries(*items) -> list[dict]:
    """Rows for the parcel evidence file: decisions and simulated messages, in order."""
    rows = []
    for item in items:
        if isinstance(item, DecisionRecord):
            rows.append({"entry": "decision", **item.to_record()})
            continue
        for record in getattr(item, "records", ()):
            rows.append({"entry": "decision", **record.to_record()})
        for message in getattr(item, "messages", ()):
            rows.append({"entry": "message", **message.to_dict()})
        record = getattr(item, "record", None)
        if isinstance(record, DecisionRecord):
            rows.append({"entry": "decision", **record.to_record()})
    return rows
