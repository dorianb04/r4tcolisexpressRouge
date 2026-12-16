"""FR-004 unpicked-parcel alerts and FR-013 deadline-risk assessment (AC-006, AC-024)."""

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta

from . import _format as fmt
from . import codes
from ._checks import (
    check_count,
    check_identifier,
    check_key_account,
    check_kind,
    check_price,
    check_service_code,
)
from ._record import decision_record, iso, unique
from .calendar import CalendarError, local_day, to_local
from .deadline import DeadlineResult
from .indemnity import ExposureEstimate, estimate_exposure
from .policy import ContractPolicy, default_policy


@dataclass(frozen=True)
class RegisteredParcel:
    """A parcel registered in the parcel system, picked up or not (FR-004)."""

    parcel_id: str
    registered_at: datetime
    picked_up_at: datetime | None = None
    warehouse: str | None = None
    cancelled: bool = False

    def __post_init__(self):
        check_identifier(self.parcel_id, "parcel_id", required=True)
        check_identifier(self.warehouse, "warehouse")
        for name in ("registered_at", "picked_up_at"):
            value = getattr(self, name)
            if value is not None and not isinstance(value, datetime):
                raise TypeError(f"{name} : date-heure attendue.")
        if self.registered_at is None:
            raise ValueError("registered_at : date-heure d'enregistrement requise.")
        if not isinstance(self.cancelled, bool):
            raise TypeError("cancelled : booléen attendu.")


@dataclass(frozen=True)
class UnpickedAlert:
    parcel_id: str
    warehouse: str | None
    registered_at: datetime
    age_seconds: int
    explanation: str

    @property
    def age_hours(self) -> float:
        return round(self.age_seconds / 3600, 2)

    def to_dict(self) -> dict:
        return {
            "parcel_id": self.parcel_id,
            "warehouse": self.warehouse,
            "registered_at_utc": iso(self.registered_at),
            "age_seconds": self.age_seconds,
            "age_hours": self.age_hours,
            "explanation": self.explanation,
        }


@dataclass(frozen=True)
class UnpickedReport:
    """Parcels registered without pickup for strictly more than the threshold, oldest first."""

    as_of: datetime
    threshold_hours: int
    examined: int
    alerts: tuple[UnpickedAlert, ...]
    hypotheses: tuple[str, ...]
    explanation: str
    policy: ContractPolicy = field(repr=False, compare=False)

    @property
    def requires_human(self) -> bool:
        return bool(self.alerts)

    def to_record(self) -> dict:
        return decision_record(
            rule="r4t_rules.unpicked",
            decision_id=None,
            requirements=("FR-004",),
            policy=self.policy,
            inputs={"as_of_utc": iso(self.as_of), "examined": self.examined},
            thresholds={"unpicked_after_hours": self.threshold_hours},
            outcome={
                "alerts": [alert.to_dict() for alert in self.alerts],
                "count": len(self.alerts),
            },
            requires_human=self.requires_human,
            explanation=self.explanation,
            contract_refs=(),
            hypotheses=self.hypotheses,
        )


