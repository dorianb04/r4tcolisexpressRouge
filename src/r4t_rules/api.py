"""Optional FastAPI router over the pure contract computations: no storage, no secrets.

FastAPI and pydantic are imported only here, so the rule modules stay dependency-free. The owning
API mounts it behind its own authentication, for instance::

    app.include_router(build_router([Depends(auth.principal)]), prefix="/rules")
"""

import re
from collections.abc import Callable, Sequence
from datetime import date, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from .alerts import RegisteredParcel, RiskRequest, assess_deadline_risks, unpicked_parcels
from .compliance import ComplianceParcel, IndemnityEntry, monthly_compliance
from .deadline import DeadlineRequest, Dimensions, Suspension, compute_deadline
from .indemnity import IndemnityRequest, evaluate_indemnity
from .policy import ContractPolicy, default_policy

_DAY = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")

Identifier = Annotated[str, Field(min_length=1, max_length=120)]
Moment = Annotated[str, Field(
    min_length=10, max_length=40,
    description="Date AAAA-MM-JJ ou date-heure ISO 8601 ; sans fuseau : heure de Paris (HYP-006).",
)]
Kind = Literal["individual", "business"]
Size = Annotated[float, Field(gt=0, le=10_000)]


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class DimensionsBody(_Body):
    length_cm: Size
    width_cm: Size
    height_cm: Size

    def build(self) -> Dimensions:
        return Dimensions(self.length_cm, self.width_cm, self.height_cm)


class SuspensionBody(_Body):
    reason: str = Field(max_length=40, description="Motif de l'article 6 du SLA.")
    start: Moment
    end: Moment


class DeadlineBody(_Body):
    parcel_id: Identifier | None = None
    pickup_at: Moment | None = Field(
        default=None, description="Prise en charge effective, date-heure ISO 8601 (règle 17 h).",
    )
    measured: DimensionsBody | None = None
    declared: DimensionsBody | None = None
    distance_km: float | None = Field(default=None, ge=0, le=40_000)
    pickup_country: str | None = Field(default=None, min_length=2, max_length=2)
    delivery_country: str | None = Field(default=None, min_length=2, max_length=2)
    suspensions: list[SuspensionBody] = Field(default_factory=list, max_length=20)


class _ExposureFacts(_Body):
    service_code: str | None = Field(default=None, max_length=40)
    transport_price_cents: int | None = Field(default=None, ge=0, le=100_000_000)
    sender_kind: Kind | None = None
    recipient_kind: Kind | None = None
    key_account: bool = False
    client_parcels_last_12_months: int | None = Field(default=None, ge=0, le=10_000_000)


class IndemnityBody(_ExposureFacts):
    parcel_id: Identifier | None = None
    parcel: DeadlineBody | None = Field(
        default=None, description="Faits du colis : la date limite est alors recalculée (DEC-001).",
    )
    deadline: Moment | None = None
    base_deadline: Moment | None = None
    first_presented_at: Moment | None = None
    first_attempt_result: str | None = Field(default=None, max_length=40)
    delivered_at: Moment | None = None
    claim_received_at: Moment | None = None
    payer: Literal["sender", "recipient"] | None = None
    exclusions: list[str] = Field(default_factory=list, max_length=6)
    free_text_comment: str | None = Field(default=None, max_length=2000)


class RiskItemBody(_ExposureFacts):
    parcel_id: Identifier | None = None
    deadline: Moment | None = None
    forecast: Moment | None = None


class RiskBody(_Body):
    parcels: list[RiskItemBody] = Field(min_length=1, max_length=5000)


class UnpickedItemBody(_Body):
    parcel_id: Identifier
    registered_at: Moment
    picked_up_at: Moment | None = None
    warehouse: Identifier | None = None
    cancelled: bool = False


class UnpickedBody(_Body):
    as_of: Moment
    parcels: list[UnpickedItemBody] = Field(max_length=5000)


class ComplianceParcelBody(_Body):
    parcel_id: Identifier | None = None
    category: Literal["small", "big"] | None = None
    pickup_date: Moment | None = Field(default=None, description="Prise en charge réputée.")
    deadline: Moment | None = None
    first_presented_at: Moment | None = None
    excluded: bool = False


class IndemnityEntryBody(_Body):
    parcel_id: Identifier | None = None
    status: Literal["due", "not_due", "to_validate", "out_of_window", "to_review"]
    amount_cents: int | None = Field(default=None, ge=0, le=100_000_000)
    validation: Literal["approved", "rejected"] | None = None


class ComplianceBody(_Body):
    month: str = Field(pattern=r"^[0-9]{4}-[0-9]{2}$")
    as_of: Moment
    parcels: list[ComplianceParcelBody] = Field(max_length=10_000)
    indemnities: list[IndemnityEntryBody] = Field(default_factory=list, max_length=10_000)


def _moment(value: str | None, name: str, kind: str = "any") -> date | datetime | None:
    """Parse 'date', 'datetime' or 'any'; a date-only pickup is refused (17:00 rule)."""
    if value is None:
        return None
    text = value.strip()
    try:
        if _DAY.fullmatch(text):
            if kind == "datetime":
                raise ValueError
            return date.fromisoformat(text)
        if kind == "date":
            raise ValueError
        return datetime.fromisoformat(text)
    except ValueError:
        expected = {
            "date": "une date AAAA-MM-JJ",
            "datetime": "une date-heure ISO 8601 (heure requise)",
            "any": "une date ou une date-heure ISO 8601",
        }[kind]
        raise HTTPException(422, f"{name} : {expected} est attendue.") from None


