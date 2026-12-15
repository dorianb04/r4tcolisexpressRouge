"""Classification-only replay; never substitutes for the full support acceptance test."""

import time

from .audit import fingerprint

REASONS = {"damage", "loss", "delay", "disputed_attempt", "other"}


def replay_claims(dataset: dict, workflow, clock=time.monotonic) -> dict:
    if dataset.get("fictitious") is not True:
        raise ValueError("This runner accepts only an explicitly fictitious hackathon corpus.")
    if dataset.get("labels_reviewed_by_human") is not True:
        raise ValueError("Human-reviewed reference labels are required before evaluation.")
    cases = dataset.get("cases")
    if not isinstance(cases, list) or not cases:
        raise ValueError("A nonempty labelled case list is required.")
    ids = set()
    for case in cases:
        if (
            not isinstance(case, dict)
            or not isinstance(case.get("case_id"), str) or not case["case_id"].strip()
            or case["case_id"] in ids
            or not isinstance(case.get("text"), str) or not case["text"].strip()
            or case.get("expected_reason") not in REASONS
        ):
            raise ValueError("Each case needs a unique ID, text and a valid human-labelled reason.")
        ids.add(case["case_id"])
    results = []
    for case in cases:
        start = clock()
        prediction = workflow.classify_claim(case["text"])
        reason = prediction.get("motif")
        if reason is not None and reason not in REASONS:
            raise ValueError("Classifier returned an unknown reason taxonomy.")
        results.append({
            "case_id_sha256": fingerprint(case["case_id"]),
            "expected_reason": case["expected_reason"],
            "predicted_reason": reason,
            "correct": reason == case["expected_reason"],
            "requires_human": prediction["requires_human"],
            "duration_seconds": clock() - start,
            "audit_event_id": prediction["audit_event_id"],
            "policy_version": prediction["policy_version"],
        })
    correct = sum(case["correct"] for case in results)
    accuracy = correct / len(results)
    return {
        "dataset_sha256": fingerprint(dataset),
        "labelled_cases": len(results),
        "correct": correct,
        "abstentions": sum(case["predicted_reason"] is None for case in results),
        "accuracy": accuracy,
        "ac011_demonstrated": len(results) == 46 and accuracy >= 0.90,
        "ac035_evaluated": False,
        "scope": "claim_reason_classification_only",
        "cases": results,
    }
