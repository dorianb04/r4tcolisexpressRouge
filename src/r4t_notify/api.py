"""Optional FastAPI router: pure computations only, no database, no secret, no sending.

Mount with ``app.include_router(build_router(dependencies=[Depends(authenticate)]))``; the
host authenticates callers and keeps the offers it issued. Responses carry masked addresses
only and validation errors never echo the submitted values. Delivering the planned
messages stays with the host, through ``SimulatedChannel``.
"""

import re
from collections.abc import Sequence
from datetime import UTC, date, datetime

from fastapi import APIRouter, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from .events import AttemptResult, EtaChange, ForecastChange, UnknownOutcome, parse_outcome
from .options import propose_options
from .policy import default_policy
from .recipients import Party
from .rules import handle_choice, plan_attempt, plan_eta_change, plan_forecast_change

_SAFE_LOCATION = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,39}")


def _location(parts) -> list:
    return [
        part if isinstance(part, int) or (isinstance(part, str) and _SAFE_LOCATION.fullmatch(part))
        else "?"
        for part in parts
    ]


class RedactedValidationRoute(APIRoute):
    """422 responses list the location and type of each error, never the rejected value."""

    def get_route_handler(self):
        handler = super().get_route_handler()

        async def redacted(request):
            try:
                return await handler(request)
            except RequestValidationError as exc:
                return JSONResponse(status_code=422, content={"detail": [
                    {"loc": _location(error.get("loc", ())), "type": error.get("type"),
                     "msg": "Valeur refusée."}
                    for error in exc.errors()
                ]})

        return redacted


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PartyIn(_Strict):
    email: str | None = Field(default=None, max_length=320)
    phone: str | None = Field(default=None, max_length=40)


class ForecastChangeIn(_Strict):
    parcel_id: str = Field(min_length=1, max_length=160)
    event_id: str = Field(min_length=1, max_length=160)
    new_date: date
    previous_date: date | None = None
    occurred_at: AwareDatetime
    reason: str = Field(default="replanification", max_length=40)
    incident_id: str | None = Field(default=None, max_length=160)
    decision_ref: str | None = Field(default=None, max_length=160)
    validated_by: str | None = Field(default=None, max_length=120)
    recipient: PartyIn
    sender: PartyIn | None = None
    candidate_dates: list[date] = Field(default_factory=list, max_length=31)
    warehouse: str | None = Field(default=None, max_length=120)
    now: AwareDatetime | None = None


class EtaChangeIn(_Strict):
    parcel_id: str = Field(min_length=1, max_length=160)
    event_id: str = Field(min_length=1, max_length=160)
    new_eta: AwareDatetime
    reference_eta: AwareDatetime | None = None
    occurred_at: AwareDatetime
    fresh: bool = True
    recipient: PartyIn
    now: AwareDatetime | None = None


class OptionsIn(_Strict):
    parcel_id: str = Field(min_length=1, max_length=160)
    event_id: str = Field(min_length=1, max_length=160)
    outcome: str = Field(min_length=1, max_length=60)
    occurred_at: AwareDatetime
    warehouse: str | None = Field(default=None, max_length=120)
    candidate_dates: list[date] = Field(default_factory=list, max_length=31)
    now: AwareDatetime | None = None


class AttemptIn(OptionsIn):
    recipient: PartyIn
    sender: PartyIn | None = None


class ChoiceIn(_Strict):
    offer: dict
    option_id: str = Field(min_length=1, max_length=80)
    access_instructions: str | None = Field(default=None, max_length=2000)
    already_chosen: str | None = Field(default=None, max_length=80)
    recipient: PartyIn
    sender: PartyIn | None = None
    now: AwareDatetime | None = None


def _parties(body) -> tuple[Party, Party | None]:
    recipient = Party("recipient", email=body.recipient.email, phone=body.recipient.phone)
    sender_in = getattr(body, "sender", None)
    sender = Party("sender", email=sender_in.email, phone=sender_in.phone) if sender_in else None
    return recipient, sender