def unpicked_parcels(
    parcels: Iterable[RegisteredParcel], as_of: datetime, policy: ContractPolicy | None = None,
) -> UnpickedReport:
    """FR-004 / AC-006: alert on parcels still not picked up more than 24 h after registration.

    Exactly 24 h is not "au-delà de 24 heures"; cancelled parcels and parcels picked up at or
    before ``as_of`` are ignored. Ages are computed on UTC instants, hence DST-safe.
    """
    policy = policy or default_policy()
    tz = policy.calendar.tz
    now_local, naive = to_local(as_of, tz)
    now = now_local.astimezone(UTC)
    threshold = timedelta(hours=policy.unpicked_after_hours)
    hypotheses = ["HYP-006"] if naive else []
    alerts = []
    examined = 0
    for parcel in parcels:
        if not isinstance(parcel, RegisteredParcel):
            raise TypeError("RegisteredParcel attendu.")
        examined += 1
        if parcel.cancelled:
            continue
        registered_local, naive = to_local(parcel.registered_at, tz)
        if naive:
            hypotheses.append("HYP-006")
        registered = registered_local.astimezone(UTC)
        if parcel.picked_up_at is not None:
            picked_local, naive = to_local(parcel.picked_up_at, tz)
            if naive:
                hypotheses.append("HYP-006")
            if picked_local.astimezone(UTC) <= now:
                continue
        age = now - registered
        if age > threshold:
            seconds = int(age.total_seconds())
            alerts.append(UnpickedAlert(
                parcel_id=parcel.parcel_id,
                warehouse=parcel.warehouse,
                registered_at=registered,
                age_seconds=seconds,
                explanation=(
                    f"Colis enregistré depuis {fmt.duration(seconds)} sans prise en charge, "
                    f"au-delà du seuil de {policy.unpicked_after_hours} heures : signalé au "
                    "superviseur du dépôt (FR-004)."
                ),
            ))
    alerts.sort(key=lambda alert: (-alert.age_seconds, alert.parcel_id))
    moment = f"le {fmt.day(now_local.date())} à {fmt.clock(now_local)}"
    if alerts:
        several = len(alerts) > 1
        waiting = "attendent leur" if several else "attend sa"
        reported = (
            "signalés au superviseur du dépôt, du plus ancien au plus récent" if several
            else "signalé au superviseur du dépôt"
        )
        explanation = (
            f"{len(alerts)} colis sur {examined} {waiting} prise en charge depuis plus de "
            f"{policy.unpicked_after_hours} heures {moment} : {reported} (FR-004)."
        )
    else:
        explanation = (
            f"Aucun colis n'attend sa prise en charge depuis plus de "
            f"{policy.unpicked_after_hours} heures {moment} "
            f"({fmt.plural(examined, 'colis examiné', 'colis examinés')}, FR-004)."
        )
    return UnpickedReport(
        as_of=now, threshold_hours=policy.unpicked_after_hours, examined=examined,
        alerts=tuple(alerts), hypotheses=unique(hypotheses), explanation=explanation,
        policy=policy,
    )


_PROPOSALS = {
    "at_risk": "replan_priority_and_notify",
    "at_limit": "keep_priority_and_monitor",
    "on_time": "no_action",
    "unknown": "complete_data",
}
_ORDER = {"at_risk": 0, "unknown": 1, "at_limit": 2, "on_time": 3}


@dataclass(frozen=True)
class RiskRequest:
    """Forecast presentation of a parcel against its deadline, with optional exposure facts."""

    parcel_id: str | None = None
    deadline: date | None = None
    forecast: date | datetime | None = None
    service_code: str | None = None
    transport_price_cents: int | None = None
    sender_kind: str | None = None
    recipient_kind: str | None = None
    key_account: bool = False
    client_parcels_last_12_months: int | None = None

    def __post_init__(self):
        check_identifier(self.parcel_id, "parcel_id")
        if self.deadline is not None and (
            not isinstance(self.deadline, date) or isinstance(self.deadline, datetime)
        ):
            raise TypeError("deadline : date calendaire attendue.")
        if self.forecast is not None and not isinstance(self.forecast, date):
            raise TypeError("forecast : date ou date-heure attendue.")
        check_service_code(self.service_code)
        check_price(self.transport_price_cents, "transport_price_cents")
        check_kind(self.sender_kind, "sender_kind")
        check_kind(self.recipient_kind, "recipient_kind")
        check_key_account(self.key_account)
        check_count(self.client_parcels_last_12_months)

    @classmethod
    def from_deadline(
        cls, result: DeadlineResult, forecast: date | datetime | None, **facts,
    ) -> "RiskRequest":
        facts.setdefault("parcel_id", result.request.parcel_id)
        return cls(
            deadline=result.deadline, forecast=forecast, service_code=result.service_code,
            **facts,
        )

    def has_exposure_facts(self) -> bool:
        return self.service_code is not None or self.transport_price_cents is not None


