"""Read-only adapters: legacy tracking history and the demonstrator's ``parcel_core`` rows."""

from __future__ import annotations

from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from .events import Event

PARIS = ZoneInfo("Europe/Paris")
LEGACY_SOURCE = "historique"
LEGACY_TERMINAL = {
    "Livre": ("delivered", "recipient"),
    "Retourne": ("returned", "sender"),
    "Annule": ("cancelled", "sender"),
    "Perdu": ("declared_lost", "unknown"),
}


def paris_to_utc(text: str) -> datetime:
    """HYP-B01: legacy timestamps are naive Paris local time (as HYP-006 for the custody replay)."""
    return datetime.fromisoformat(text).replace(tzinfo=PARIS).astimezone(UTC)


def read_psv(path: str | Path) -> list[dict]:
    """Rows of a ``|``-separated extraction whose second line is a dashes separator."""
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    header = lines[0].split("|")
    rows = []
    for line in lines[1:]:
        cells = line.split("|")
        if len(cells) != len(header) or set(line) <= {"-", "|"}:
            continue
        rows.append({name: (None if value == "NULL" else value) for name, value in
                     zip(header, cells, strict=True)})
    return rows


def legacy_events(rows) -> dict[str, list[Event]]:
    """Generic events per parcel from ``colis_id|etat|horodatage|entrepot_id|camion_id|…``.

    HYP-B02: an event dated before the parcel's registration is an entry error and is ignored.
    ``EnTransit`` after a delivery round means the parcel came back (``unloaded``).
    """
    by_parcel = defaultdict(list)
    for row in rows:
        by_parcel[row["colis_id"]].append(row)
    out = {}
    for parcel_id, items in by_parcel.items():
        items.sort(key=lambda r: r["horodatage"])
        registered = next((r["horodatage"] for r in items if r["etat"] == "Enregistre"), None)
        events, previous = [], None
        for row in items:
            if registered is not None and row["horodatage"] < registered:
                continue
            state, at = row["etat"], paris_to_utc(row["horodatage"])
            depot, truck = row.get("entrepot_id"), row.get("camion_id")
            if state == "Enregistre":
                event = Event(parcel_id, "registered", at, place_kind="sender",
                              source=LEGACY_SOURCE)
            elif state == "EnTransit":
                kind = "unloaded" if previous == "EnLivraison" else "picked_up"
                event = Event(parcel_id, kind, at, place_kind="depot" if depot else "unknown",
                              place_id=depot or "", source=LEGACY_SOURCE)
            elif state == "EnLivraison":
                event = Event(parcel_id, "out_for_delivery", at,
                              place_kind="vehicle" if truck else "unknown",
                              place_id=truck or "", source=LEGACY_SOURCE)
            elif state in LEGACY_TERMINAL:
                kind, place = LEGACY_TERMINAL[state]
                event = Event(parcel_id, kind, at, place_kind=place, source=LEGACY_SOURCE)
            else:
                continue
            events.append(event)
            previous = state
        out[parcel_id] = events
    return out


def _naive_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def parcel_core_events(parcel, events, positions=()) -> list[Event]:
    """Generic events from ``parcel_core`` ``Parcel``/``ParcelEvent``/``Position`` rows.

    Duck-typed (no database import). Database datetimes are naive UTC. Personal subjects of
    ``ParcelEvent.actor`` are not carried over (CON-012): only the action is kept as source.
    """
    out = []
    depot = getattr(parcel, "warehouse", "") or ""
    truck = ""
    for row in sorted(events, key=lambda e: (e.occurred_at, e.recorded_at or e.occurred_at)):
        data = row.data or {}
        at, recorded = _naive_utc(row.occurred_at), _naive_utc(row.recorded_at or row.occurred_at)
        base = {"parcel_id": parcel.id, "at": at, "recorded_at": recorded,
                "source": f"parcel_core:{row.action}"}
        action = row.action
        if action in ("legacy-import", "demo-created"):
            out.append(Event(kind="registered", place_kind="sender", **base))
        elif action == "receive":
            depot = data.get("_receipt_warehouse") or depot
            out.append(Event(kind="transfer_received", place_kind="depot", place_id=depot, **base))
        elif action == "inspect":
            out.append(Event(kind="scan", place_kind="depot", place_id=depot, **base))
        elif action == "release":
            to_kind = "vehicle" if data.get("tour") else "depot"
            out.append(Event(kind="transfer_released", to_kind=to_kind,
                             to_id=data.get("destination", ""), **base))
        elif action == "load":
            truck = data.get("truck", "")
            out.append(Event(kind="out_for_delivery", place_kind="vehicle", place_id=truck,
                             **base))
        elif action == "fail":
            out.append(Event(kind="delivery_attempt", place_kind="vehicle", place_id=truck,
                             **base))
        elif action == "deliver":
            out.append(Event(kind="delivered", place_kind="recipient", **base))
        elif action == "return":
            out.append(Event(kind="returned", place_kind="depot",
                             place_id=data.get("destination", ""), **base))
    for position in positions:
        at = _naive_utc(position.occurred_at)
        out.append(Event(parcel.id, "position", at, place_kind="vehicle",
                         place_id=position.truck, source="parcel_core:position"))
    return sorted(out, key=Event.sort_key)


def position_eta(position) -> dict | None:
    """Point ETA of the latest ``Position`` as a one-quantile distribution (median)."""
    if position is None or getattr(position, "eta", None) is None:
        return None
    return {0.5: _naive_utc(position.eta)}
