"""Adapters from the parcel demonstrator to notification inputs (read-only contract).

Shapes come from ``src/parcel_core/database.py`` (``ParcelEvent``, ``Outbox``),
``src/operations/main.py`` (``fail`` and ``deliver`` commands), ``src/mobility/main.py``
(``route.approved``), ``src/tracking/main.py`` (``describe``) and the legacy
``dbo.Colis``/``dbo.Expediteurs``/``dbo.HistoriqueColis`` columns. Nothing here imports
those packages: the caller passes plain dictionaries. The driver identity (``actor``), the
truck, the tour and any coordinate are never read into a notification input (NFR-007).
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date, datetime

from .events import (
    AttemptResult,
    EtaChange,
    ForecastChange,
    Outcome,
    outcome_from_legacy_comment,
    parse_outcome,
)
from .paristime import as_utc
from .policy import default_policy
from .recipients import Party

ATTEMPT_ACTIONS = ("fail", "deliver")
ETA_SIGNALS = ("delay.created", "delay.reopened", "delay.resolved")
# Exact label emitted by tracking.describe for a position younger than two minutes.
FRESH_ETA_STATUS = "Estimation actualisée"


@dataclass(frozen=True)
class OutboxRoute:
    """What the Outbox worker should load and which planner to call."""

    handler: str
    parcel_id: str | None
    reference: str | None


def route_outbox_item(kind: str, payload) -> OutboxRoute | None:
    """Route an ``r4t_outbox`` row; positions, recalls and telemetry are not triggers here."""
    if not isinstance(payload, Mapping):
        return None
    if kind == "parcel.changed" and payload.get("action") in ATTEMPT_ACTIONS:
        return OutboxRoute("attempt", payload.get("parcel_id"), payload.get("event_id"))
    if kind == "route.approved":
        return OutboxRoute("replanning", None, payload.get("proposal"))
    if kind in ETA_SIGNALS:
        return OutboxRoute("eta_check", payload.get("parcel_id"), None)
    return None


def attempt_from_parcel_event(event: Mapping, *, policy=None,
                              warehouse: str | None = None) -> AttemptResult | None:
    """``ParcelEvent`` row of a ``fail``/``deliver`` command; other actions give None.

    The structured reason is the command ``note`` ("Absent", "Accès impossible"...); an
    unknown reason raises ``UnknownOutcome`` rather than being guessed.
    """
    policy = policy or default_policy()
    action = event.get("action")
    if action not in ATTEMPT_ACTIONS:
        return None
    data = event.get("data") or {}
    if not isinstance(data, Mapping):
        raise TypeError("ParcelEvent data must be an object")
    outcome = (
        Outcome.DELIVERED if action == "deliver" else parse_outcome(data.get("note"), policy)
    )
    return AttemptResult(
        parcel_id=event["parcel_id"],
        event_id=str(event["id"]),
        outcome=outcome,
        occurred_at=as_utc(event["occurred_at"], "occurred_at"),
        warehouse=warehouse,
    )


def attempt_from_history_row(row: Mapping, *, policy=None,
                             warehouse: str | None = None) -> AttemptResult | None:
    """Legacy ``dbo.HistoriqueColis`` row (``Id``, ``ColisId``, ``C28`` date, ``C29`` comment).

    Only versioned comment prefixes are recognised; any other comment returns None.
    """
    policy = policy or default_policy()
    outcome = outcome_from_legacy_comment(row.get("C29"), policy)
    if outcome is None:
        return None
    return AttemptResult(
        parcel_id=str(row["ColisId"]),
        event_id=f"historique-{row['Id']}",
        outcome=outcome,
        occurred_at=as_utc(row["C28"], "C28"),
        warehouse=warehouse,
    )


def _calendar_date(value) -> date | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        raise TypeError("A calendar date is expected, not a datetime")
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        return date.fromisoformat(value)
    raise TypeError("A calendar date is expected")


def forecast_changes_from_route_approved(
    payload: Mapping, affected: Iterable[Mapping], *, occurred_at,
    incident_id: str | None = None, reason: str = "replanification",
) -> tuple[ForecastChange, ...]:
    """``route.approved`` payload (``tour``, ``proposal``, ``actor``) plus the parcels whose
    forecast date was recomputed (FR-013): ``parcel_id``, ``previous_date``, ``new_date``.

    The approving supervisor (``actor``) is kept as the validator of the replanning
    decision, never as message content.
    """
    proposal = payload["proposal"]
    changes = []
    for item in affected:
        changes.append(ForecastChange(
            parcel_id=item["parcel_id"],
            event_id=f"route-approved-{proposal}",
            new_date=_calendar_date(item["new_date"]),
            previous_date=_calendar_date(item.get("previous_date")),
            occurred_at=as_utc(occurred_at, "occurred_at"),
            reason=reason,
            incident_id=incident_id,
            decision_ref=proposal,
            validated_by=payload.get("actor"),
        ))
    return tuple(changes)


def eta_change_from_tracking(view: Mapping, *, observed_at, last_notified_eta=None,
                             fresh: bool | None = None) -> EtaChange | None:
    """``tracking.describe`` view (``id``, ``eta``, ``eta_status``, ``reference_eta``).

    The reference is the last time already given to the recipient when known, otherwise the
    reference slot. The trigger identifier is per minute of the new estimate, so the same
    estimate is never notified twice.
    """
    if not view.get("eta"):
        return None
    new_eta = as_utc(view["eta"], "eta")
    reference = last_notified_eta if last_notified_eta is not None else view.get("reference_eta")
    parcel_id = view["id"]
    return EtaChange(
        parcel_id=parcel_id,
        event_id=f"eta-{parcel_id}-{new_eta:%Y%m%dT%H%MZ}",
        new_eta=new_eta,
        reference_eta=as_utc(reference, "reference_eta") if reference else None,
        occurred_at=as_utc(observed_at, "observed_at"),
        fresh=view.get("eta_status") == FRESH_ETA_STATUS if fresh is None else fresh,
    )


def parties_from_legacy(parcel_row: Mapping,
                        sender_row: Mapping | None = None) -> tuple[Party, Party | None]:
    """Contacts from ``dbo.Colis`` (``C14`` e-mail, ``C13`` phone) and ``dbo.Expediteurs``
    (``C06`` e-mail, ``C05`` phone). Names are deliberately not read (data minimisation).
    """
    recipient = Party("recipient", email=parcel_row.get("C14"), phone=parcel_row.get("C13"))
    sender = None
    if sender_row is not None:
        sender = Party("sender", email=sender_row.get("C06"), phone=sender_row.get("C05"))
    return recipient, sender


def working_day_candidates(after: date, count: int, policy=None) -> tuple[date, ...]:
    """The ``count`` working days strictly after ``after``, to pass as ``candidate_dates``.

    The calendar is the one of the contract rules engine: ``policy`` is an ``r4t_rules``
    policy, ``r4t_rules.default_policy()`` by default (imported lazily). Its versioned list
    of French public holidays stays the single source (NFR-009); a year it does not cover
    raises ``CalendarNotCovered`` instead of guessing a working day.
    """
    if isinstance(after, datetime) or not isinstance(after, date):
        raise TypeError("A calendar date is expected, not a datetime")
    if isinstance(count, bool) or not isinstance(count, int) or count < 0:
        raise ValueError("count must be a non-negative integer")
    if policy is None:
        from r4t_rules import default_policy as contract_policy

        policy = contract_policy()
    days, current = [], after
    for _ in range(count):
        current = policy.calendar.next_working_day(current)
        days.append(current)
    return tuple(days)
