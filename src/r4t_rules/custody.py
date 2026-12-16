"""Custody-gap alerts, « où est le colis ? » (FR-004, extension).

A parcel between pickup and its final outcome always has a last known holder. Three patterns
reveal a gap in that chain before anyone declares the parcel lost, from the most specific to the
least specific (one alert per parcel, the most specific pattern governs):

- ``handover_unconfirmed``: a handover was opened by its sender and nobody confirmed receipt
  within ``alerts.custody.handover_ack_hours``;
- ``left_on_truck``: the parcel is still on a truck whose tour ended more than
  ``alerts.custody.left_on_truck_grace_minutes`` ago, with no delivery, attempt or return;
- ``silent_transit``: no custody event for more than ``alerts.custody.silent_transit_hours``.

The rule is advisory: it proposes deterministic checks and never declares a parcel lost
(NFR-013). Thresholds are strict ("au-delà de") and ages are computed on UTC instants.
"""

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from . import _format as fmt
from . import codes
from ._checks import check_identifier
from ._record import decision_record, iso, unique
from .calendar import to_local
from .policy import ContractPolicy, default_policy

HIGH, MEDIUM = "high", "medium"
_SEVERITY = {"handover_unconfirmed": HIGH, "left_on_truck": HIGH, "silent_transit": MEDIUM}
_ORDER = {HIGH: 0, MEDIUM: 1}
PROPOSED_DECISION = "contact_last_holder"
HUMAN_DECIDES = (
    "La suite (recherche, réconciliation du parcours ou déclaration de perte) est une décision "
    "humaine : la règle ne déclare jamais un colis perdu (NFR-013)."
)
_COUNTED = {
    "handover_unconfirmed": ("remise non confirmée", "remises non confirmées"),
    "left_on_truck": ("colis resté dans le camion", "colis restés dans le camion"),
    "silent_transit": ("transit muet", "transits muets"),
}


def _check_moment(value, name: str, *, required: bool = False) -> None:
    if value is None:
        if required:
            raise ValueError(f"{name} : date-heure requise.")
        return
    if not isinstance(value, datetime):
        raise TypeError(f"{name} : date-heure attendue.")


@dataclass(frozen=True)
class Handover:
    """An open two-step handover: released by ``sender``, not yet received by ``destination``."""

    sender: str
    destination: str
    opened_at: datetime
    tour: str | None = None

    def __post_init__(self):
        check_identifier(self.sender, "sender", required=True)
        check_identifier(self.destination, "destination", required=True)
        check_identifier(self.tour, "tour")
        _check_moment(self.opened_at, "opened_at", required=True)


@dataclass(frozen=True)
class CustodyParcel:
    """Last known custody facts of a parcel between pickup and its final outcome.

    ``last_event_at`` is the business time of the last custody event (receipt, check, release,
    loading, attempt...). ``tour_ended_at`` is set when the parcel is on a truck whose tour is
    finished; ``outcome_recorded`` tells that a delivery, attempt or return was recorded since
    the loading.
    """

    parcel_id: str
    last_event_at: datetime
    holder: str | None = None
    place: str | None = None
    last_event: str | None = None
    handover: Handover | None = None
    truck: str | None = None
    tour: str | None = None
    tour_ended_at: datetime | None = None
    outcome_recorded: bool = False

    def __post_init__(self):
        check_identifier(self.parcel_id, "parcel_id", required=True)
        for name in ("holder", "place", "truck", "tour"):
            check_identifier(getattr(self, name), name)
        if self.last_event is not None and (
            not isinstance(self.last_event, str) or not self.last_event.strip()
            or len(self.last_event) > 120
        ):
            raise ValueError("last_event : libellé non vide d'au plus 120 caractères attendu.")
        _check_moment(self.last_event_at, "last_event_at", required=True)
        _check_moment(self.tour_ended_at, "tour_ended_at")
        if self.handover is not None and not isinstance(self.handover, Handover):
            raise TypeError("handover : Handover attendu.")
        if not isinstance(self.outcome_recorded, bool):
            raise TypeError("outcome_recorded : booléen attendu.")


