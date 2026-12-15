"""Synthetic damage intake; routing is advisory, the support queue is durable."""

CLAIMS = {
    "damaged": "Bonjour, le carton du colis référence TEST-001 est déchiré sur un côté.",
    "missing-reference": "Bonjour, mon colis est arrivé avec un carton éventré.",
}


def escalate_damage(sql, decisions, *, claim_id, parcel_id, scenario, evidence_case=None):
    text = CLAIMS[scenario]
    key = (str(claim_id), parcel_id, scenario, str(evidence_case) if evidence_case else None)
    if sql.claim_exists(*key):
        return {"claim_id": str(claim_id), "status": "human_review", "replayed": True}

    outcome = decisions.classify_claim(text)
    motif = outcome.get("motif") or "unknown"
    if outcome.get("error"):
        reason = "classifier_unavailable"
    elif not outcome.get("package_reference"):
        reason = "reference_missing"
    elif motif != "damage" or outcome["requires_human"]:
        reason = "triage_needs_review"
    else:
        reason = "damage_requires_review"
    record = sql.enqueue_claim(
        *key, motif, reason, outcome["decision_id"], outcome["policy_version"],
    )
    return {**record, "status": "human_review", "synthetic": True}
