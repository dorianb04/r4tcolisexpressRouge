"""FR-023 / AC-027: monthly SLA compliance per category (SLA v1.0, art. 7) and indemnity totals."""

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date, datetime

from . import _format as fmt
from . import codes
from ._checks import check_identifier
from ._record import decision_record, fingerprint, iso, unique
from .calendar import local_day
from .deadline import DeadlineResult
from .indemnity import IndemnityResult
from .policy import ContractPolicy, default_policy

_MONTH = re.compile(r"([0-9]{4})-([0-9]{2})")
_MONTH_NAMES = (
    "janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre",
    "octobre", "novembre", "décembre",
)
VALIDATIONS = ("approved", "rejected")


def _calendar_date(value, name: str) -> None:
    if value is not None and (not isinstance(value, date) or isinstance(value, datetime)):
        raise TypeError(f"{name} : date calendaire attendue.")


@dataclass(frozen=True)
class ComplianceParcel:
    """A parcel for article 7: category, deemed pickup date, deadline and first presentation.

    ``first_presented_at`` is the first proven presentation (delivered, absent, refused or
    damaged). ``excluded`` means an article 6 exclusion was confirmed (by a rule or a human): the
    deadline does not apply and the parcel is neutralised in the rate (HYP-R06).
    """

    parcel_id: str | None
    category: str | None
    pickup_date: date | None
    deadline: date | None
    first_presented_at: date | datetime | None = None
    excluded: bool = False

    def __post_init__(self):
        check_identifier(self.parcel_id, "parcel_id")
        if self.category is not None and self.category not in codes.CATEGORIES:
            raise ValueError("category : « small » (petit colis) ou « big » (gros colis).")
        _calendar_date(self.pickup_date, "pickup_date")
        _calendar_date(self.deadline, "deadline")
        if self.first_presented_at is not None and not isinstance(self.first_presented_at, date):
            raise TypeError("first_presented_at : date ou date-heure attendue.")
        if not isinstance(self.excluded, bool):
            raise TypeError("excluded : booléen attendu.")

    @classmethod
    def from_deadline(
        cls, result: DeadlineResult, first_presented_at: date | datetime | None = None, *,
        excluded: bool = False,
    ) -> "ComplianceParcel":
        return cls(
            parcel_id=result.request.parcel_id, category=result.category,
            pickup_date=result.deemed_pickup_date, deadline=result.deadline,
            first_presented_at=first_presented_at, excluded=excluded,
        )


@dataclass(frozen=True)
class CategoryCompliance:
    """Article 7 for one category: presented within the deadline / picked up in the month."""

    category: str
    picked_up: int
    excluded: int
    on_time: int
    late: int
    pending: int
    not_computable: int
    target_percent: int

    @property
    def measured(self) -> int:
        return self.picked_up - self.excluded

    @property
    def undetermined(self) -> int:
        return self.pending + self.not_computable

    @property
    def rate_percent(self) -> float | None:
        """Lower bound: undetermined parcels count as not on time."""
        return None if not self.measured else round(self.on_time * 100 / self.measured, 2)

    @property
    def best_case_percent(self) -> float | None:
        """Upper bound: undetermined parcels count as on time."""
        if not self.measured:
            return None
        return round((self.on_time + self.undetermined) * 100 / self.measured, 2)

    @property
    def meets_target(self) -> bool | None:
        """Exact integer comparison; None while undetermined parcels can still change it."""
        if not self.measured:
            return None
        if self.on_time * 100 >= self.target_percent * self.measured:
            return True
        if (self.on_time + self.undetermined) * 100 < self.target_percent * self.measured:
            return False
        return None

    @property
    def provisional(self) -> bool:
        return self.undetermined > 0

    def to_dict(self) -> dict:
        return {
            "category": self.category,
            "picked_up": self.picked_up,
            "excluded": self.excluded,
            "measured": self.measured,
            "on_time": self.on_time,
            "late": self.late,
            "pending": self.pending,
            "not_computable": self.not_computable,
            "rate_percent": self.rate_percent,
            "best_case_percent": self.best_case_percent,
            "target_percent": self.target_percent,
            "meets_target": self.meets_target,
            "provisional": self.provisional,
        }


@dataclass(frozen=True)
class IndemnityEntry:
    """An indemnity decision and, if any, the human validation recorded afterwards."""

    parcel_id: str | None
    status: str
    amount_cents: int | None
    validation: str | None = None

    def __post_init__(self):
        check_identifier(self.parcel_id, "parcel_id")
        if self.status not in codes.INDEMNITY_STATUSES:
            raise ValueError(f"status : statut d'indemnité inconnu : {self.status!r}.")
        if self.amount_cents is not None and (
            type(self.amount_cents) is not int or not 0 <= self.amount_cents <= 100_000_000
        ):
            raise ValueError("amount_cents : montant entier en centimes, positif ou nul, attendu.")
        if self.validation is not None and self.validation not in VALIDATIONS:
            raise ValueError("validation : « approved » ou « rejected ».")
        if self.validation == "approved" and self.amount_cents is None:
            raise ValueError("amount_cents : montant requis pour une indemnité validée.")

    @classmethod
    def from_result(
        cls, result: IndemnityResult, validation: str | None = None,
    ) -> "IndemnityEntry":
        return cls(
            parcel_id=result.request.parcel_id, status=result.status,
            amount_cents=result.amount_cents, validation=validation,
        )


