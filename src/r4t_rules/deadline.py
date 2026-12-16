"""DEC-001: contractual deadline of a parcel (SLA v1.0, articles 2 to 6)."""

import math
import re
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from . import _format as fmt
from . import codes
from ._checks import check_identifier
from ._record import decision_record, iso, unique
from .calendar import CalendarError, CalendarUnconfigured, WorkingCalendar, local_day, to_local
from .policy import ContractPolicy, default_policy

_COUNTRY = re.compile(r"[A-Za-z]{2}")
_MAX_SUSPENSION_DAYS = 366
_DIMENSIONS = ("length_cm", "width_cm", "height_cm")


def _finite(value, name: str, *, maximum: float, positive: bool = False) -> None:
    if isinstance(value, bool) or not isinstance(value, int | float) or not math.isfinite(value):
        raise ValueError(f"{name} : nombre fini attendu.")
    if value < 0 or value > maximum or (positive and value == 0):
        raise ValueError(f"{name} : valeur hors des limites admises.")


@dataclass(frozen=True)
class Dimensions:
    """Length, width and height in centimetres, packaging included (art. 2, HYP-008)."""

    length_cm: float
    width_cm: float
    height_cm: float

    def __post_init__(self):
        for name in _DIMENSIONS:
            _finite(getattr(self, name), name, maximum=10_000, positive=True)

    @property
    def cumulative_cm(self) -> Decimal:
        """L + l + h, computed exactly on the decimal values supplied."""
        return sum((Decimal(str(getattr(self, name))) for name in _DIMENSIONS), Decimal(0))

    def to_dict(self) -> dict:
        return {name: getattr(self, name) for name in _DIMENSIONS}


@dataclass(frozen=True)
class Suspension:
    """An article 6 event with known bounds (inclusive local dates)."""

    reason: str
    start: date | datetime
    end: date | datetime

    def __post_init__(self):
        if self.reason not in codes.EXCLUSION_REASONS:
            raise ValueError(f"Motif de suspension inconnu : {self.reason!r} (SLA, art. 6).")
        for name in ("start", "end"):
            if not isinstance(getattr(self, name), date):
                raise TypeError(f"Suspension.{name} : date ou date-heure attendue.")


@dataclass(frozen=True)
class DeadlineRequest:
    """Facts of DEC-001; a missing fact is None and yields 'date limite non calculable'."""

    pickup_at: datetime | None = None
    measured: Dimensions | None = None
    declared: Dimensions | None = None
    distance_km: float | None = None
    pickup_country: str | None = None
    delivery_country: str | None = None
    suspensions: tuple[Suspension, ...] = ()
    parcel_id: str | None = None

    def __post_init__(self):
        if self.pickup_at is not None and not isinstance(self.pickup_at, datetime):
            raise TypeError("pickup_at : date-heure attendue (règle des 17 h 00, art. 5).")
        for name in ("measured", "declared"):
            value = getattr(self, name)
            if value is not None and not isinstance(value, Dimensions):
                raise TypeError(f"{name} : objet Dimensions attendu.")
        if self.distance_km is not None:
            _finite(self.distance_km, "distance_km", maximum=40_000)
        for name in ("pickup_country", "delivery_country"):
            value = getattr(self, name)
            if value is not None:
                if not isinstance(value, str) or not _COUNTRY.fullmatch(value.strip()):
                    raise ValueError(f"{name} : code pays ISO 3166-1 alpha-2 attendu.")
                object.__setattr__(self, name, value.strip().upper())
        suspensions = tuple(self.suspensions)
        if len(suspensions) > 20 or any(not isinstance(item, Suspension) for item in suspensions):
            raise ValueError("suspensions : au plus 20 objets Suspension attendus.")
        object.__setattr__(self, "suspensions", suspensions)
        check_identifier(self.parcel_id, "parcel_id")


