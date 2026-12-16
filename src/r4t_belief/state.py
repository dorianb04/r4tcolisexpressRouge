"""Replay of a parcel's events into its custody situation (holder, open transfer, state)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from .events import TERMINAL_KINDS, Event

PHASE_OF = {
    "picked_up": "transit",
    "transfer_received": "transit",
    "loaded": "transit",
    "unloaded": "transit",
    "scan": None,
    "out_for_delivery": "delivery",
    "delivery_attempt": "delivery",
}


@dataclass
class Situation:
    parcel_id: str = ""
    phase: str = "none"
    holder_kind: str = "unknown"
    holder_id: str = ""
    holder_since: datetime | None = None
    holder_confirmed: bool = False
    transfer_from: tuple[str, str] | None = None
    transfer_to: tuple[str, str] | None = None
    transfer_at: datetime | None = None
    retry: bool = False
    terminal: str | None = None
    terminal_at: datetime | None = None
    terminal_place: tuple[str, str] | None = None
    last_news_at: datetime | None = None
    planned_until: datetime | None = None
    last_vehicle: str = ""
    last_depot: str = ""
    sender_id: str = ""
    evidence: list[Event] = field(default_factory=list)

    @property
    def state_key(self) -> str:
        if self.terminal:
            return self.terminal
        if self.phase in ("registered", "transfer", "none"):
            return self.phase
        key = f"{self.phase}@{self.holder_kind if self.holder_confirmed else 'unknown'}"
        return key + ("+retry" if self.retry else "")

    def _hold(self, kind: str, ident: str, at: datetime) -> None:
        if kind == "unknown":
            self.holder_confirmed = False
            self.holder_kind, self.holder_id, self.holder_since = "unknown", "", at
            return
        if not (self.holder_confirmed and (kind, ident) == (self.holder_kind, self.holder_id)):
            self.holder_since = at
        self.holder_kind, self.holder_id, self.holder_confirmed = kind, ident, True
        if kind == "vehicle":
            self.last_vehicle = ident
        elif kind == "depot":
            self.last_depot = ident

    def apply(self, event: Event) -> None:
        self.parcel_id = event.parcel_id
        self.evidence.append(event)
        if self.terminal:
            return
        if event.kind == "position":
            return
        if event.kind == "planned":
            if event.expected_at is not None:
                self.planned_until = max(event.expected_at, self.planned_until or event.at)
            return
        self.last_news_at = event.at
        if self.planned_until is not None and event.at >= self.planned_until:
            self.planned_until = None
        kind, place = event.kind, (event.place_kind, event.place_id)
        if kind in TERMINAL_KINDS:
            self.terminal, self.terminal_at = kind, event.at
            default = {"delivered": "recipient", "returned": "sender", "cancelled": "sender"}
            self.terminal_place = (
                place if place[0] != "unknown" else (default.get(kind, "unknown"), "")
            )
            self.transfer_from = self.transfer_to = self.transfer_at = None
            return
        if kind == "registered":
            self.phase = "registered"
            sender = place if place[0] != "unknown" else ("sender", event.actor_id)
            self.sender_id = sender[1]
            self._hold(*sender, event.at)
            return
        if kind == "transfer_released":
            origin = place if place[0] != "unknown" else (self.holder_kind, self.holder_id)
            self.transfer_from = origin
            self.transfer_to = (event.to_kind, event.to_id)
            self.transfer_at = event.at
            self.phase = "transfer"
            return
        previous = self.phase
        phase = PHASE_OF[kind]
        if phase is None:  # scan: confirms presence, keeps the current phase
            phase = "transit" if previous in ("registered", "none", "transfer") else previous
        if previous == "delivery" and phase == "transit" or kind == "delivery_attempt":
            self.retry = True
        if self.transfer_to is not None:
            self.transfer_from = self.transfer_to = self.transfer_at = None
        self.phase = phase
        if kind == "delivery_attempt" and place[0] in ("unknown", "recipient"):
            return
        self._hold(*place, event.at)


    def silence_from(self) -> datetime | None:
        """Start of the silence clock: last news, or the planned next movement if later."""
        if self.last_news_at is None:
            return None
        if self.planned_until is not None and self.planned_until > self.last_news_at:
            return self.planned_until
        return self.last_news_at


def replay(events) -> Situation:
    situation = Situation()
    for event in events:
        situation.apply(event)
    return situation