@dataclass(frozen=True)
class RiskResult:
    request: RiskRequest
    status: str
    forecast_on: date | None
    gap_working_days: int | None
    gap_calendar_days: int | None
    proposed_decision: str
    actions: tuple[str, ...]
    exposure: ExposureEstimate | None
    reasons: tuple[str, ...]
    hypotheses: tuple[str, ...]
    explanation: str
    policy: ContractPolicy = field(repr=False, compare=False)

    @property
    def requires_human(self) -> bool:
        """At risk: the replanning needs validation (DEC-005); unknown: data to complete."""
        return self.status in ("at_risk", "unknown")

    def to_record(self) -> dict:
        request = self.request
        return decision_record(
            rule="r4t_rules.deadline_risk",
            decision_id="DEC-001",
            related_decisions=("DEC-005", "DEC-011") if self.status == "at_risk" else (),
            requirements=("FR-013",),
            policy=self.policy,
            inputs={
                "parcel_id": request.parcel_id,
                "deadline": iso(request.deadline),
                "forecast": iso(request.forecast),
                "forecast_on": iso(self.forecast_on),
                "service_code": request.service_code,
                "transport_price_cents": request.transport_price_cents,
                "sender_kind": request.sender_kind,
                "recipient_kind": request.recipient_kind,
                "key_account": request.key_account,
                "client_parcels_last_12_months": request.client_parcels_last_12_months,
            },
            thresholds={
                "timezone": self.policy.calendar.timezone_name,
                "working_weekdays": sorted(self.policy.calendar.working_weekdays),
            },
            outcome={
                "status": self.status,
                "status_label": codes.STATUS_LABELS[self.status],
                "gap_working_days": self.gap_working_days,
                "gap_calendar_days": self.gap_calendar_days,
                "proposed_decision": self.proposed_decision,
                "actions": list(self.actions),
                "exposure": None if self.exposure is None else self.exposure.to_dict(),
                "reasons": list(self.reasons),
            },
            requires_human=self.requires_human,
            explanation=self.explanation,
            contract_refs=(f"{self.policy.label('SLA')} art. 5",),
            hypotheses=self.hypotheses,
        )



def assess_deadline_risk(request: RiskRequest, policy: ContractPolicy | None = None) -> RiskResult:
    """FR-013 / AC-024: compare the forecast presentation with the contractual deadline.

    Status: on_time (before), at_limit (same day), at_risk (after), unknown (missing data). The
    gap is counted in working days of the policy calendar; the proposal is deterministic.
    """
    if not isinstance(request, RiskRequest):
        raise TypeError("RiskRequest attendu.")
    policy = policy or default_policy()
    reasons: list[str] = []
    hypotheses: list[str] = []
    forecast_on = None
    if request.forecast is not None:
        forecast_on, naive = local_day(request.forecast, policy.calendar.tz)
        if naive:
            hypotheses.append("HYP-006")
    deadline = request.deadline
    gap_working = gap_calendar = None
    exposure = None
    if deadline is None or forecast_on is None:
        status = "unknown"
        if deadline is None:
            reasons.append("deadline_not_computable")
            actions = ("Compléter les données du colis pour calculer sa date limite (DEC-001).",)
            explanation = (
                "Date limite non calculable (DEC-001) : risque de dépassement non évaluable."
            )
        else:
            reasons.append("forecast_missing")
            actions = ("Recalculer la date prévisionnelle du colis après l'imprévu (FR-013).",)
            explanation = "Aucune date prévisionnelle : risque de dépassement non évaluable."
    else:
        gap_calendar = (forecast_on - deadline).days
        try:
            gap_working = policy.calendar.working_days_between(deadline, forecast_on)
        except CalendarError:
            reasons.append("calendar_not_covered")
        if gap_calendar > 0:
            status = "at_risk"
        elif gap_calendar == 0:
            status = "at_limit"
        else:
            status = "on_time"
        if status in ("at_risk", "at_limit") and request.has_exposure_facts():
            exposure = estimate_exposure(
                service_code=request.service_code,
                transport_price_cents=request.transport_price_cents,
                sender_kind=request.sender_kind, recipient_kind=request.recipient_kind,
                key_account=request.key_account,
                client_parcels_last_12_months=request.client_parcels_last_12_months,
                policy=policy,
            )
            hypotheses += exposure.hypotheses
        actions, explanation = _assessment(policy, status, deadline, forecast_on,
                                           gap_working, gap_calendar, exposure)
    return RiskResult(
        request=request, status=status, forecast_on=forecast_on,
        gap_working_days=gap_working, gap_calendar_days=gap_calendar,
        proposed_decision=_PROPOSALS[status], actions=actions, exposure=exposure,
        reasons=unique(reasons), hypotheses=unique(hypotheses), explanation=explanation,
        policy=policy,
    )


