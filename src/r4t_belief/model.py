"""Belief v1: where a parcel is, who holds it and with what certainty (``believe``)."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from .events import Event, iso, known_at, utc
from .questions import entropy_bits, rank_questions
from .state import Situation, replay
from .survival import Params, default_params

SCHEMA = "r4t.belief.v1"
PARIS = ZoneInfo("Europe/Paris")
EVIDENCE_MAX = 8


@dataclass(frozen=True)
class Belief:
    parcel_id: str
    as_of: datetime
    locations: tuple[tuple[str, str, float], ...]
    holder_confirmed: dict | None
    open_transfer: dict | None
    silence_h: float
    anomaly_p: float
    entropy_bits: float
    p_on_time: float | None
    questions: tuple[dict, ...]
    evidence: tuple[dict, ...]
    state: str
    alert: bool
    account: dict | None = None

    def to_dict(self) -> dict:
        return {
            "schema": SCHEMA,
            "parcel_id": self.parcel_id,
            "as_of": iso(self.as_of),
            "locations": [
                {"place_kind": kind, "place_id": ident, "p": p}
                for kind, ident, p in self.locations
            ],
            "holder_confirmed": self.holder_confirmed,
            "open_transfer": self.open_transfer,
            "silence_h": self.silence_h,
            "anomaly_p": self.anomaly_p,
            "entropy_bits": self.entropy_bits,
            "p_on_time": self.p_on_time,
            "questions": [dict(q) for q in self.questions],
            "evidence": [dict(e) for e in self.evidence],
            "account": None if self.account is None else dict(self.account),
        }


def _locations(situation: Situation, anomaly: float, params: Params) -> list:
    if situation.terminal == "declared_lost":
        return [("unknown", "", 1.0)]
    if situation.terminal:
        kind, ident = situation.terminal_place
        return [(kind, ident, 1.0)]
    known = 1.0 - anomaly
    if situation.transfer_to is not None:
        share = params.release_share
        mass = [
            (*situation.transfer_from, known * share),
            (*situation.transfer_to, known * (1 - share)),
            ("unknown", "", anomaly),
        ]
    elif not situation.holder_confirmed:
        mass = [("unknown", "", 1.0)]
    elif situation.phase == "delivery":
        # HYP-B07: a parcel out for delivery that falls silent may have been handed over
        # without a scan; part of the doubt goes to the recipient.
        handed = anomaly * params.unseen_handover_share
        mass = [
            (situation.holder_kind, situation.holder_id, known),
            ("recipient", "", handed),
            ("unknown", "", anomaly - handed),
        ]
    else:
        mass = [(situation.holder_kind, situation.holder_id, known), ("unknown", "", anomaly)]
    merged: dict[tuple[str, str], float] = {}
    for kind, ident, p in mass:
        if kind == "unknown":
            ident = ""
        merged[(kind, ident)] = merged.get((kind, ident), 0.0) + p
    return [(k, i, p) for (k, i), p in merged.items() if p > 0]


def deadline_instant(deadline) -> datetime | None:
    """Accepts a datetime, a date (end of the Paris day, HYP-B08) or a ``DeadlineResult``."""
    if deadline is None:
        return None
    if hasattr(deadline, "deadline") and not isinstance(deadline, date):
        deadline = deadline.deadline
        if deadline is None:
            return None
    if isinstance(deadline, datetime):
        return utc(deadline)
    if isinstance(deadline, date):
        local = datetime.combine(deadline + timedelta(days=1), time(0, 0), tzinfo=PARIS)
        return utc(local) - timedelta(microseconds=1)
    return utc(deadline)


def eta_cdf(eta, at: datetime) -> float:
    """P(arrival <= at) for an ETA given as a datetime or as quantiles {level: datetime}.

    Levels may be floats (0.1) or labels ("p10"). The CDF is linear between quantiles and
    extrapolated with the slope of the nearest segment (HYP-B09).
    """
    if isinstance(eta, (datetime, str)):
        return 1.0 if utc(eta) <= at else 0.0
    merged: dict[float, float] = {}
    for level, moment in eta.items():
        if isinstance(level, str):
            text = level.strip()
            level = float(text[1:]) / 100 if text[:1] in ("p", "P") else float(text)
        moment = utc(moment).timestamp()
        merged[moment] = max(float(level), merged.get(moment, 0.0))
    points = sorted(merged.items())
    x = at.timestamp()
    if len(points) == 1:
        return 1.0 if x >= points[0][0] else 0.0
    if x <= points[0][0]:
        (x0, y0), (x1, y1) = points[0], points[1]
    elif x >= points[-1][0]:
        (x0, y0), (x1, y1) = points[-2], points[-1]
    else:
        index = next(i for i in range(1, len(points)) if x <= points[i][0])
        (x0, y0), (x1, y1) = points[index - 1], points[index]
    if x1 == x0:
        return min(max(y1 if x >= x1 else y0, 0.0), 1.0)
    return min(max(y0 + (y1 - y0) * (x - x0) / (x1 - x0), 0.0), 1.0)


def _p_on_time(situation, anomaly, deadline, eta) -> float | None:
    limit = deadline_instant(deadline)
    if limit is None:
        return None
    if situation.terminal == "delivered":
        return 1.0 if situation.terminal_at <= limit else 0.0
    if situation.terminal:
        return 0.0
    if eta is None or (isinstance(eta, dict) and not eta):
        return None
    return round((1.0 - anomaly) * eta_cdf(eta, limit), 4)


def _evidence(events: list[Event]) -> list[dict]:
    news = [e for e in events if e.kind not in ("position", "planned")][-EVIDENCE_MAX:]
    news += [e for e in events if e.kind == "planned"][-1:]
    positions = [e for e in events if e.kind == "position"][-1:]
    chosen = sorted(news + positions, key=Event.sort_key)
    return [{"kind": e.kind, "at": iso(e.at), "source": e.source} for e in chosen]


def _unknown(parcel_id: str, now: datetime, history: list[Event], account) -> Belief:
    """Only positions or plans are known: nowhere to place the parcel yet."""
    return Belief(
        parcel_id=parcel_id, as_of=now, locations=(("unknown", "", 1.0),),
        holder_confirmed=None, open_transfer=None, silence_h=0.0, anomaly_p=0.0,
        entropy_bits=0.0, p_on_time=None, questions=(), evidence=tuple(_evidence(history)),
        state="none", alert=False, account=account,
    )


def believe(
    events, now: datetime, params: Params | None = None, deadline=None, eta=None, *,
    stake_eur: float | None = None, account: dict | None = None,
) -> Belief:
    """Belief v1 of one parcel at ``now`` from the events known at that instant.

    ``account`` (extension): the sender's account block, copied as is into the belief.
    """
    params = params or default_params()
    now = utc(now)
    history = known_at(events, now)
    if not history:
        raise ValueError("Aucun événement connu pour ce colis à cet instant")
    if len({e.parcel_id for e in history}) != 1:
        raise ValueError("Les événements doivent concerner un seul colis")
    situation = replay(history)
    if situation.last_news_at is None:
        return _unknown(history[0].parcel_id, now, history, account)
    state = situation.state_key
    if situation.terminal:
        silence = 0.0
        anomaly = 1.0 if situation.terminal == "declared_lost" else 0.0
    else:
        silence = max((now - situation.silence_from()).total_seconds() / 3600, 0.0)
        anomaly = params.model(state).anomaly(silence)
    locations = _locations(situation, anomaly, params)
    locations.sort(key=lambda item: (-item[2], item[0], item[1]))
    entropy = entropy_bits([p for _, _, p in locations], [k for k, _, _ in locations],
                           params.unknown_spread)
    alert = not situation.terminal and anomaly >= params.ask["anomaly_p"]
    questions = []
    if not situation.terminal and (alert or entropy >= params.ask["entropy_bits"]):
        questions = rank_questions(
            situation.parcel_id, locations, params, stake_eur=stake_eur,
            sender_id=situation.sender_id,
        )
    holder = None
    if situation.terminal and situation.terminal != "declared_lost":
        kind, ident = situation.terminal_place
        holder = {"kind": kind, "id": ident, "since": iso(situation.terminal_at)}
    elif not situation.terminal and situation.holder_confirmed:
        holder = {
            "kind": situation.holder_kind, "id": situation.holder_id,
            "since": iso(situation.holder_since),
        }
    transfer = None
    if situation.transfer_to is not None:
        transfer = {
            "from": {"kind": situation.transfer_from[0], "id": situation.transfer_from[1]},
            "to": {"kind": situation.transfer_to[0], "id": situation.transfer_to[1]},
            "released_at": iso(situation.transfer_at),
        }
    return Belief(
        parcel_id=situation.parcel_id,
        as_of=now,
        locations=tuple(
            (k, i, round(p, 4)) for k, i, p in locations if round(p, 4) > 0
        ),
        holder_confirmed=holder,
        open_transfer=transfer,
        silence_h=round(silence, 2),
        anomaly_p=round(anomaly, 4),
        entropy_bits=round(entropy, 4) if math.isfinite(entropy) else 0.0,
        p_on_time=_p_on_time(situation, anomaly, deadline, eta),
        questions=tuple(questions),
        evidence=tuple(_evidence(history)),
        state=state,
        alert=alert,
        account=account,
    )