@dataclass(frozen=True)
class CustodyAlert:
    parcel_id: str
    pattern: str
    severity: str
    holder: str | None
    place: str | None
    last_event: str | None
    last_event_at: datetime
    since: datetime
    age_seconds: int
    threshold_seconds: int
    actions: tuple[str, ...]
    explanation: str
    details: dict = field(default_factory=dict)

    @property
    def age_hours(self) -> float:
        return round(self.age_seconds / 3600, 2)

    @property
    def requires_human(self) -> bool:
        return True

    def to_dict(self) -> dict:
        return {
            "parcel_id": self.parcel_id,
            "pattern": self.pattern,
            "pattern_label": codes.CUSTODY_PATTERN_LABELS[self.pattern],
            "severity": self.severity,
            "severity_label": codes.CUSTODY_SEVERITY_LABELS[self.severity],
            "holder": self.holder,
            "place": self.place,
            "last_event": self.last_event,
            "last_event_at_utc": iso(self.last_event_at),
            "since_utc": iso(self.since),
            "age_seconds": self.age_seconds,
            "age_hours": self.age_hours,
            "threshold_seconds": self.threshold_seconds,
            **self.details,
            "proposed_decision": PROPOSED_DECISION,
            "actions": list(self.actions),
            "requires_human": self.requires_human,
            "explanation": self.explanation,
        }


@dataclass(frozen=True)
class CustodyReport:
    """Custody gaps at ``as_of``: most severe first, then oldest first."""

    as_of: datetime
    thresholds: dict
    examined: int
    alerts: tuple[CustodyAlert, ...]
    hypotheses: tuple[str, ...]
    explanation: str
    policy: ContractPolicy = field(repr=False, compare=False)

    @property
    def requires_human(self) -> bool:
        return bool(self.alerts)

    def counts(self) -> dict[str, int]:
        found = Counter(alert.pattern for alert in self.alerts)
        return {pattern: found[pattern] for pattern in codes.CUSTODY_PATTERNS}

    def to_record(self) -> dict:
        return decision_record(
            rule="r4t_rules.custody",
            decision_id=None,
            requirements=("FR-004",),
            policy=self.policy,
            inputs={"as_of_utc": iso(self.as_of), "examined": self.examined},
            thresholds=dict(self.thresholds),
            outcome={
                "alerts": [alert.to_dict() for alert in self.alerts],
                "count": len(self.alerts),
                "by_pattern": self.counts(),
            },
            requires_human=self.requires_human,
            explanation=self.explanation,
            contract_refs=(),
            hypotheses=self.hypotheses,
        )


def thresholds(policy: ContractPolicy) -> dict:
    return {
        "handover_ack_hours": policy.handover_ack_hours,
        "left_on_truck_grace_minutes": policy.left_on_truck_grace_minutes,
        "silent_transit_hours": policy.silent_transit_hours,
    }


def custody_gaps(
    parcels: Iterable[CustodyParcel], as_of: datetime, policy: ContractPolicy | None = None,
) -> CustodyReport:
    """FR-004 (extension): custody gaps of parcels between pickup and their final outcome.

    Pure and idempotent: the same facts give the same report, in a stable order. A parcel in an
    open handover is judged only on that handover; a parcel on a finished tour only on the tour
    end (unless an attempt was recorded); any other parcel on its silence.
    """
    policy = policy or default_policy()
    tz = policy.calendar.tz
    now_local, naive = to_local(as_of, tz)
    now = now_local.astimezone(UTC)
    hypotheses = ["HYP-R09", *(["HYP-006"] if naive else [])]
    alerts: list[CustodyAlert] = []
    examined = 0

    def utc(moment):
        local, naive = to_local(moment, tz)
        if naive:
            hypotheses.append("HYP-006")
        return local.astimezone(UTC)

    for parcel in parcels:
        if not isinstance(parcel, CustodyParcel):
            raise TypeError("CustodyParcel attendu.")
        examined += 1
        alert = _assess(parcel, now, utc, policy)
        if alert is not None:
            alerts.append(alert)
    alerts.sort(key=lambda alert: (_ORDER[alert.severity], -alert.age_seconds, alert.parcel_id))
    return CustodyReport(
        as_of=now, thresholds=thresholds(policy), examined=examined, alerts=tuple(alerts),
        hypotheses=unique(hypotheses), explanation=_summary(alerts, examined, now_local, policy),
        policy=policy,
    )