def _assessment(policy, status, deadline, forecast_on, gap_working, gap_calendar, exposure):
    limit = fmt.day(deadline)
    forecast = fmt.day(forecast_on)
    if status == "at_risk":
        calendar_days = fmt.plural(gap_calendar, "jour calendaire", "jours calendaires")
        if gap_working is None:
            size = f"{calendar_days} (jours ouvrés non calculables : calendrier non couvert)"
        else:
            working = fmt.plural(gap_working, "jour ouvré", "jours ouvrés")
            size = f"{working}, soit {calendar_days}"
        text = (
            f"Date prévisionnelle le {forecast}, après la date limite contractuelle du {limit} : "
            f"à risque de dépassement de {size} (FR-013)."
        )
        actions = [
            "Proposer une replanification prioritaire du colis ; le responsable de la tour de "
            "contrôle valide (DEC-005).",
            "Prévenir le destinataire et l'expéditeur de la nouvelle date prévisionnelle par le "
            "canal simulé (DEC-011).",
        ]
    elif status == "at_limit":
        text = (
            f"Date prévisionnelle le {forecast}, égale à la date limite contractuelle : aucune "
            "marge (FR-013)."
        )
        actions = [
            "Garder le colis en priorité dans sa tournée : tout recul dépasse la date limite.",
        ]
    else:
        margin = (
            "" if gap_working is None
            else f", soit {fmt.plural(-gap_working, 'jour ouvré', 'jours ouvrés')} de marge"
        )
        text = (
            f"Date prévisionnelle le {forecast}, avant la date limite contractuelle du "
            f"{limit}{margin} (FR-013)."
        )
        actions = ["Aucune action requise."]
    if exposure is not None:
        bareme = policy.label("BAREME")
        if exposure.amount_cents is not None:
            text += (
                f" Indemnité exposée si le retard se confirme, hors exclusion : "
                f"{fmt.euros(exposure.amount_cents)} ({codes.PROFILE_LABELS[exposure.profile]}, "
                f"{exposure.rate_percent} % du prix, {bareme} art. 3 et 4)."
            )
        else:
            text += f" Indemnité exposée non estimable : {_unestimable(exposure)}."
    return tuple(actions), text


def _unestimable(exposure: ExposureEstimate) -> str:
    causes = []
    if exposure.missing:
        causes.append(f"données manquantes ({fmt.fields(exposure.missing)})")
    if "flow_not_covered" in exposure.reasons:
        causes.append("flux non couvert par le barème")
    if "tariff_grid_unconfigured" in exposure.reasons:
        causes.append("grille tarifaire non configurée")
    if "tariff_code_not_in_grid" in exposure.reasons:
        causes.append("catégorie absente de la grille tarifaire")
    return " ; ".join(causes) or "profil ou prix non déterminé"


def assess_deadline_risks(
    requests: Iterable[RiskRequest], policy: ContractPolicy | None = None,
) -> tuple[RiskResult, ...]:
    """Assess many parcels; at risk first (largest gap first), then unknown, at limit, on time."""
    policy = policy or default_policy()
    results = [assess_deadline_risk(request, policy) for request in requests]
    return tuple(sorted(results, key=lambda result: (
        _ORDER[result.status],
        -(result.gap_calendar_days or 0),
        result.request.parcel_id or "",
    )))
