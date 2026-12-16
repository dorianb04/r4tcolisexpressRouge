"""DEC-002, with DEC-008 for structured exclusions: late-delivery indemnity (barème v1.1)."""

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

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
from ._record import decision_record, fingerprint, iso, unique
from .calendar import local_day
from .deadline import DeadlineResult
from .policy import ContractPolicy, PolicyError, default_policy

_MOMENTS = ("first_presented_at", "delivered_at", "claim_received_at")


@dataclass(frozen=True)
class ProfileResolution:
    """Barème art. 2 to 4: applicable profiles and the single highest rate (no cumulation)."""

    flow: str | None
    base_profile: str | None
    applicable: tuple[tuple[str, int], ...]
    profile: str | None
    rate_percent: int | None
    missing: tuple[str, ...]
    reasons: tuple[str, ...]
    hypotheses: tuple[str, ...]


def resolve_profile(
    sender_kind: str | None, recipient_kind: str | None, *, key_account: bool = False,
    client_parcels_last_12_months: int | None = None, policy: ContractPolicy | None = None,
) -> ProfileResolution:
    """Resolve the client profile; an uncovered flow (C2B) or missing fact yields no rate."""
    policy = policy or default_policy()
    check_kind(sender_kind, "sender_kind")
    check_kind(recipient_kind, "recipient_kind")
    check_key_account(key_account)
    check_count(client_parcels_last_12_months)
    missing: list[str] = []
    reasons: list[str] = []
    hypotheses: list[str] = []
    flow = base = None
    if sender_kind is None:
        missing.append("sender_kind")
    if recipient_kind is None:
        missing.append("recipient_kind")
    if sender_kind is not None and recipient_kind is not None:
        letter = {codes.INDIVIDUAL: "C", codes.BUSINESS: "B"}
        flow = f"{letter[sender_kind]}2{letter[recipient_kind]}"
        base = policy.flow_profiles.get(flow)
        if base is None:
            reasons.append("flow_not_covered")
            hypotheses.append("HYP-R05")
        elif flow == "B2C":
            hypotheses.append("HYP-003")
    applicable: list[tuple[str, int]] = []
    if base is not None:
        applicable.append((base, policy.rates_percent[base]))
    if key_account:
        applicable.append((codes.KEY_ACCOUNT, policy.rates_percent[codes.KEY_ACCOUNT]))
        hypotheses.append("HYP-004")
    if client_parcels_last_12_months is None:
        missing.append("client_parcels_last_12_months")
    elif client_parcels_last_12_months > policy.high_volume_more_than:
        applicable.append((codes.HIGH_VOLUME, policy.rates_percent[codes.HIGH_VOLUME]))
    profile = rate = None
    if not missing and base is not None:
        profile, rate = max(
            applicable, key=lambda item: (item[1], codes.PROFILES.index(item[0])),
        )
    return ProfileResolution(
        flow=flow, base_profile=base, applicable=tuple(applicable), profile=profile,
        rate_percent=rate, missing=tuple(missing), reasons=tuple(reasons),
        hypotheses=unique(hypotheses),
    )


def indemnity_amount(
    price_cents: int, rate_percent: int, cap_percent: int,
) -> tuple[int, int, bool]:
    """Flat amount (art. 3) in integer cents, half-up, never above the art. 5 cap (truncated)."""
    raw = (price_cents * rate_percent + 50) // 100
    cap = price_cents * cap_percent // 100
    return min(raw, cap), cap, raw > cap