def _refused(exc: Exception) -> HTTPException:
    if isinstance(exc, UnknownOutcome):
        return HTTPException(422, str(exc))
    return HTTPException(422, "Requête refusée : données invalides.")


def build_router(dependencies: Sequence = (), *, policy=None) -> APIRouter:
    """Router factory; ``dependencies`` lets the host add its authentication and roles."""
    router = APIRouter(
        prefix="/notifications", tags=["Notifications simulées"],
        dependencies=list(dependencies), route_class=RedactedValidationRoute,
    )

    def active():
        return policy or default_policy()

    def clock(value):
        return value or datetime.now(UTC)

    @router.get("/policy")
    def read_policy():
        return active().summary()

    @router.post("/forecast-changes")
    def forecast_change(body: ForecastChangeIn):
        rules = active()
        recipient, sender = _parties(body)
        try:
            change = ForecastChange(
                parcel_id=body.parcel_id, event_id=body.event_id, new_date=body.new_date,
                previous_date=body.previous_date, occurred_at=body.occurred_at,
                reason=body.reason, incident_id=body.incident_id,
                decision_ref=body.decision_ref, validated_by=body.validated_by,
            )
            plan = plan_forecast_change(
                change, recipient=recipient, sender=sender, now=clock(body.now), policy=rules,
                candidate_dates=body.candidate_dates, warehouse=body.warehouse,
            )
        except (TypeError, ValueError) as exc:
            raise _refused(exc) from exc
        return plan.to_dict(rules)

    @router.post("/eta-changes")
    def eta_change(body: EtaChangeIn):
        rules = active()
        recipient, _ = _parties(body)
        try:
            change = EtaChange(
                parcel_id=body.parcel_id, event_id=body.event_id, new_eta=body.new_eta,
                reference_eta=body.reference_eta, occurred_at=body.occurred_at,
                fresh=body.fresh,
            )
            plan = plan_eta_change(change, recipient=recipient, now=clock(body.now),
                                   policy=rules)
        except (TypeError, ValueError) as exc:
            raise _refused(exc) from exc
        return plan.to_dict(rules)

    @router.post("/attempts")
    def attempt(body: AttemptIn):
        rules = active()
        recipient, sender = _parties(body)
        try:
            result = AttemptResult(
                parcel_id=body.parcel_id, event_id=body.event_id,
                outcome=parse_outcome(body.outcome, rules), occurred_at=body.occurred_at,
                warehouse=body.warehouse,
            )
            plan = plan_attempt(
                result, recipient=recipient, sender=sender, now=clock(body.now), policy=rules,
                candidate_dates=body.candidate_dates,
            )
        except (TypeError, ValueError) as exc:
            raise _refused(exc) from exc
        return plan.to_dict(rules)

    @router.post("/options")
    def options(body: OptionsIn):
        rules = active()
        try:
            result = AttemptResult(
                parcel_id=body.parcel_id, event_id=body.event_id,
                outcome=parse_outcome(body.outcome, rules), occurred_at=body.occurred_at,
                warehouse=body.warehouse,
            )
            decision = propose_options(result, now=clock(body.now), policy=rules,
                                       candidate_dates=body.candidate_dates)
        except (TypeError, ValueError) as exc:
            raise _refused(exc) from exc
        return {
            "offer": decision.offer.to_dict(rules) if decision.offer else None,
            "handoff": decision.handoff,
            "record": decision.record.to_record(),
        }

    @router.post("/choices")
    def choice(body: ChoiceIn):
        rules = active()
        recipient, sender = _parties(body)
        try:
            result, plan = handle_choice(
                body.offer, body.option_id, recipient=recipient, sender=sender,
                now=clock(body.now), policy=rules,
                access_instructions=body.access_instructions,
                already_chosen=body.already_chosen,
            )
        except (TypeError, ValueError) as exc:
            raise _refused(exc) from exc
        return {"result": result.to_dict(rules), "plan": plan.to_dict(rules)}

    return router
