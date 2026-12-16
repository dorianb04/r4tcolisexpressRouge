"""Triggering events, validated at the boundary (identifiers, aware datetimes, outcomes)."""

import re
from dataclasses import dataclass
from datetime import date, datetime
from enum import StrEnum

from .paristime import require_aware
from .templates import fold

_IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,159}")
_REASON = re.compile(r"[a-z_]{1,40}")


class Outcome(StrEnum):
    """FR-007 structured attempt results; values are the policy codes."""

    DELIVERED = "livre"
    ABSENT = "absent"
    REFUSED = "refus"
    ACCESS_IMPOSSIBLE = "acces_impossible"
    WRONG_ADDRESS = "adresse_incorrecte"
    DAMAGED = "colis_endommage"
    OTHER = "autre"


class UnknownOutcome(ValueError):
    """An attempt result that no versioned label recognises: never guessed, human review."""


def identifier(value, name: str) -> str:
    if not isinstance(value, str) or not _IDENTIFIER.fullmatch(value):
        raise ValueError(f"{name} is not a supported identifier")
    return value


def _optional_identifier(value, name: str) -> str | None:
    return None if value is None else identifier(value, name)


def _calendar_date(value, name: str) -> date:
    if isinstance(value, datetime) or not isinstance(value, date):
        raise TypeError(f"{name} must be a calendar date")
    return value


def parse_outcome(value, policy) -> Outcome:
    """Map a structured label ("Absent", "Accès impossible") or a code to an outcome."""
    if isinstance(value, Outcome):
        return value
    if not isinstance(value, str) or not value.strip():
        raise UnknownOutcome("Résultat de tentative absent ou illisible")
    folded = " ".join(fold(value).split())
    for code, rule in policy.outcomes.items():
        if folded == code or any(folded == fold(label) for label in rule.structured_labels):
            return Outcome(code)
    raise UnknownOutcome("Résultat de tentative non reconnu : examen humain requis")


def outcome_from_legacy_comment(comment, policy) -> Outcome | None:
    """Historical free-text comments, e.g. "Destinataire absent : nouvelle presentation...".

    Only a versioned prefix followed by the end, a space or a colon matches; anything else
    returns None and stays with a human (DEC-008: in doubt, a human decides).
    """
    if not isinstance(comment, str):
        return None
    folded = " ".join(fold(comment).split())
    for code, rule in policy.outcomes.items():
        for prefix in rule.legacy_prefixes:
            start = fold(prefix)
            if folded == start or folded.startswith((start + " ", start + ":")):
                return Outcome(code)
    return None


@dataclass(frozen=True)
class ForecastChange:
    """The forecast presentation date of a parcel changed (FR-013 output, FR-016 input)."""

    parcel_id: str
    event_id: str
    new_date: date
    previous_date: date | None
    occurred_at: datetime
    reason: str = "replanification"
    incident_id: str | None = None
    decision_ref: str | None = None
    validated_by: str | None = None

    def __post_init__(self):
        identifier(self.parcel_id, "parcel_id")
        identifier(self.event_id, "event_id")
        _calendar_date(self.new_date, "new_date")
        if self.previous_date is not None:
            _calendar_date(self.previous_date, "previous_date")
        object.__setattr__(self, "occurred_at", require_aware(self.occurred_at, "occurred_at"))
        if not isinstance(self.reason, str) or not _REASON.fullmatch(self.reason):
            raise ValueError("reason must be a controlled vocabulary code")
        _optional_identifier(self.incident_id, "incident_id")
        _optional_identifier(self.decision_ref, "decision_ref")
        if self.validated_by is not None and (
            not isinstance(self.validated_by, str) or not 0 < len(self.validated_by) <= 120
        ):
            raise ValueError("validated_by must be a non-empty identity")


@dataclass(frozen=True)
class EtaChange:
    """A recomputed estimated arrival time (DEC-013 output, FR-027 input)."""

    parcel_id: str
    event_id: str
    new_eta: datetime
    reference_eta: datetime | None
    occurred_at: datetime
    fresh: bool = True

    def __post_init__(self):
        identifier(self.parcel_id, "parcel_id")
        identifier(self.event_id, "event_id")
        object.__setattr__(self, "new_eta", require_aware(self.new_eta, "new_eta"))
        if self.reference_eta is not None:
            object.__setattr__(
                self, "reference_eta", require_aware(self.reference_eta, "reference_eta")
            )
        object.__setattr__(self, "occurred_at", require_aware(self.occurred_at, "occurred_at"))
        if not isinstance(self.fresh, bool):
            raise TypeError("fresh must be a boolean")


@dataclass(frozen=True)
class AttemptResult:
    """A validated delivery attempt with its structured result (FR-007)."""

    parcel_id: str
    event_id: str
    outcome: Outcome
    occurred_at: datetime
    warehouse: str | None = None

    def __post_init__(self):
        identifier(self.parcel_id, "parcel_id")
        identifier(self.event_id, "event_id")
        if not isinstance(self.outcome, Outcome):
            raise TypeError("outcome must be an Outcome; use parse_outcome for labels")
        object.__setattr__(self, "occurred_at", require_aware(self.occurred_at, "occurred_at"))
        if self.warehouse is not None and (
            not isinstance(self.warehouse, str) or not 0 < len(self.warehouse) <= 120
        ):
            raise ValueError("warehouse must be a non-empty name")
