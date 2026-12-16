"""Empirical survival of "time to next event" per custody state, and its fitting.

Only aggregates are stored (knots of the survival curve, quantiles, counts, prior of anomaly):
never a parcel identifier nor a raw event.
"""

from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from .events import TERMINAL_KINDS
from .state import Situation

SCHEMA = "r4t.belief.params.v1"
PARAMS_PATH = Path(__file__).with_name("params-v1.json")
MAX_KNOTS = 48

# HYP-B03: no history of two-step handovers exists; a confirmed handover normally closes within
# minutes (assumed median 10 min, 90 % within 1 h, 99 % within 4 h).
TRANSFER_DEFAULT = {
    "prior": 0.02,
    "survival": [[0.17, 0.5], [0.5, 0.25], [1.0, 0.1], [2.0, 0.04], [4.0, 0.01]],
    "tail_half_life_h": 1.0,
    "n": 0,
    "source": "HYP-B03",
}
# HYP-B04: a state never seen in the history falls back to a coarser state, then to this
# deliberately wide default (median 24 h, 99 % within 5 days).
DEFAULT_STATE = {
    "prior": 0.02,
    "survival": [[6.0, 0.8], [24.0, 0.5], [48.0, 0.2], [120.0, 0.01]],
    "tail_half_life_h": 24.0,
    "n": 0,
    "source": "HYP-B04",
}
DEFAULTS = {
    "unknown_spread": 16,
    "prior_floor": 0.005,
    "answer_error": 0.05,
    "unseen_handover_share": 0.3,
    "release_share": 0.3,
    "loss_half_life_h": 0.5,
    "ask": {"anomaly_p": 0.5, "entropy_bits": 2.0, "max_questions": 3},
}


@dataclass(frozen=True)
class StateModel:
    key: str
    prior: float
    knots: tuple[tuple[float, float], ...]
    tail_half_life_h: float
    floor: float
    loss_half_life_h: float = 0.5

    def survival(self, hours: float) -> float:
        """P(a normal parcel in this state is still without news after ``hours``)."""
        value = 1.0
        for t, s in self.knots:
            if hours < t:
                return value
            value = s
        last_t = self.knots[-1][0] if self.knots else 0.0
        base = max(value, self.floor)
        return base * 0.5 ** ((hours - last_t) / self.tail_half_life_h)

    def anomaly(self, hours: float) -> float:
        """P(the parcel is no longer where we believe | silence ``hours``) — HYP-B14.

        A stay ends in a loss with prior π; such a parcel stays silent, the loss itself
        happening ``L`` hours after the last event (G = CDF of L, fast). A normal parcel
        follows the survival curve S. Bayes: π·G(t) / (π + (1−π)·S(t)). Zero right after a
        confirmed event, → 1 as the silence exceeds what normal parcels experience.
        """
        hours = max(hours, 0.0)
        went_missing = 1.0 - 0.5 ** (hours / self.loss_half_life_h)
        s = self.survival(hours)
        return self.prior * went_missing / (self.prior + (1.0 - self.prior) * s)

    def alert_after(self, threshold: float, horizon_h: float = 24 * 365) -> float | None:
        """Smallest silence (hours) at which ``anomaly`` reaches ``threshold`` (bisection)."""
        if self.anomaly(horizon_h) < threshold:
            return None
        low, high = 0.0, horizon_h
        for _ in range(80):
            middle = (low + high) / 2
            if self.anomaly(middle) >= threshold:
                high = middle
            else:
                low = middle
        return high


class Params:
    def __init__(self, document: dict):
        if document.get("schema") != SCHEMA:
            raise ValueError("Paramètres de croyance : schéma inattendu")
        self.document = document
        settings = {**DEFAULTS, **document.get("settings", {})}
        self.unknown_spread = int(settings["unknown_spread"])
        self.prior_floor = float(settings["prior_floor"])
        self.answer_error = float(settings["answer_error"])
        self.unseen_handover_share = float(settings["unseen_handover_share"])
        self.release_share = float(settings["release_share"])
        self.loss_half_life_h = float(settings["loss_half_life_h"])
        self.ask = {**DEFAULTS["ask"], **settings.get("ask", {})}
        self.states = {
            key: self._model(key, value) for key, value in document.get("states", {}).items()
        }
        self.states.setdefault("transfer", self._model("transfer", TRANSFER_DEFAULT))
        self.default = self._model("default", DEFAULT_STATE)

    def _model(self, key: str, value: dict) -> StateModel:
        n = int(value.get("n", 0))
        # HYP-B06: "no normal parcel out of n stayed silent that long" is not proof of
        # impossibility; the curve never goes below half a parcel out of n + 1.
        floor = 0.5 / (n + 1) if n else 0.01
        return StateModel(
            key=key,
            prior=max(float(value["prior"]), self.prior_floor),
            knots=tuple((float(t), max(float(s), floor)) for t, s in value["survival"]),
            tail_half_life_h=float(value["tail_half_life_h"]),
            floor=floor,
            loss_half_life_h=self.loss_half_life_h,
        )

    def model(self, key: str) -> StateModel:
        """State model with fallback: exact key, without retry, same holder, default."""
        base = key.replace("+retry", "")
        phase, _, holder = base.partition("@")
        candidates = [key, base]
        if holder:
            candidates += [f"{other}@{holder}" for other in ("transit", "delivery")]
            candidates.append(f"{phase}@unknown")
        for candidate in candidates:
            if candidate in self.states:
                return self.states[candidate]
        return self.default