@dataclass(frozen=True)
class DeadlineResult:
    """Outcome of DEC-001 with everything needed to explain and journal it."""

    request: DeadlineRequest
    status: str
    category: str | None
    route: str | None
    service_code: str | None
    cumulative_cm: Decimal | None
    dimension_source: str | None
    declared_category: str | None
    working_days: int | None
    pickup_local: datetime | None
    naive_pickup: bool
    after_cutoff: bool | None
    deemed_pickup_date: date | None
    base_deadline: date | None
    deadline: date | None
    suspended_working_days: int
    missing: tuple[str, ...]
    reasons: tuple[str, ...]
    hypotheses: tuple[str, ...]
    explanation: str
    policy: ContractPolicy = field(repr=False, compare=False)

    @property
    def computed(self) -> bool:
        return self.status == "computed"

    @property
    def requires_human(self) -> bool:
        """'Non calculable' is signalled so that a person completes the dossier (DEC-001)."""
        return self.status == "not_computable"

    @property
    def requalified(self) -> bool:
        return self.dimension_source == "measured" and self.declared_category not in (
            None, self.category,
        )

    @property
    def provisional(self) -> bool:
        return self.dimension_source == "declared"

    @property
    def pickup_at_utc(self) -> datetime | None:
        return None if self.pickup_local is None else self.pickup_local.astimezone(UTC)

    def to_record(self) -> dict:
        policy, request = self.policy, self.request
        sla = policy.label("SLA")
        refs = [f"{sla} art. {article}" for article in (2, 3, 4, 5)]
        if request.suspensions:
            refs.append(f"{sla} art. 6")
        return decision_record(
            rule="r4t_rules.deadline",
            decision_id="DEC-001",
            requirements=("FR-002", "FR-003"),
            policy=policy,
            inputs={
                "parcel_id": request.parcel_id,
                "pickup_at_utc": iso(self.pickup_at_utc),
                "pickup_at_local": iso(self.pickup_local),
                "pickup_at_naive": self.naive_pickup,
                "measured": request.measured.to_dict() if request.measured else None,
                "declared": request.declared.to_dict() if request.declared else None,
                "distance_km": request.distance_km,
                "pickup_country": request.pickup_country,
                "delivery_country": request.delivery_country,
                "suspensions": [
                    {"reason": item.reason, "start": iso(item.start), "end": iso(item.end)}
                    for item in request.suspensions
                ],
            },
            thresholds={
                "small_parcel_max_cumulative_cm": policy.small_parcel_max_cm,
                "long_distance_min_km": policy.long_distance_min_km,
                "pickup_cutoff_local_time": policy.pickup_cutoff.isoformat(),
                "timezone": policy.calendar.timezone_name,
                "working_weekdays": sorted(policy.calendar.working_weekdays),
                "working_days": self.working_days,
            },
            outcome={
                "status": self.status,
                "status_label": codes.STATUS_LABELS[self.status],
                "category": self.category,
                "route": self.route,
                "service_code": self.service_code,
                "cumulative_cm": None if self.cumulative_cm is None else float(self.cumulative_cm),
                "dimension_source": self.dimension_source,
                "declared_category": self.declared_category,
                "requalified": self.requalified,
                "provisional": self.provisional,
                "after_cutoff": self.after_cutoff,
                "deemed_pickup_date": iso(self.deemed_pickup_date),
                "base_deadline": iso(self.base_deadline),
                "deadline": iso(self.deadline),
                "suspended_working_days": self.suspended_working_days,
                "missing": list(self.missing),
                "reasons": list(self.reasons),
            },
            requires_human=self.requires_human,
            explanation=self.explanation,
            contract_refs=refs,
            hypotheses=self.hypotheses,
        )


def categorize(dimensions: Dimensions, policy: ContractPolicy | None = None) -> str:
    """Art. 2: small parcel when L + l + h <= 100 cm (exactly 100 cm is small), else big."""
    policy = policy or default_policy()
    if dimensions.cumulative_cm <= policy.small_parcel_max_cm:
        return codes.SMALL
    return codes.BIG


def _suspended_days(suspensions, tz) -> tuple[frozenset[date], bool]:
    covered: set[date] = set()
    naive = False
    for item in suspensions:
        start, naive_start = local_day(item.start, tz)
        end, naive_end = local_day(item.end, tz)
        naive = naive or naive_start or naive_end
        if end < start:
            raise ValueError("Suspension : la fin précède le début.")
        if (end - start).days >= _MAX_SUSPENSION_DAYS:
            raise ValueError("Suspension : au plus 366 jours.")
        covered.update(start + timedelta(days=offset) for offset in range((end - start).days + 1))
    return frozenset(covered), naive