@dataclass(frozen=True)
class IndemnityTotals:
    """Due (rule, payable), pending (awaiting a human) and validated (human-approved)."""

    due_count: int = 0
    due_cents: int = 0
    pending_count: int = 0
    pending_cents: int = 0
    pending_unknown_amount: int = 0
    validated_count: int = 0
    validated_cents: int = 0
    rejected_count: int = 0
    not_due_count: int = 0

    @property
    def payable_cents(self) -> int:
        return self.due_cents + self.validated_cents

    def to_dict(self) -> dict:
        return {
            "due": {"count": self.due_count, "amount_cents": self.due_cents},
            "pending": {
                "count": self.pending_count, "amount_cents": self.pending_cents,
                "unknown_amount": self.pending_unknown_amount,
            },
            "validated": {"count": self.validated_count, "amount_cents": self.validated_cents},
            "rejected": {"count": self.rejected_count},
            "not_due": {"count": self.not_due_count},
            "payable_cents": self.payable_cents,
        }


def indemnity_totals(entries: Iterable[IndemnityEntry]) -> IndemnityTotals:
    counts = dict.fromkeys(IndemnityTotals.__dataclass_fields__, 0)
    for entry in entries:
        if not isinstance(entry, IndemnityEntry):
            raise TypeError("IndemnityEntry attendu.")
        if entry.validation == "approved":
            counts["validated_count"] += 1
            counts["validated_cents"] += entry.amount_cents
        elif entry.validation == "rejected":
            counts["rejected_count"] += 1
        elif entry.status == "due":
            counts["due_count"] += 1
            counts["due_cents"] += entry.amount_cents or 0
        elif entry.status == "not_due":
            counts["not_due_count"] += 1
        else:
            counts["pending_count"] += 1
            if entry.amount_cents is None:
                counts["pending_unknown_amount"] += 1
            else:
                counts["pending_cents"] += entry.amount_cents
    return IndemnityTotals(**counts)


@dataclass(frozen=True)
class ComplianceReport:
    month: str
    as_of: date
    categories: tuple[CategoryCompliance, ...]
    unassigned: int
    uncategorized: int
    outside_period: int
    examined: int
    indemnities: IndemnityTotals
    parcels_sha256: str
    hypotheses: tuple[str, ...]
    explanation: str
    policy: ContractPolicy = field(repr=False, compare=False)

    def category(self, name: str) -> CategoryCompliance:
        return next(item for item in self.categories if item.category == name)

    @property
    def requires_human(self) -> bool:
        """A category below the commitment calls for a management decision."""
        return any(item.meets_target is False for item in self.categories)

    def to_record(self) -> dict:
        return decision_record(
            rule="r4t_rules.compliance",
            decision_id=None,
            related_decisions=("DEC-001", "DEC-002"),
            requirements=("FR-023",),
            policy=self.policy,
            inputs={
                "month": self.month,
                "as_of": iso(self.as_of),
                "examined": self.examined,
                "parcels_sha256": self.parcels_sha256,
            },
            thresholds={"compliance_target_percent": self.policy.compliance_target_percent},
            outcome={
                "categories": [item.to_dict() for item in self.categories],
                "unassigned": self.unassigned,
                "uncategorized": self.uncategorized,
                "outside_period": self.outside_period,
                "indemnities": self.indemnities.to_dict(),
            },
            requires_human=self.requires_human,
            explanation=self.explanation,
            contract_refs=(
                f"{self.policy.label('SLA')} art. 7", f"{self.policy.label('BAREME')} art. 6",
            ),
            hypotheses=self.hypotheses,
        )


def _month(value) -> tuple[int, int]:
    match = _MONTH.fullmatch(value) if isinstance(value, str) else None
    if not match or not 1 <= int(match[2]) <= 12:
        raise ValueError("month : mois AAAA-MM attendu.")
    return int(match[1]), int(match[2])