@cache
def _default_document() -> str:
    return PARAMS_PATH.read_text(encoding="utf-8")


def load_params(path: str | Path | None = None) -> Params:
    text = _default_document() if path is None else Path(path).read_text(encoding="utf-8")
    return Params(json.loads(text))


def default_params() -> Params:
    return load_params()


# ---------------------------------------------------------------- fitting


def segments(events, end_at):
    """(state_key, hours, outcome) for each stay in a state: next event, loss or censored."""
    situation = Situation()
    out = []
    for event in events:
        if event.kind in ("position", "planned"):
            situation.apply(event)
            continue
        if situation.last_news_at is not None and not situation.terminal:
            hours = (event.at - situation.last_news_at).total_seconds() / 3600
            outcome = "lost" if event.kind == "declared_lost" else "event"
            out.append((situation.state_key, hours, outcome, event.kind))
        situation.apply(event)
    if situation.last_news_at is not None and not situation.terminal:
        hours = (end_at - situation.last_news_at).total_seconds() / 3600
        out.append((situation.state_key, hours, "censored", None))
    return out


def kaplan_meier(durations: list[tuple[float, bool]]) -> list[tuple[float, float]]:
    """Knots (t, S(t)) of the Kaplan–Meier estimator; ``True`` marks an observed event."""
    grouped = defaultdict(lambda: [0, 0])
    for hours, observed in durations:
        grouped[round(hours, 2)][0 if observed else 1] += 1
    at_risk = len(durations)
    survival = 1.0
    knots = []
    for t in sorted(grouped):
        deaths, censored = grouped[t]
        if deaths and at_risk:
            survival *= 1 - deaths / at_risk
            knots.append((t, round(survival, 6)))
        at_risk -= deaths + censored
    return knots


def _thin(knots):
    if len(knots) <= MAX_KNOTS:
        return knots
    step = (len(knots) - 1) / (MAX_KNOTS - 1)
    picked = sorted({round(i * step) for i in range(MAX_KNOTS)})
    return [knots[i] for i in picked]


def _quantile(knots, level):
    for t, s in knots:
        if s <= 1 - level:
            return t
    return None


def fit(parcels, end_at, *, prior_floor: float = DEFAULTS["prior_floor"]) -> dict:
    """Fit the per-state survival on replayed journeys (``parcels``: iterable of event lists)."""
    by_state = defaultdict(list)
    lost = defaultdict(int)
    for events in parcels:
        for key, hours, outcome, _ in segments(events, end_at):
            if key in TERMINAL_KINDS:
                continue
            if outcome == "lost":
                lost[key] += 1
            else:
                by_state[key].append((hours, outcome == "event"))
    states = {}
    for key in sorted(set(by_state) | set(lost)):
        durations = by_state.get(key, [])
        knots = kaplan_meier(durations)
        entered = len(durations) + lost[key]
        observed = sum(1 for _, seen in durations if seen)
        p50 = _quantile(knots, 0.5)
        states[key] = {
            "n": observed,
            "censored": len(durations) - observed,
            "lost": lost[key],
            "prior": round(max((lost[key] + 0.5) / (entered + 1), prior_floor), 6),
            "quantiles_h": {
                f"p{int(level * 100)}": _quantile(knots, level) for level in (0.5, 0.9, 0.99)
            },
            "survival": [list(k) for k in _thin(knots)] or [[24.0, 0.5]],
            # HYP-B05: beyond the longest observed silence, survival halves every median gap.
            "tail_half_life_h": max(1.0, p50 or 1.0),
        }
    return states
