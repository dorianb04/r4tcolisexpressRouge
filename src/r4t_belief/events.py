"""Generic parcel event consumed by the belief engine (input of ``believe``)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

KINDS = (
    "registered",
    "picked_up",
    "transfer_released",
    "transfer_received",
    "loaded",
    "unloaded",
    "out_for_delivery",
    "delivery_attempt",
    "delivered",
    "returned",
    "cancelled",
    "declared_lost",
    "scan",
    "position",
    "planned",
)
PLACE_KINDS = ("depot", "vehicle", "recipient", "relay", "sender", "unknown")
TERMINAL_KINDS = frozenset({"delivered", "returned", "cancelled", "declared_lost"})
# Tie-break inside the same instant: the business order of a journey.
_ORDER = {kind: index for index, kind in enumerate(KINDS)}


def utc(value: datetime | str) -> datetime:
    """Aware UTC datetime; naive values are read as UTC (callers convert local time first)."""
    if isinstance(value, str):
        value = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if not isinstance(value, datetime):
        raise TypeError("datetime attendu")
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    return utc(value).replace(microsecond=0).isoformat().replace("+00:00", "Z")


@dataclass(frozen=True)
class Event:
    """One observation about one parcel.

    ``place_*`` is where the observation was made (the holder after the event), ``actor_*``
    who reported it. ``to_*`` is only used by ``transfer_released`` (expected receiver).
    ``planned`` carries ``expected_at``: the planned next movement (e.g. a tour departure);
    silence only counts after it (HYP-B13).
    """

    parcel_id: str
    kind: str
    at: datetime
    recorded_at: datetime | None = None
    place_kind: str = "unknown"
    place_id: str = ""
    actor_kind: str = ""
    actor_id: str = ""
    source: str = ""
    to_kind: str = "unknown"
    to_id: str = ""
    expected_at: datetime | None = None

    def __post_init__(self):
        if self.kind not in KINDS:
            raise ValueError(f"Type d'événement inconnu : {self.kind}")
        for name in ("place_kind", "to_kind"):
            if getattr(self, name) not in PLACE_KINDS:
                raise ValueError(f"Type de lieu inconnu : {getattr(self, name)}")
        object.__setattr__(self, "at", utc(self.at))
        recorded = self.at if self.recorded_at is None else utc(self.recorded_at)
        object.__setattr__(self, "recorded_at", recorded)
        object.__setattr__(self, "parcel_id", str(self.parcel_id))
        if self.expected_at is not None:
            object.__setattr__(self, "expected_at", utc(self.expected_at))

    @classmethod
    def from_dict(cls, data: dict) -> Event:
        fields = (
            "parcel_id", "kind", "at", "recorded_at", "place_kind", "place_id", "actor_kind",
            "actor_id", "source", "to_kind", "to_id", "expected_at",
        )
        values = {name: data[name] for name in fields if data.get(name) is not None}
        return cls(**values)

    def sort_key(self) -> tuple:
        return (
            self.at, self.recorded_at, _ORDER[self.kind], self.place_kind, self.place_id,
            self.to_kind, self.to_id, self.source, self.actor_id,
        )


def known_at(events, now: datetime) -> list[Event]:
    """Events the system knew at ``now`` (recorded and occurred), in journey order."""
    now = utc(now)
    return sorted(
        (e for e in events if e.recorded_at <= now and e.at <= now), key=Event.sort_key,
    )