def _zone(policy: ContractPolicy) -> str:
    name = policy.calendar.timezone_name
    return "heure de Paris" if name == "Europe/Paris" else f"fuseau {name}"


def _cutoff(policy: ContractPolicy) -> str:
    cutoff = policy.pickup_cutoff
    text = f"{cutoff.hour} h {cutoff.minute:02d}"
    return f"{text} {cutoff.second:02d} s" if cutoff.second else text


def _working_days_text(calendar: WorkingCalendar) -> str:
    if calendar.working_weekdays == frozenset({1, 2, 3, 4, 5}):
        return "du lundi au vendredi, hors jours fériés"
    return "selon les jours ouvrés du calendrier de la politique, hors jours fériés"



def _explain(policy, request, values) -> str:
    sla = policy.label("SLA")
    parts = []
    category, cumulative = values["category"], values["cumulative"]
    if category is not None:
        limit = policy.small_parcel_max_cm
        size = fmt.number(cumulative, "cm")
        origin = "mesurée" if values["source"] == "measured" else "déclarée"
        if category == codes.SMALL:
            text = f"Petit colis : dimension cumulée {origin} de {size}, au plus {limit} cm"
        else:
            text = (
                f"Gros colis : dimension cumulée {origin} de {size}, "
                f"strictement supérieure à {limit} cm"
            )
        if values["source"] == "measured":
            declared = values["declared_category"]
            if declared not in (None, category):
                declared_size = fmt.number(request.declared.cumulative_cm, "cm")
                text += (
                    " ; les dimensions mesurées font foi sur les dimensions déclarées, soit "
                    f"{declared_size} et un {codes.CATEGORY_LABELS[declared]}"
                )
        else:
            text += (
                ", faute de mesure : catégorie provisoire, à confirmer par la mesure à la prise "
                "en charge"
            )
        parts.append(f"{text} ({sla}, art. 2 et 4).")
    days = values["working_days"]
    if days is not None:
        route, code = values["route"], values["service_code"]
        delay = f"délai maximal de {fmt.plural(days, 'jour ouvré', 'jours ouvrés')}"
        if category == codes.BIG:
            text = f"Pour un gros colis, {delay}, quels que soient la distance et le pays (art. 3)."
            if code is None:
                text += " Pays non renseignés : catégorie tarifaire non déterminée."
            parts.append(text)
        elif route == codes.INTERNATIONAL:
            parts.append(
                f"Envoi international ({request.pickup_country} vers {request.delivery_country}), "
                f"quelle que soit la distance : {delay} (art. 3 et 4)."
            )
        elif route == codes.NATIONAL and request.distance_km is not None:
            distance = fmt.number(request.distance_km, "km")
            threshold = policy.long_distance_min_km
            band = (
                f"soit {threshold} km ou plus" if values["band"] == "ge"
                else f"moins de {threshold} km"
            )
            parts.append(
                f"Envoi national de {distance} (distance routière), {band} : {delay} (art. 3)."
            )
        else:
            parts.append(f"{delay[0].upper()}{delay[1:]} (art. 3).")
    local = values["pickup_local"]
    if local is not None:
        moment = f"le {fmt.day(local.date())} à {fmt.clock(local)} ({_zone(policy)})"
        cutoff = _cutoff(policy)
        deemed = values["deemed"]
        if values["after_cutoff"]:
            if deemed is not None:
                parts.append(
                    f"Remise {moment}, après {cutoff} : prise en charge réputée faite le "
                    f"{fmt.day(deemed)}, jour ouvré suivant (art. 5)."
                )
            else:
                parts.append(f"Remise {moment}, après {cutoff} (art. 5).")
        elif "HYP-R01" in values["hypotheses"]:
            parts.append(
                f"Prise en charge {moment}, jour non ouvré, au plus tard à {cutoff} : "
                "datée de ce jour (art. 5, HYP-R01)."
            )
        else:
            text = f"Prise en charge {moment}, au plus tard à {cutoff} : datée du jour même"
            if "HYP-007" in values["hypotheses"]:
                text += (
                    f" (art. 5) ; une remise à {cutoff} précises n'est pas « après {cutoff} » "
                    "(HYP-007)."
                )
            else:
                text += " (art. 5)."
            parts.append(text)
        if values["naive"]:
            parts.append(f"Heure fournie sans fuseau, lue comme {_zone(policy)} (HYP-006).")
    deadline = values["deadline"]
    if deadline is not None:
        parts.append(
            "Le délai court à compter du jour suivant la prise en charge, en jours ouvrés "
            f"({_working_days_text(policy.calendar)}) : date limite de présentation le "
            f"{fmt.day(deadline)}, même si le destinataire est absent (art. 5)."
        )
        if values["suspended"]:
            labels = ", ".join(
                codes.EXCLUSION_LABELS[reason]
                for reason in unique(item.reason for item in request.suspensions)
            )
            neutralised = fmt.plural(
                values["suspended"], "jour ouvré neutralisé", "jours ouvrés neutralisés",
            )
            parts.append(
                f"Suspension de l'article 6 ({labels}) : {neutralised} ; sans suspension, la date "
                f"limite aurait été le {fmt.day(values['base'])} (HYP-R02)."
            )
        elif request.suspensions:
            parts.append("Suspension déclarée sans effet sur la fenêtre du délai (art. 6).")
        return fmt.sentence(parts)
    if values["missing"]:
        parts.append(
            f"Date limite non calculable (DEC-001) : données manquantes : "
            f"{fmt.fields(values['missing'])}. Le colis est signalé pour compléter son dossier ; "
            "aucune valeur n'est supposée."
        )
    if values["calendar_error"] is not None:
        message = str(values["calendar_error"])
        parts.append(f"Date limite non calculable (DEC-001) : {message[0].lower()}{message[1:]}")
    return fmt.sentence(parts)