def _deadline_request(body: DeadlineBody) -> DeadlineRequest:
    return DeadlineRequest(
        pickup_at=_moment(body.pickup_at, "pickup_at", "datetime"),
        measured=body.measured.build() if body.measured else None,
        declared=body.declared.build() if body.declared else None,
        distance_km=body.distance_km,
        pickup_country=body.pickup_country,
        delivery_country=body.delivery_country,
        suspensions=tuple(
            Suspension(item.reason, _moment(item.start, "start"), _moment(item.end, "end"))
            for item in body.suspensions
        ),
        parcel_id=body.parcel_id,
    )


def _exposure(body: _ExposureFacts) -> dict:
    return {
        "service_code": body.service_code,
        "transport_price_cents": body.transport_price_cents,
        "sender_kind": body.sender_kind,
        "recipient_kind": body.recipient_kind,
        "key_account": body.key_account,
        "client_parcels_last_12_months": body.client_parcels_last_12_months,
    }


def _guard(compute: Callable[[], dict]) -> dict:
    try:
        return compute()
    except (TypeError, ValueError) as error:
        raise HTTPException(422, str(error)) from None


def build_router(
    dependencies: Sequence = (), *, policy: ContractPolicy | None = None, prefix: str = "",
) -> APIRouter:
    """Router exposing deadline, indemnity, risk, unpicked, compliance and the active policy."""
    active = policy or default_policy()
    router = APIRouter(
        prefix=prefix, dependencies=list(dependencies), tags=["Règles contractuelles"],
    )

    @router.get("/policy", summary="Politique contractuelle active (version, sources, paramètres)")
    def read_policy() -> dict:
        return {
            "policy_version": active.policy_version,
            "registry": active.registry,
            "covered_years": sorted(active.calendar.covered_years),
            "document": active.document(),
        }

    @router.post("/deadline", summary="DEC-001 : date limite contractuelle d'un colis")
    def deadline(body: DeadlineBody) -> dict:
        return _guard(lambda: compute_deadline(_deadline_request(body), active).to_record())

    @router.post("/indemnity", summary="DEC-002 : indemnité de retard selon le barème")
    def indemnity(body: IndemnityBody) -> dict:
        def compute() -> dict:
            facts = {
                **_exposure(body),
                "parcel_id": body.parcel_id,
                "first_presented_at": _moment(body.first_presented_at, "first_presented_at"),
                "first_attempt_result": body.first_attempt_result,
                "delivered_at": _moment(body.delivered_at, "delivered_at"),
                "claim_received_at": _moment(body.claim_received_at, "claim_received_at"),
                "payer": body.payer,
                "exclusions": tuple(body.exclusions),
                "free_text_comment": body.free_text_comment,
            }
            deadline_record = None
            if body.parcel is not None:
                if body.deadline or body.base_deadline or body.service_code:
                    raise ValueError(
                        "parcel exclut deadline, base_deadline et service_code : la date limite "
                        "et la catégorie tarifaire sont recalculées (DEC-001)."
                    )
                result = compute_deadline(_deadline_request(body.parcel), active)
                deadline_record = result.to_record()
                facts.pop("service_code")
                if facts["parcel_id"] is None:
                    facts.pop("parcel_id")
                request = IndemnityRequest.from_deadline(result, **facts)
            else:
                request = IndemnityRequest(
                    deadline=_moment(body.deadline, "deadline", "date"),
                    base_deadline=_moment(body.base_deadline, "base_deadline", "date"),
                    **facts,
                )
            return {
                "deadline": deadline_record,
                "indemnity": evaluate_indemnity(request, active).to_record(),
            }

        return _guard(compute)

    @router.post("/risk", summary="FR-013 : risque de dépassement, du plus urgent au moins urgent")
    def risk(body: RiskBody) -> dict:
        def compute() -> dict:
            requests = [
                RiskRequest(
                    parcel_id=item.parcel_id,
                    deadline=_moment(item.deadline, "deadline", "date"),
                    forecast=_moment(item.forecast, "forecast"),
                    **_exposure(item),
                )
                for item in body.parcels
            ]
            return {
                "results": [
                    result.to_record() for result in assess_deadline_risks(requests, active)
                ],
            }

        return _guard(compute)

    @router.post("/unpicked", summary="FR-004 : colis non enlevés au-delà du seuil")
    def unpicked(body: UnpickedBody) -> dict:
        def compute() -> dict:
            parcels = [
                RegisteredParcel(
                    parcel_id=item.parcel_id,
                    registered_at=_moment(item.registered_at, "registered_at", "datetime"),
                    picked_up_at=_moment(item.picked_up_at, "picked_up_at", "datetime"),
                    warehouse=item.warehouse,
                    cancelled=item.cancelled,
                )
                for item in body.parcels
            ]
            as_of = _moment(body.as_of, "as_of", "datetime")
            return unpicked_parcels(parcels, as_of, active).to_record()

        return _guard(compute)

    @router.post("/compliance", summary="FR-023 : respect du SLA par catégorie et indemnités")
    def compliance(body: ComplianceBody) -> dict:
        def compute() -> dict:
            parcels = [
                ComplianceParcel(
                    parcel_id=item.parcel_id,
                    category=item.category,
                    pickup_date=_moment(item.pickup_date, "pickup_date", "date"),
                    deadline=_moment(item.deadline, "deadline", "date"),
                    first_presented_at=_moment(item.first_presented_at, "first_presented_at"),
                    excluded=item.excluded,
                )
                for item in body.parcels
            ]
            entries = [
                IndemnityEntry(item.parcel_id, item.status, item.amount_cents, item.validation)
                for item in body.indemnities
            ]
            return monthly_compliance(
                parcels, month=body.month, as_of=_moment(body.as_of, "as_of"),
                indemnities=entries, policy=active,
            ).to_record()

        return _guard(compute)

    return router