def _assess(parcel: CustodyParcel, now: datetime, utc, policy: ContractPolicy):
    last = utc(parcel.last_event_at)
    if parcel.handover is not None:
        handover = parcel.handover
        since = utc(handover.opened_at)
        limit = timedelta(hours=policy.handover_ack_hours)
        if now - since <= limit:
            return None
        age = int((now - since).total_seconds())
        explanation = (
            f"Remise non confirmée : {handover.sender} l'a cédé à {handover.destination} il y a "
            f"{fmt.duration(age)}, sans réception confirmée au-delà du seuil de "
            f"{policy.handover_ack_hours} heures (FR-004, extension)."
        )
        check = (
            f"Vérifier la réception chez {handover.destination} (manifeste de réception du dépôt "
            "ou chargement du camion), puis faire confirmer ou annuler la remise."
        )
        details = {
            "sender": handover.sender, "destination": handover.destination,
            "tour": handover.tour, "opened_at_utc": iso(since),
        }
        return _alert(parcel, "handover_unconfirmed", last, since, age, limit, check,
                      explanation, details, holder=handover.sender)
    ended = utc(parcel.tour_ended_at) if parcel.tour_ended_at is not None else None
    if parcel.truck and ended is not None and ended <= now and not parcel.outcome_recorded:
        limit = timedelta(minutes=policy.left_on_truck_grace_minutes)
        if now - ended <= limit:
            return None
        age = int((now - ended).total_seconds())
        tour = f"la tournée {parcel.tour}" if parcel.tour else "sa tournée"
        explanation = (
            f"Colis resté dans le camion : {tour} du camion {parcel.truck} est terminée depuis "
            f"{fmt.duration(age)}, sans livraison, tentative ni retour enregistrés depuis le "
            f"chargement (délai de grâce de {policy.left_on_truck_grace_minutes} minutes dépassé, "
            "FR-004, extension)."
        )
        check = (
            f"Faire vérifier le camion {parcel.truck} à son retour au dépôt et rapprocher "
            f"{tour} des livraisons et tentatives saisies."
        )
        details = {"truck": parcel.truck, "tour": parcel.tour, "tour_ended_at_utc": iso(ended)}
        return _alert(parcel, "left_on_truck", last, ended, age, limit, check, explanation,
                      details)
    limit = timedelta(hours=policy.silent_transit_hours)
    if now - last <= limit:
        return None
    age = int((now - last).total_seconds())
    local = last.astimezone(policy.calendar.tz).replace(microsecond=0)
    what = parcel.last_event or "dernier événement"
    holder = parcel.holder or "un détenteur inconnu"
    explanation = (
        f"Transit muet : aucun événement de garde depuis {fmt.duration(age)} ({what} le "
        f"{fmt.day(local.date())} à {fmt.clock(local)}, chez {holder}), "
        f"au-delà du seuil de {policy.silent_transit_hours} heures (FR-004, extension)."
    )
    where = f" {parcel.place}" if parcel.place else ""
    check = (
        f"Vérifier le camion {parcel.truck} et l'avancement de sa tournée." if parcel.truck else
        f"Vérifier le manifeste de réception du dépôt{where} et le camion de la dernière remise."
    )
    return _alert(parcel, "silent_transit", last, last, age, limit, check, explanation, {})


def _alert(parcel, pattern, last, since, age, limit, check, explanation, details, holder=None):
    holder = holder or parcel.holder
    contact = (
        f"Contacter le dernier détenteur connu ({holder}) pour confirmer la présence du colis."
        if holder else
        "Identifier le dernier détenteur à partir du dernier événement enregistré."
    )
    return CustodyAlert(
        parcel_id=parcel.parcel_id, pattern=pattern, severity=_SEVERITY[pattern],
        holder=holder, place=parcel.place, last_event=parcel.last_event, last_event_at=last,
        since=since, age_seconds=age, threshold_seconds=int(limit.total_seconds()),
        actions=(contact, check, HUMAN_DECIDES), explanation=explanation, details=details,
    )


def _summary(alerts, examined, now_local, policy) -> str:
    now_local = now_local.replace(microsecond=0)
    moment = f"le {fmt.day(now_local.date())} à {fmt.clock(now_local)}"
    if not alerts:
        return (
            f"Aucune rupture de garde {moment} "
            f"({fmt.plural(examined, 'colis examiné', 'colis examinés')} ; seuils : remise "
            f"{policy.handover_ack_hours} h, fin de tournée + "
            f"{policy.left_on_truck_grace_minutes} min, transit muet "
            f"{policy.silent_transit_hours} h ; FR-004, extension)."
        )
    found = Counter(alert.pattern for alert in alerts)
    parts = [
        fmt.plural(found[pattern], *_COUNTED[pattern])
        for pattern in codes.CUSTODY_PATTERNS if found[pattern]
    ]
    verb = "présentent" if len(alerts) > 1 else "présente"
    return (
        f"{len(alerts)} colis sur {examined} {verb} une rupture de garde {moment} : "
        f"{', '.join(parts)}. À vérifier par la tour de contrôle, du plus grave au plus ancien ; "
        "aucune perte n'est déclarée automatiquement (FR-004, extension ; NFR-013)."
    )
