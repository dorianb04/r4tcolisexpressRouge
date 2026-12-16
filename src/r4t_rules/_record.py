"""Decision-journal records shared by every rule (NFR-008)."""

import hashlib
import json
from collections.abc import Iterable
from datetime import date


def iso(value: date | None) -> str | None:
    return None if value is None else value.isoformat()


def unique(items: Iterable[str]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(items))


def fingerprint(value) -> str:
    """SHA-256 of canonical JSON, used instead of copying free text or bulky inputs."""
    return hashlib.sha256(
        json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False).encode()
    ).hexdigest()


def decision_record(
    *, rule: str, decision_id: str | None, requirements: Iterable[str], policy, inputs: dict,
    thresholds: dict, outcome: dict, requires_human: bool, explanation: str,
    contract_refs: Iterable[str], hypotheses: Iterable[str], related_decisions: Iterable[str] = (),
) -> dict:
    """A JSON-ready journal entry: inputs, decider, rule version, threshold, outcome (NFR-008)."""
    return {
        "rule": rule,
        "decision_id": decision_id,
        "related_decisions": list(related_decisions),
        "requirements": list(requirements),
        "decider": "rule",
        "policy_version": policy.policy_version,
        "registry": policy.registry,
        "inputs": inputs,
        "thresholds": thresholds,
        "outcome": outcome,
        "requires_human": requires_human,
        "confidence": None,
        "human_validation": None,
        "contract_refs": list(contract_refs),
        "hypotheses": list(hypotheses),
        "explanation": explanation,
    }