def monthly_compliance(
    parcels: Iterable[ComplianceParcel], *, month: str, as_of: date | datetime,
    indemnities: Iterable[IndemnityEntry] = (), policy: ContractPolicy | None = None,
) -> ComplianceReport:
    """Article 7: per category and month, parcels presented within the deadline over parcels
    picked up in the month (deemed pickup date), compared with the 95 % commitment.

    A parcel not presented by ``as_of`` is late once its deadline has passed, otherwise pending;
    pending and non-computable parcels bound the rate instead of being guessed (HYP-R06).
    """
    policy = policy or default_policy()
    year, number = _month(month)
    tz = policy.calendar.tz
    hypotheses = ["HYP-R06"]
    as_of_day, naive = local_day(as_of, tz)
    if naive:
        hypotheses.append("HYP-006")
    counts = {
        category: dict(picked_up=0, excluded=0, on_time=0, late=0, pending=0, not_computable=0)
        for category in codes.CATEGORIES
    }
    unassigned = uncategorized = outside = examined = 0
    normalized = []
    for parcel in parcels:
        if not isinstance(parcel, ComplianceParcel):
            raise TypeError("ComplianceParcel attendu.")
        examined += 1
        presented = None
        if parcel.first_presented_at is not None:
            presented, naive = local_day(parcel.first_presented_at, tz)
            if naive:
                hypotheses.append("HYP-006")
        normalized.append([
            parcel.parcel_id, parcel.category, iso(parcel.pickup_date), iso(parcel.deadline),
            iso(presented), parcel.excluded,
        ])
        if parcel.pickup_date is None:
            unassigned += 1
            continue
        if (parcel.pickup_date.year, parcel.pickup_date.month) != (year, number):
            outside += 1
            continue
        if parcel.category is None:
            uncategorized += 1
            continue
        bucket = counts[parcel.category]
        bucket["picked_up"] += 1
        if parcel.excluded:
            bucket["excluded"] += 1
        elif parcel.deadline is None:
            bucket["not_computable"] += 1
        elif presented is not None and presented <= as_of_day:
            bucket["on_time" if presented <= parcel.deadline else "late"] += 1
        elif as_of_day > parcel.deadline:
            bucket["late"] += 1
        else:
            bucket["pending"] += 1
    categories = tuple(
        CategoryCompliance(
            category=category, target_percent=policy.compliance_target_percent, **counts[category],
        )
        for category in codes.CATEGORIES
    )
    totals = indemnity_totals(indemnities)
    label = f"{_MONTH_NAMES[number - 1]} {year}"
    explanation = _explain(policy, label, as_of_day, categories, totals, unassigned, uncategorized)
    return ComplianceReport(
        month=f"{year:04d}-{number:02d}", as_of=as_of_day, categories=categories,
        unassigned=unassigned, uncategorized=uncategorized, outside_period=outside,
        examined=examined, indemnities=totals, parcels_sha256=fingerprint(normalized),
        hypotheses=unique(hypotheses), explanation=explanation, policy=policy,
    )


def _explain(policy, label, as_of_day, categories, totals, unassigned, uncategorized) -> str:
    sla = policy.label("SLA")
    target = policy.compliance_target_percent
    parts = [f"Respect du SLA en {label}, au {as_of_day:%d/%m/%Y} ({sla}, art. 7)."]
    for item in categories:
        name = codes.CATEGORY_LABELS[item.category].capitalize()
        if not item.measured:
            parts.append(f"{name} : aucun colis mesurable pris en charge sur la période.")
            continue
        text = (
            f"{name} : {fmt.plural(item.on_time, 'colis présenté', 'colis présentés')} dans le "
            f"délai sur {item.measured}, soit {fmt.percent(item.rate_percent)}"
        )
        if item.meets_target is True:
            text += f", conforme à l'engagement d'au moins {target} %"
        elif item.meets_target is False:
            text += f", sous l'engagement d'au moins {target} %"
        else:
            undetermined = fmt.plural(item.undetermined, "colis indéterminé", "colis indéterminés")
            text += (
                f", provisoire ({undetermined} : entre {fmt.percent(item.rate_percent)} et "
                f"{fmt.percent(item.best_case_percent)})"
            )
        if item.excluded:
            excluded = fmt.plural(
                item.excluded, "colis exclu (art. 6) neutralisé",
                "colis exclus (art. 6) neutralisés",
            )
            text += f" ; {excluded} (HYP-R06)"
        parts.append(f"{text}.")
    if unassigned or uncategorized:
        parts.append(
            f"Hors calcul : {fmt.plural(unassigned, 'colis', 'colis')} sans date de prise en "
            f"charge, {fmt.plural(uncategorized, 'colis', 'colis')} sans catégorie (données à "
            "compléter)."
        )
    def files(count: int) -> str:
        return fmt.plural(count, "dossier", "dossiers")

    parts.append(
        f"Indemnités : {fmt.euros(totals.due_cents)} dues ({files(totals.due_count)}), "
        f"{fmt.euros(totals.pending_cents)} en attente de décision humaine "
        f"({files(totals.pending_count)}, dont {totals.pending_unknown_amount} sans montant), "
        f"{fmt.euros(totals.validated_cents)} validées ({files(totals.validated_count)})."
    )
    return fmt.sentence(parts)
