"""Value of information: the closed questions worth asking about a parcel's whereabouts.

CON-012: questions are only about the parcel (is it here?), never about a person's behaviour.
"""

from __future__ import annotations

import math

ROLE_OF = {
    "depot": "Quai",
    "vehicle": "Chauffeur",
    "recipient": "Destinataire",
    "sender": "Tour de contrôle",
    "relay": "Tour de contrôle",
}
TEMPLATES = {
    "depot": "Le colis {parcel} est-il physiquement présent sur votre quai ({place}) ?",
    "vehicle": "Le colis {parcel} est-il à bord de votre camion ({place}) ?",
    "recipient": "Avez-vous reçu le colis {parcel} ?",
    "sender": "Le colis {parcel} est-il encore chez l'expéditeur {place} ?",
    "relay": "Le colis {parcel} est-il présent au point relais {place} ?",
}
MIN_GAIN_BITS = 0.01


def entropy_bits(masses, kinds, unknown_spread: int) -> float:
    """Shannon entropy; the "unknown" mass is spread over ``unknown_spread`` places (HYP-B10)."""
    total = 0.0
    for p, kind in zip(masses, kinds, strict=True):
        if p <= 0:
            continue
        total -= p * math.log2(p)
        if kind == "unknown":
            total += p * math.log2(unknown_spread)
    return total


def _posterior(masses, index, likelihood_here, likelihood_elsewhere):
    weights = [
        p * (likelihood_here if i == index else likelihood_elsewhere)
        for i, p in enumerate(masses)
    ]
    total = sum(weights)
    return total, [w / total for w in weights] if total else masses


def expected_reduction(masses, kinds, index, error: float, spread: int) -> float:
    """Expected entropy reduction of « is the parcel at place ``index`` ? » (answer error rate)."""
    before = entropy_bits(masses, kinds, spread)
    p_yes, after_yes = _posterior(masses, index, 1 - error, error)
    p_no, after_no = _posterior(masses, index, error, 1 - error)
    after = p_yes * entropy_bits(after_yes, kinds, spread)
    after += p_no * entropy_bits(after_no, kinds, spread)
    return max(before - after, 0.0)


def rank_questions(parcel_id, locations, params, *, stake_eur=None, sender_id=""):
    masses = [p for _, _, p in locations]
    kinds = [k for k, _, _ in locations]
    weight = stake_eur if stake_eur and stake_eur > 0 else 1.0
    candidates = []
    for index, (kind, ident, mass) in enumerate(locations):
        if kind not in ROLE_OF:
            continue
        gain = expected_reduction(
            masses, kinds, index, params.answer_error, params.unknown_spread,
        )
        if gain < MIN_GAIN_BITS:
            continue
        if kind == "recipient":
            target = ident or f"destinataire:{parcel_id}"
        elif kind == "sender":
            target = ident or sender_id or f"expéditeur:{parcel_id}"
        elif ident:
            target = ident
        else:
            continue  # nobody identifiable to ask (place without id)
        place = ident or (sender_id if kind == "sender" else "")
        question = " ".join(TEMPLATES[kind].format(parcel=parcel_id, place=place).split())
        candidates.append({
            "to_role": ROLE_OF[kind],
            "target_id": target,
            "question": question,
            "expected_entropy_reduction_bits": round(gain, 4),
            "stake_eur": round(float(stake_eur or 0.0), 2),
            "score": round(gain * weight, 4),
            "_p": mass,
        })
    candidates.sort(key=lambda q: (-q["score"], -q["_p"], q["to_role"], q["target_id"]))
    for question in candidates:
        del question["_p"]
    return candidates[: int(params.ask["max_questions"])]