def high_volume_window(
    pickup_date: date, policy: ContractPolicy | None = None,
) -> tuple[date, date]:
    """Barème art. 2 and 4: count the client's parcels entrusted in [start, pickup_date).

    The start is the same day 12 months earlier (the last day of a shorter month if needed).
    """
    if not isinstance(pickup_date, date) or isinstance(pickup_date, datetime):
        raise TypeError("pickup_date : date calendaire attendue.")
    policy = policy or default_policy()
    year, month = divmod(
        pickup_date.year * 12 + pickup_date.month - 1 - policy.high_volume_lookback_months, 12,
    )
    month += 1
    following = date(year + month // 12, month % 12 + 1, 1)
    last_day = (following - timedelta(days=1)).day
    return date(year, month, min(pickup_date.day, last_day)), pickup_date


def _price(policy: ContractPolicy, service_code: str | None, explicit: int | None):
    """(cents, source, missing, reasons, hypotheses); the grid is never replaced by a guess."""
    if explicit is not None:
        return explicit, "explicit", [], [], []
    if service_code is None:
        return None, None, ["transport_price"], [], []
    try:
        price = policy.price_cents(service_code)
    except PolicyError:
        return None, None, [], ["tariff_grid_unconfigured"], []
    if price is None:
        return None, None, [], ["tariff_code_not_in_grid"], []
    return price, "tariff_grid", [], [], ["HYP-002"]


def _rounding_hypothesis(price: int, rate: int, cap_percent: int, capped: bool) -> bool:
    return bool((price * rate) % 100 or (capped and (price * cap_percent) % 100))


@dataclass(frozen=True)
class ExposureEstimate:
    """Indemnity that would be due if a delay were confirmed without exclusion (FR-013)."""

    amount_cents: int | None
    rate_percent: int | None
    profile: str | None
    transport_price_cents: int | None
    price_source: str | None
    capped: bool
    missing: tuple[str, ...]
    reasons: tuple[str, ...]
    hypotheses: tuple[str, ...]

    def to_dict(self) -> dict:
        return {
            "amount_cents": self.amount_cents,
            "rate_percent": self.rate_percent,
            "profile": self.profile,
            "transport_price_cents": self.transport_price_cents,
            "price_source": self.price_source,
            "capped": self.capped,
            "missing": list(self.missing),
            "reasons": list(self.reasons),
        }


def estimate_exposure(
    *, service_code: str | None = None, transport_price_cents: int | None = None,
    sender_kind: str | None = None, recipient_kind: str | None = None, key_account: bool = False,
    client_parcels_last_12_months: int | None = None, policy: ContractPolicy | None = None,
) -> ExposureEstimate:
    policy = policy or default_policy()
    check_service_code(service_code)
    check_price(transport_price_cents, "transport_price_cents")
    price, source, missing, reasons, hypotheses = _price(
        policy, service_code, transport_price_cents,
    )
    profile = resolve_profile(
        sender_kind, recipient_kind, key_account=key_account,
        client_parcels_last_12_months=client_parcels_last_12_months, policy=policy,
    )
    amount = None
    capped = False
    if price is not None and profile.rate_percent is not None:
        amount, _, capped = indemnity_amount(price, profile.rate_percent, policy.cap_percent)
        if _rounding_hypothesis(price, profile.rate_percent, policy.cap_percent, capped):
            hypotheses.append("HYP-R07")
    return ExposureEstimate(
        amount_cents=amount, rate_percent=profile.rate_percent, profile=profile.profile,
        transport_price_cents=price, price_source=source, capped=capped,
        missing=unique([*missing, *profile.missing]),
        reasons=unique([*reasons, *profile.reasons]),
        hypotheses=unique([*hypotheses, *profile.hypotheses]),
    )


@dataclass(frozen=True)
class IndemnityRequest:
    """Facts of DEC-002; ``deadline`` already includes known art. 6 suspensions (DEC-001)."""

    parcel_id: str | None = None
    deadline: date | None = None
    base_deadline: date | None = None
    service_code: str | None = None
    transport_price_cents: int | None = None
    first_presented_at: date | datetime | None = None
    first_attempt_result: str | None = None
    delivered_at: date | datetime | None = None
    claim_received_at: date | datetime | None = None
    sender_kind: str | None = None
    recipient_kind: str | None = None
    key_account: bool = False
    client_parcels_last_12_months: int | None = None
    payer: str | None = None
    exclusions: tuple[str, ...] = ()
    free_text_comment: str | None = None

    def __post_init__(self):
        check_identifier(self.parcel_id, "parcel_id")
        for name in ("deadline", "base_deadline"):
            value = getattr(self, name)
            if value is not None and (not isinstance(value, date) or isinstance(value, datetime)):
                raise TypeError(f"{name} : date calendaire attendue.")
        if self.base_deadline is not None and (
            self.deadline is None or self.base_deadline > self.deadline
        ):
            raise ValueError("base_deadline : antérieure ou égale à la date limite attendue.")
        check_service_code(self.service_code)
        check_price(self.transport_price_cents, "transport_price_cents")
        for name in _MOMENTS:
            if getattr(self, name) is not None and not isinstance(getattr(self, name), date):
                raise TypeError(f"{name} : date ou date-heure attendue.")
        object.__setattr__(
            self, "first_attempt_result", codes.normalize_attempt_result(self.first_attempt_result),
        )
        check_kind(self.sender_kind, "sender_kind")
        check_kind(self.recipient_kind, "recipient_kind")
        check_key_account(self.key_account)
        check_count(self.client_parcels_last_12_months)
        if self.payer is not None and self.payer not in codes.PAYERS:
            raise ValueError("payer : « sender » (expéditeur) ou « recipient » (destinataire).")
        exclusions = tuple(self.exclusions)
        if (
            len(exclusions) != len(set(exclusions))
            or any(reason not in codes.EXCLUSION_REASONS for reason in exclusions)
        ):
            raise ValueError("exclusions : motifs uniques de l'article 6 du SLA attendus.")
        object.__setattr__(self, "exclusions", exclusions)
        comment = self.free_text_comment
        if comment is not None and (
            not isinstance(comment, str) or not comment.strip() or len(comment) > 2000
        ):
            raise ValueError("free_text_comment : texte non vide d'au plus 2000 caractères.")

    @classmethod
    def from_deadline(cls, result: DeadlineResult, **facts) -> "IndemnityRequest":
        """Copy the deadline, the deadline before suspensions and the tariff code of DEC-001."""
        facts.setdefault("parcel_id", result.request.parcel_id)
        return cls(
            deadline=result.deadline, base_deadline=result.base_deadline,
            service_code=result.service_code, **facts,
        )


@dataclass(frozen=True)
class IndemnityResult:
    """Outcome of DEC-002; statuses other than due/not_due go to a human (NFR-013)."""

    request: IndemnityRequest
    status: str
    sla_status: str
    flow: str | None
    profile: str | None
    applicable_profiles: tuple[tuple[str, int], ...]
    rate_percent: int | None
    transport_price_cents: int | None
    price_source: str | None
    amount_cents: int | None
    cap_cents: int | None
    capped: bool
    presented_on: date | None
    delivered_on: date | None
    claim_on: date | None
    claim_days_after_delivery: int | None
    claim_in_window: bool | None
    payment_due_by: date | None
    beneficiary: str | None
    missing: tuple[str, ...]
    reasons: tuple[str, ...]
    hypotheses: tuple[str, ...]
    explanation: str
    policy: ContractPolicy = field(repr=False, compare=False)

    @property
    def requires_human(self) -> bool:
        return self.status in codes.HUMAN_INDEMNITY_STATUSES

    def to_record(self) -> dict:
        policy, request = self.policy, self.request
        sla, bareme = policy.label("SLA"), policy.label("BAREME")
        refs = [f"{sla} art. 5", *(f"{bareme} art. {article}" for article in (3, 4, 5, 6))]
        related = []
        if (
            self.sla_status == "breached" or request.exclusions or request.free_text_comment
            or "presentation_not_proven" in self.reasons
        ):
            refs += [f"{sla} art. 6", f"{bareme} art. 7"]
            related.append("DEC-008")
        comment = request.free_text_comment
        return decision_record(
            rule="r4t_rules.indemnity",
            decision_id="DEC-002",
            related_decisions=related,
            requirements=("FR-020",),
            policy=policy,
            inputs={
                "parcel_id": request.parcel_id,
                "deadline": iso(request.deadline),
                "base_deadline": iso(request.base_deadline),
                "service_code": request.service_code,
                "transport_price_cents": request.transport_price_cents,
                "first_presented_at": iso(request.first_presented_at),
                "first_presented_on": iso(self.presented_on),
                "first_attempt_result": request.first_attempt_result,
                "delivered_at": iso(request.delivered_at),
                "delivered_on": iso(self.delivered_on),
                "claim_received_at": iso(request.claim_received_at),
                "claim_received_on": iso(self.claim_on),
                "sender_kind": request.sender_kind,
                "recipient_kind": request.recipient_kind,
                "key_account": request.key_account,
                "client_parcels_last_12_months": request.client_parcels_last_12_months,
                "payer": request.payer,
                "exclusions": list(request.exclusions),
                "free_text_comment": None if comment is None else {
                    "sha256": fingerprint(comment), "characters": len(comment),
                },
            },
            thresholds={
                "rates_percent": dict(policy.rates_percent),
                "flow_profiles": dict(policy.flow_profiles),
                "high_volume_more_than_parcels": policy.high_volume_more_than,
                "high_volume_lookback_months": policy.high_volume_lookback_months,
                "cap_percent_of_price": policy.cap_percent,
                "claim_window_days": policy.claim_window_days,
                "payment_delay_days": policy.payment_delay_days,
                "human_validation_above_cents": policy.human_validation_above_cents,
            },
            outcome={
                "status": self.status,
                "status_label": codes.STATUS_LABELS[self.status],
                "sla_status": self.sla_status,
                "flow": self.flow,
                "profile": self.profile,
                "applicable_profiles": [
                    {"profile": name, "rate_percent": rate}
                    for name, rate in self.applicable_profiles
                ],
                "rate_percent": self.rate_percent,
                "transport_price_cents": self.transport_price_cents,
                "price_source": self.price_source,
                "amount_cents": self.amount_cents,
                "cap_cents": self.cap_cents,
                "capped": self.capped,
                "claim_days_after_delivery": self.claim_days_after_delivery,
                "claim_in_window": self.claim_in_window,
                "payment_due_by": iso(self.payment_due_by),
                "beneficiary": self.beneficiary,
                "missing": list(self.missing),
                "reasons": list(self.reasons),
            },
            requires_human=self.requires_human,
            explanation=self.explanation,
            contract_refs=refs,
            hypotheses=self.hypotheses,
        )


def evaluate_indemnity(
    request: IndemnityRequest, policy: ContractPolicy | None = None,
) -> IndemnityResult:
    """DEC-002: apply the barème to a claim; never refuse alone in an uncertain case (NFR-013).

    Ladder: known deadline; claim within 30 days of the effective delivery (AC-018); proven first
    presentation on or before the deadline (AC-017); structured exclusions (DEC-008); dated claim
    and effective delivery; price and profile (no cumulation, AC-015); cap; human validation
    strictly above the threshold.
    """
    if not isinstance(request, IndemnityRequest):
        raise TypeError("IndemnityRequest attendu.")
    policy = policy or default_policy()
    tz = policy.calendar.tz
    sla, bareme = policy.label("SLA"), policy.label("BAREME")
    missing: list[str] = []
    reasons: list[str] = []
    hypotheses: list[str] = []
    parts: list[str] = []

    def local(value):
        if value is None:
            return None
        day, naive = local_day(value, tz)
        if naive:
            hypotheses.append("HYP-006")
        return day

    presented_on = local(request.first_presented_at)
    delivered_on = local(request.delivered_at)
    claim_on = local(request.claim_received_at)
    result_code = request.first_attempt_result
    if delivered_on is None and presented_on is not None and result_code == "delivered":
        delivered_on = presented_on
        reasons.append("delivered_at_first_presentation")

    price, price_source, price_missing, price_reasons, price_hypotheses = _price(
        policy, request.service_code, request.transport_price_cents,
    )
    profile = resolve_profile(
        request.sender_kind, request.recipient_kind, key_account=request.key_account,
        client_parcels_last_12_months=request.client_parcels_last_12_months, policy=policy,
    )
    amount = cap = None
    capped = False
    if price is not None and profile.rate_percent is not None:
        amount, cap, capped = indemnity_amount(price, profile.rate_percent, policy.cap_percent)

    deadline = request.deadline
    base_deadline = request.base_deadline or deadline
    if deadline is None:
        sla_status = "unknown"
    elif presented_on is not None:
        sla_status = "met" if presented_on <= deadline else "breached"
    elif claim_on is not None and claim_on > deadline:
        sla_status = "breached"
    else:
        sla_status = "pending"

    days_after = in_window = None
    if delivered_on is not None and claim_on is not None:
        days_after = (claim_on - delivered_on).days
        in_window = days_after <= policy.claim_window_days

    beneficiary = None
    if profile.flow == "C2C":
        beneficiary = request.payer
    elif profile.flow is not None:
        beneficiary = "client"

    window = policy.claim_window_days
    if deadline is None:
        status = "to_review"
        missing.append("deadline")
        reasons.append("deadline_not_computable")
        parts.append(
            "Date limite contractuelle non calculable (DEC-001) : le dépassement ne peut pas être "
            "établi par la règle."
        )
    elif in_window is False:
        status = "out_of_window"
        reasons.append("claim_out_of_window")
        hypotheses.append("HYP-R04")
        parts.append(
            f"Réclamation reçue {fmt.plural(days_after, 'jour', 'jours')} après la livraison "
            f"effective du {fmt.day(delivered_on)}, au-delà du délai de {window} jours "
            f"({bareme}, art. 6) : hors délai, transmise à un humain, sans indemnité automatique."
        )
    elif presented_on is None:
        status = "to_review"
        reasons.append("no_presentation_recorded")
        if sla_status == "breached":
            parts.append(
                f"Aucune première présentation enregistrée alors que la date limite du "
                f"{fmt.day(deadline)} est dépassée à la réception de la réclamation : dépassement "
                "à confirmer, colis non encore livré."
            )
        else:
            parts.append(
                f"Aucune première présentation enregistrée ; la date limite du {fmt.day(deadline)} "
                "n'est pas dépassée à ce stade."
            )
    elif sla_status == "met":
        result_text = ""
        if result_code is not None:
            result_text = f" (résultat : {codes.ATTEMPT_RESULT_LABELS[result_code]})"
        if result_code in codes.UNPROVEN_PRESENTATION_RESULTS:
            status = "to_review"
            reasons.append("presentation_not_proven")
            hypotheses.append("HYP-R08")
            parts.append(
                f"Tentative du {fmt.day(presented_on)}{result_text}, au plus tard à la date "
                f"limite du {fmt.day(deadline)} : la présentation à l'adresse de livraison n'est "
                f"pas établie ({sla}, art. 5) ; si l'empêchement est du fait du Client ou du "
                "destinataire, l'article 6 s'applique (DEC-008, HYP-R08)."
            )
        elif presented_on <= base_deadline:
            status = "not_due"
            reasons.append("deadline_met")
            absent = ", même en l'absence du destinataire" if result_code == "absent" else ""
            parts.append(
                f"Première présentation le {fmt.day(presented_on)}{result_text}, au plus tard à "
                f"la date limite du {fmt.day(deadline)} : délai respecté{absent} ({sla}, art. 5). "
                f"Aucune indemnité n'est due ({bareme}, art. 2 et 3)."
            )
        else:
            status = "to_review"
            reasons.append("met_only_through_suspension")
            hypotheses.append("HYP-R02")
            parts.append(
                f"Première présentation le {fmt.day(presented_on)}{result_text}, après la date "
                f"limite initiale du {fmt.day(base_deadline)} mais au plus tard à la date limite "
                f"prolongée du {fmt.day(deadline)} par une suspension de l'article 6 : la "
                "suspension doit être confirmée par un humain avant tout refus d'indemnité "
                "(HYP-R02)."
            )
    else:
        parts.append(
            f"Première présentation le {fmt.day(presented_on)}, après la date limite du "
            f"{fmt.day(deadline)} : délai dépassé ({sla}, art. 3 et 5)."
        )
        doubts = []
        if result_code is None:
            missing.append("first_attempt_result")
        elif result_code in codes.EXCLUSION_RESULTS:
            doubts.append("exclusion_at_first_presentation")
            label = codes.ATTEMPT_RESULT_LABELS[result_code]
            parts.append(
                f"Résultat de la première présentation : {label}, un cas de l'article 6 du {sla} ;"
                " la présentation était déjà tardive : le lien "
                f"entre cette exclusion et le dépassement est apprécié par un humain ({bareme}, "
                "art. 7 ; DEC-008)."
            )
        elif result_code == "other":
            doubts.append("unstructured_attempt_result")
            parts.append(
                "Résultat « Autre » : motif non structuré, à qualifier (DEC-008) par le modèle de "
                "décision ou par un humain, jamais par cette règle."
            )
        elif result_code == "damaged":
            parts.append(
                "Résultat « Colis endommagé » : ce n'est pas un cas d'exclusion ; l'avarie relève "
                f"d'un dossier distinct ({bareme}, art. 5 ; FR-021)."
            )
        if request.exclusions:
            doubts.append("exclusion_recorded")
            labels = " ; ".join(codes.EXCLUSION_LABELS[reason] for reason in request.exclusions)
            parts.append(
                f"Exclusion enregistrée au dossier ({labels}) : son effet sur le dépassement est "
                f"apprécié par un humain ({sla}, art. 6 ; {bareme}, art. 7 ; DEC-008)."
            )
        if request.free_text_comment is not None:
            doubts.append("free_text_comment")
            parts.append(
                "Commentaire libre au dossier : une exclusion éventuelle doit être qualifiée par "
                "le modèle de décision ou par un humain (DEC-008), jamais par cette règle."
            )
        if doubts:
            hypotheses.append("HYP-R03")
        elif result_code in ("delivered", "damaged"):
            parts.append("Aucune exclusion de l'article 6 n'est enregistrée.")
        reasons += doubts
        if claim_on is None:
            missing.append("claim_received_at")
            parts.append(
                f"Aucune réclamation datée : l'indemnité n'est examinée que sur réclamation écrite "
                f"({bareme}, art. 6)."
            )
        elif delivered_on is None:
            reasons.append("not_delivered_yet")
            parts.append(
                f"Livraison effective non constatée : le délai de réclamation de {window} jours "
                f"ne court pas encore ({bareme}, art. 6)."
            )
        else:
            hypotheses.append("HYP-R04")
            moment = (
                f"{fmt.plural(days_after, 'jour', 'jours')} après la livraison effective du "
                f"{fmt.day(delivered_on)}"
                if days_after >= 0 else f"avant la livraison effective du {fmt.day(delivered_on)}"
            )
            parts.append(
                f"Réclamation reçue {moment}, dans le délai de {window} jours ({bareme}, art. 6)."
            )
        missing += price_missing
        reasons += price_reasons
        missing += profile.missing
        reasons += profile.reasons
        if profile.flow == "C2C" and request.payer is None:
            missing.append("payer")
        if missing or doubts or delivered_on is None or amount is None:
            status = "to_review"
        elif amount > policy.human_validation_above_cents:
            status = "to_validate"
            reasons.append("above_human_validation_threshold")
        else:
            status = "due"

    if status != "not_due":
        parts += _amount_sentences(
            policy, profile, price, price_source, price_reasons, request.service_code,
            amount, capped,
        )
        hypotheses += price_hypotheses
        hypotheses += profile.hypotheses
        if amount is not None and _rounding_hypothesis(
            price, profile.rate_percent, policy.cap_percent, capped,
        ):
            hypotheses.append("HYP-R07")
    payment_due_by = None
    threshold = fmt.euros(policy.human_validation_above_cents)
    if status in ("due", "to_validate"):
        payment_due_by = claim_on + timedelta(days=policy.payment_delay_days)
        due_by = fmt.day(payment_due_by)
        if status == "due":
            parts.append(
                f"Montant au plus égal au seuil de validation humaine de {threshold} (DEC-002) : "
                f"indemnité due, à verser au plus tard le {due_by} ; bénéficiaire : "
                f"{codes.BENEFICIARY_LABELS[beneficiary]} ({bareme}, art. 6)."
            )
        else:
            parts.append(
                f"Montant supérieur au seuil de {threshold} : validation humaine requise avant "
                f"tout versement (DEC-002) ; versement au plus tard le {due_by} si la "
                f"réclamation est fondée ({bareme}, art. 6)."
            )
    elif status == "to_review":
        if missing:
            parts.append(f"Données manquantes : {fmt.fields(unique(missing))}.")
        parts.append(
            "Décision transmise à un humain avec le dossier : la règle ne refuse jamais seule "
            "une indemnité dans un cas incertain (NFR-013)."
        )
    elif status == "not_due":
        amount, cap, capped = 0, None, False
    return IndemnityResult(
        request=request,
        status=status,
        sla_status=sla_status,
        flow=profile.flow,
        profile=profile.profile,
        applicable_profiles=profile.applicable,
        rate_percent=profile.rate_percent,
        transport_price_cents=price,
        price_source=price_source,
        amount_cents=amount,
        cap_cents=cap,
        capped=capped,
        presented_on=presented_on,
        delivered_on=delivered_on,
        claim_on=claim_on,
        claim_days_after_delivery=days_after,
        claim_in_window=in_window,
        payment_due_by=payment_due_by,
        beneficiary=beneficiary,
        missing=unique(missing),
        reasons=unique(reasons),
        hypotheses=unique(hypotheses),
        explanation=fmt.sentence(parts),
        policy=policy,
    )


def _amount_sentences(
    policy, profile, price, price_source, price_reasons, service_code, amount, capped,
) -> list[str]:
    bareme = policy.label("BAREME")
    parts = []
    if profile.profile is not None:
        hypothesis = ", HYP-003" if profile.flow == "B2C" else ""
        text = (
            f"Profil retenu : {codes.PROFILE_LABELS[profile.profile]} "
            f"({codes.FLOW_LABELS[profile.flow]}{hypothesis}), taux de {profile.rate_percent} %"
        )
        if len(profile.applicable) > 1:
            listed = ", ".join(
                f"{codes.PROFILE_LABELS[name]} {rate} %" for name, rate in profile.applicable
            )
            text += f", le plus élevé des profils applicables ({listed}), sans cumul"
        parts.append(f"{text} ({bareme}, art. 3 et 4).")
    elif "flow_not_covered" in profile.reasons:
        parts.append(
            f"{codes.FLOW_LABELS[profile.flow].capitalize()} : ce flux n'est pas couvert par le "
            f"barème ({bareme}, art. 3) ; le taux est décidé par un humain (HYP-R05)."
        )
    if price is not None:
        if price_source == "tariff_grid":
            origin = (
                f"grille tarifaire fictive, {codes.SERVICE_LABELS[service_code]}, HYP-002"
            )
        else:
            origin = "prix facturé fourni"
        parts.append(f"Prix du transport : {fmt.euros(price)} HT ({origin}).")
    elif "tariff_grid_unconfigured" in price_reasons:
        parts.append("Grille tarifaire non configurée : aucun prix n'est substitué.")
    elif "tariff_code_not_in_grid" in price_reasons:
        parts.append("Catégorie tarifaire absente de la grille : prix du transport inconnu.")
    if amount is not None:
        text = (
            f"Indemnité forfaitaire : {fmt.euros(amount)}, quelle que soit la durée du retard, "
            f"dans la limite de {policy.cap_percent} % du prix ({bareme}, art. 3 et 5)"
        )
        if capped:
            text += " ; le plafond s'applique"
        parts.append(f"{text}.")
    return parts