def compute_deadline(
    request: DeadlineRequest, policy: ContractPolicy | None = None,
) -> DeadlineResult:
    """DEC-001: last day of presentation (SLA v1.0, art. 2 to 6), or 'date limite non calculable'.

    Measured dimensions prevail over declared ones (art. 4, AC-021); declared dimensions are only
    a flagged fallback. A pickup strictly after the cutoff is deemed made on the next working day.
    """
    if not isinstance(request, DeadlineRequest):
        raise TypeError("DeadlineRequest attendu.")
    policy = policy or default_policy()
    calendar = policy.calendar
    missing: list[str] = []
    reasons: list[str] = []
    hypotheses: list[str] = []

    if request.measured is not None:
        dims, source = request.measured, "measured"
    elif request.declared is not None:
        dims, source = request.declared, "declared"
        reasons.append("declared_dimensions_only")
    else:
        dims, source = None, None
    category = cumulative = declared_category = None
    if dims is None:
        missing.append("dimensions")
    else:
        hypotheses.append("HYP-008")
        cumulative = dims.cumulative_cm
        category = categorize(dims, policy)
    if request.declared is not None:
        declared_category = categorize(request.declared, policy)
        if source == "measured" and declared_category != category:
            reasons.append("requalified_by_measurement")

    route = None
    if request.pickup_country and request.delivery_country:
        same = request.pickup_country == request.delivery_country
        route = codes.NATIONAL if same else codes.INTERNATIONAL
    band = None
    if request.distance_km is not None:
        long_distance = Decimal(str(request.distance_km)) >= policy.long_distance_min_km
        band = "ge" if long_distance else "lt"
    candidates = [
        code for code, (kind, way, span) in codes.SERVICE_FACTS.items()
        if category in (None, kind) and route in (None, way)
        and (span is None or band in (None, span))
    ]
    days = {policy.deadline_working_days[code] for code in candidates}
    service_code = candidates[0] if len(candidates) == 1 else None
    if len(days) > 1:
        if route is None:
            missing += [
                name for name in ("pickup_country", "delivery_country")
                if getattr(request, name) is None
            ]
        if band is None and any(codes.SERVICE_FACTS[code][2] for code in candidates):
            missing.append("distance_km")
    working_days = next(iter(days)) if len(days) == 1 else None
    if request.pickup_at is None:
        missing.insert(0, "pickup_at")

    pickup_local = after_cutoff = deemed = base = deadline = None
    naive = False
    suspended = 0
    calendar_error = None
    covered, naive_suspension = _suspended_days(request.suspensions, calendar.tz)
    if naive_suspension:
        hypotheses.append("HYP-006")
    if request.pickup_at is not None:
        pickup_local, naive = to_local(request.pickup_at, calendar.tz)
        if naive:
            hypotheses.append("HYP-006")
        local_time = pickup_local.time()
        after_cutoff = local_time > policy.pickup_cutoff
        if local_time.replace(second=0, microsecond=0) == policy.pickup_cutoff.replace(second=0):
            hypotheses.append("HYP-007")
        try:
            pickup_day = pickup_local.date()
            if after_cutoff:
                deemed = calendar.next_working_day(pickup_day)
            else:
                deemed = pickup_day
                if not calendar.is_working_day(pickup_day):
                    hypotheses.append("HYP-R01")
        except CalendarError as error:
            calendar_error = error
    if not missing and calendar_error is None:
        try:
            base = calendar.add_working_days(deemed, working_days)
            deadline = calendar.add_working_days(deemed, working_days, skip=covered.__contains__)
            suspended = sum(
                1 for offset in range(1, (deadline - deemed).days + 1)
                if (day := deemed + timedelta(days=offset)) in covered
                and calendar.is_working_day(day)
            )
        except CalendarError as error:
            calendar_error = error
            base = deadline = None
    if request.suspensions and deadline is not None:
        hypotheses.append("HYP-R02")
        if suspended:
            reasons.append("suspended_by_article_6")
    if calendar_error is not None:
        unconfigured = isinstance(calendar_error, CalendarUnconfigured)
        reasons.append("calendar_unconfigured" if unconfigured else "calendar_not_covered")

    status = "computed" if deadline is not None else "not_computable"
    hypotheses_tuple = unique(hypotheses)
    explanation = _explain(policy, request, {
        "category": category, "cumulative": cumulative, "source": source,
        "declared_category": declared_category, "working_days": working_days, "route": route,
        "service_code": service_code, "band": band, "pickup_local": pickup_local,
        "after_cutoff": after_cutoff, "deemed": deemed, "naive": naive,
        "hypotheses": hypotheses_tuple, "deadline": deadline, "base": base,
        "suspended": suspended, "missing": missing, "calendar_error": calendar_error,
    })
    return DeadlineResult(
        request=request,
        status=status,
        category=category,
        route=route,
        service_code=service_code,
        cumulative_cm=cumulative,
        dimension_source=source,
        declared_category=declared_category,
        working_days=working_days,
        pickup_local=pickup_local,
        naive_pickup=naive,
        after_cutoff=after_cutoff,
        deemed_pickup_date=deemed,
        base_deadline=base,
        deadline=deadline,
        suspended_working_days=suspended,
        missing=unique(missing),
        reasons=unique(reasons),
        hypotheses=hypotheses_tuple,
        explanation=explanation,
        policy=policy,
    )


def sla_met(
    deadline: date, first_presentation: date | datetime, policy: ContractPolicy | None = None,
) -> bool:
    """Art. 5: met when the parcel is first presented on or before the deadline (local date),
    even if the recipient is absent (AC-017)."""
    if not isinstance(deadline, date) or isinstance(deadline, datetime):
        raise TypeError("deadline : date calendaire attendue.")
    policy = policy or default_policy()
    presented, _ = local_day(first_presentation, policy.calendar.tz)
    return presented <= deadline


def sla_status(
    deadline: date | None, first_presentation: date | datetime | None = None, *,
    as_of: date | datetime | None = None, policy: ContractPolicy | None = None,
) -> str:
    """'met', 'breached', 'pending' (not presented yet, deadline not passed) or 'unknown'."""
    policy = policy or default_policy()
    if deadline is None:
        return "unknown"
    if first_presentation is not None:
        return "met" if sla_met(deadline, first_presentation, policy) else "breached"
    if as_of is not None and local_day(as_of, policy.calendar.tz)[0] > deadline:
        return "breached"
    return "pending"
