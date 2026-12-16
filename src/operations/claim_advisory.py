"""P16 technical simulations only: immutable private audit, never financial authority.

The operational projection has no invoice, customer profile or confirmed exclusion register.
Missing facts can only be simulated; neither the rule's ``due`` nor its EUR 20 threshold
authorizes payment, a customer promise, or a P15 transition.
"""

import uuid
from datetime import UTC, date, datetime
from typing import Literal

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from operations.claims import facts_for, fingerprint, get_case
from parcel_core.app import Caller, Database
from parcel_core.database import (
    ClaimAdvisory,
    ClaimInstruction,
    Constraint,
    ParcelEvent,
    Proof,
    now,
)
from r4t_rules.api import DeadlineBody, _deadline_request
from r4t_rules.calendar import local_day
from r4t_rules.codes import EXCLUSION_LABELS, FIELD_LABELS, PROFILE_LABELS
from r4t_rules.deadline import compute_deadline
from r4t_rules.indemnity import IndemnityRequest, evaluate_indemnity
from r4t_rules.policy import default_policy

router = APIRouter()
WARNING = (
    "AVIS TECHNIQUE SIMULÉ — aucune décision financière, aucun accord client, aucun paiement. "
    "Le seuil de 20 EUR et le statut technique « due » ne donnent aucune autorisation. "
    "La clôture factuelle P15 ne vaut jamais renonciation à indemnisation."
)
LABELS = {
    **FIELD_LABELS, "transport_price_cents": "prix du transport HT en centimes EUR",
    "key_account": "appartenance grand compte explicite",
    "exclusions": "exclusions explicitement examinées (aucune ou motifs simulés)",
    "deadline_inputs": "faits simulés pour calculer la date SLA",
}


class Simulation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    deadline: date | None = None
    deadline_inputs: DeadlineBody | None = None
    first_presented_at: datetime | None = None
    first_attempt_result: Literal[
        "delivered", "absent", "refused", "access_impossible", "wrong_address", "damaged", "other",
    ] | None = None
    delivered_at: datetime | None = None
    transport_price_cents: int | None = Field(default=None, strict=True, ge=0, le=100_000_000)
    sender_kind: Literal["individual", "business"] | None = None
    recipient_kind: Literal["individual", "business"] | None = None
    key_account: bool | None = Field(default=None, strict=True)
    client_parcels_last_12_months: int | None = Field(
        default=None, strict=True, ge=0, le=10_000_000,
    )
    payer: Literal["sender", "recipient"] | None = None
    exclusions: list[Literal[
        "force_majeure", "address_issue", "recipient_absent_or_refused", "customs_hold",
        "non_compliant_packaging", "delivery_change_requested",
    ]] | None = Field(default=None, max_length=6)

    @model_validator(mode="after")
    def unambiguous(self):
        if self.deadline is not None and self.deadline_inputs is not None:
            raise ValueError("Choisir une date SLA simulée OU ses faits de calcul")
        for value in (self.first_presented_at, self.delivered_at):
            if value is not None and value.tzinfo is None:
                raise ValueError("Les dates simulées doivent porter un fuseau horaire")
        if self.exclusions is not None and len(set(self.exclusions)) != len(self.exclusions):
            raise ValueError("Les exclusions doivent être uniques")
        if self.deadline_inputs and (
            self.deadline_inputs.parcel_id is not None or self.deadline_inputs.suspensions
        ):
            raise ValueError("Colis imposé par le dossier ; suspensions non instruites dans cet avis")
        return self


class AdvisoryCommand(BaseModel):
    model_config = ConfigDict(extra="forbid")
    event_id: uuid.UUID
    expected_version: int = Field(strict=True, ge=0)
    expected_snapshot: str = Field(pattern=r"^[a-f0-9]{64}$")
    simulated: bool = Field(strict=True)
    simulation: Simulation = Field(default_factory=Simulation)

    @field_validator("simulated")
    @classmethod
    def simulation_only(cls, value):
        if not value:
            raise ValueError("Seule une simulation technique explicite est autorisée")
        return value


def moment(value):
    return value.replace(tzinfo=UTC).isoformat() if value is not None else None


def snapshot_for(session, case, parcel, policy):
    instruction = session.get(ClaimInstruction, case.id)
    events = session.scalars(select(ParcelEvent).where(
        ParcelEvent.parcel_id == parcel.id,
    ).order_by(ParcelEvent.occurred_at, ParcelEvent.id)).all()
    proofs = {proof.id: proof for proof in session.scalars(select(Proof).where(
        Proof.parcel_id == parcel.id,
    ))}
    values, provenance = {}, {}

    def sourced(name, value, reference):
        values[name] = value
        provenance[name] = {"kind": "server_observation", "reference": reference}

    if parcel.contract_due is not None:
        day, _ = local_day(parcel.contract_due.replace(tzinfo=UTC), policy.calendar.tz)
        sourced("deadline", day.isoformat(), f"parcel:{parcel.id}:v{parcel.version}:contract_due")
    first_attempt_seen = False
    for event in events:
        if event.action == "delay-claim" and event.id == case.id:
            sourced("claim_received_at", moment(event.recorded_at), f"event:{event.id}:recorded_at")
        proof = proofs.get(event.data.get("proof_id"))
        verified = (
            event.action in {"deliver", "fail"} and proof and proof.parcel_id == parcel.id
            and proof.purpose == event.action and proof.used_by == event.id
            and proof.actor == event.actor
        )
        if event.action in {"deliver", "fail"} and not first_attempt_seen:
            first_attempt_seen = True
            if verified:
                sourced("first_presented_at", moment(event.occurred_at), f"event:{event.id}")
                if event.action == "deliver":
                    sourced("first_attempt_result", "delivered", f"event:{event.id}:action")
        if verified and event.action == "deliver" and "delivered_at" not in values:
            sourced("delivered_at", moment(event.occurred_at), f"event:{event.id}")
    parcel_values = {column.name: getattr(parcel, column.name) for column in parcel.__table__.columns}
    material = {
        "parcel": {name: moment(value) if isinstance(value, datetime) else value
                   for name, value in parcel_values.items()},
        "claim_version": instruction.version if instruction else 0,
        "claim_status": case.status,
        "events": [{"id": event.id, "action": event.action, "actor": event.actor,
                    "occurred_at": moment(event.occurred_at),
                    "recorded_at": moment(event.recorded_at), "digest": fingerprint(event.data)}
                   for event in events],
        "proofs": [{"id": proof.id, "actor": proof.actor, "purpose": proof.purpose,
                    "used_by": proof.used_by, "digest": proof.digest}
                   for proof in sorted(proofs.values(), key=lambda item: item.id)],
        "constraints": [{"id": item.id, "active": item.active, "source": item.source,
                         "reason_digest": fingerprint(item.reason)}
                        for item in session.scalars(select(Constraint).where(
                            Constraint.parcel_id == parcel.id,
                        ).order_by(Constraint.id))],
        "policy_digest": fingerprint(policy.document()),
    }
    return {
        "fingerprint": fingerprint(material), "captured_at": moment(now()),
        "parcel_version": parcel.version,
        "claim_version": material["claim_version"], "material": material,
        "values": values, "provenance": provenance, "facts": facts_for(session, parcel),
        "dates": {
            "reference_eta": moment(parcel.reference_eta),
            "desired_delivery": None, "initial_accepted_commitment": None,
            "recorded_contract_due": moment(parcel.contract_due),
            "note": "ETA estimée, souhait, engagement initial et date SLA sont distincts. "
                    "Les deux premiers engagements absents ne sont pas reconstruits depuis l'ETA.",
        },
    }


def policy_info(policy):
    return {
        "version": policy.policy_version, "digest": fingerprint(policy.document()),
        "calendar": policy.document()["calendar"],
        "covered_years": sorted(policy.calendar.covered_years),
        "source": policy.document()["source"],
        "rules": policy.document()["indemnity"],
        "rounding": "Centimes EUR HT ; demi-centime vers le haut ; plafond tronqué au centime.",
        "price_basis": "Prix saisi en simulation seulement ; aucune facture validée disponible. "
                       "La grille fictive n'est jamais utilisée comme prix du dossier.",
    }


def project(advisory, current):
    stale = advisory.result["snapshot"]["fingerprint"] != current["fingerprint"]
    return {**advisory.result, "stale": stale,
            "freshness": "Périmé — relire et recalculer" if stale else "Instantané courant"}


@router.get("/operations/claims/{case_id}/advisories")
def read_advisories(case_id: str, principal: Caller, session: Database, response: Response):
    response.headers["Cache-Control"] = "no-store"
    case, parcel = get_case(session, principal, case_id)
    policy = default_policy()
    snapshot = snapshot_for(session, case, parcel, policy)
    history = session.scalars(select(ClaimAdvisory).where(
        ClaimAdvisory.case_id == case.id,
    ).order_by(ClaimAdvisory.recorded_at.desc(), ClaimAdvisory.id.desc()).limit(100)).all()
    return {
        "warning": WARNING, "snapshot": snapshot, "policy": policy_info(policy),
        "field_labels": LABELS, "profile_labels": PROFILE_LABELS,
        "exclusion_labels": EXCLUSION_LABELS,
        "history": [project(item, snapshot) for item in history],
        "history_limit": 100,
    }


@router.post("/operations/claims/{case_id}/advisories")
def calculate_advisory(
    case_id: str, body: AdvisoryCommand, principal: Caller, session: Database, response: Response,
):
    response.headers["Cache-Control"] = "no-store"
    case, parcel = get_case(session, principal, case_id, lock=True)
    policy = default_policy()
    snapshot = snapshot_for(session, case, parcel, policy)
    payload = body.model_dump(mode="json")
    prior = session.get(ClaimAdvisory, str(body.event_id))
    if prior:
        if prior.case_id != case.id or prior.actor != principal.subject or prior.payload != payload:
            raise HTTPException(409, "Clé d'idempotence déjà utilisée pour un autre avis")
        return {**project(prior, snapshot), "duplicate": True}
    if (
        snapshot["claim_version"] != body.expected_version
        or snapshot["fingerprint"] != body.expected_snapshot
    ):
        raise HTTPException(409, "Instantané périmé ; relire les faits avant de recalculer")

    simulated = body.simulation.model_dump(mode="json", exclude_none=True)
    values, provenance = dict(snapshot["values"]), dict(snapshot["provenance"])
    deadline_record = None
    for name in simulated:
        if name in values or (name == "deadline_inputs" and "deadline" in values):
            raise HTTPException(422, f"{name} : un fait serveur disponible ne peut être remplacé")
    for name, value in simulated.items():
        if name == "deadline_inputs":
            continue
        values[name] = value
        provenance[name] = {"kind": "simulation", "reference": f"advisory:{body.event_id}:{name}"}
    try:
        if body.simulation.deadline_inputs is not None:
            parcel_body = body.simulation.deadline_inputs.model_copy(update={"parcel_id": parcel.id})
            computed = compute_deadline(_deadline_request(parcel_body), policy)
            deadline_record = computed.to_record()
            if computed.deadline:
                values["deadline"] = computed.deadline.isoformat()
                values["base_deadline"] = computed.base_deadline.isoformat()
                provenance["deadline"] = {
                    "kind": "simulation", "reference": f"advisory:{body.event_id}:deadline_inputs",
                }
        required = (
            "deadline", "first_presented_at", "first_attempt_result", "delivered_at",
            "claim_received_at", "transport_price_cents", "sender_kind", "recipient_kind",
            "key_account", "client_parcels_last_12_months", "payer", "exclusions",
        )
        missing = [name for name in required if name not in values]
        if deadline_record:
            missing += deadline_record["outcome"]["missing"]
        record = None
        if not missing:
            facts = dict(values)
            for name in ("deadline", "base_deadline"):
                if name in facts:
                    facts[name] = date.fromisoformat(facts[name])
            for name in ("first_presented_at", "delivered_at", "claim_received_at"):
                facts[name] = datetime.fromisoformat(facts[name])
            if facts["delivered_at"] < facts["first_presented_at"]:
                raise ValueError("La livraison ne peut précéder la première présentation")
            record = evaluate_indemnity(
                IndemnityRequest(parcel_id=parcel.id, **facts), policy,
            ).to_record()
            missing += record["outcome"]["missing"]
    except (ValueError, TypeError) as exc:
        raise HTTPException(422, str(exc)) from exc

    result = {
        "id": str(body.event_id), "case_id": case.id, "actor": principal.subject,
        "recorded_at": moment(now()), "simulated": True, "advisory_only": True,
        "warning": WARNING, "financial_decision": "À instruire" if missing else "Décision requise",
        "status": "incomplete" if missing else "calculated",
        "missing": list(dict.fromkeys(missing)),
        "authoritative_missing": [name for name in required if name not in snapshot["values"]],
        "financial_evidence_status": "incomplete",
        "snapshot": snapshot, "simulation": simulated, "inputs": values, "provenance": provenance,
        "policy": policy_info(policy), "deadline": deadline_record, "indemnity": record,
    }
    # SQL Server serializes with the parcel/case locks. Recheck also detects changes when
    # running the same adapter against local SQLite fixtures, which have no row locks.
    session.expire_all()
    current_case, current_parcel = get_case(session, principal, case_id, lock=True)
    current_snapshot = snapshot_for(session, current_case, current_parcel, policy)
    if current_snapshot["fingerprint"] != snapshot["fingerprint"]:
        raise HTTPException(409, "Faits modifiés pendant le calcul ; actualisez puis recalculez")
    advisory = ClaimAdvisory(
        id=str(body.event_id), case_id=case.id, actor=principal.subject, payload=payload, result=result,
    )
    session.add(advisory)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(409, "Avis concurrent ; rejouer la même clé ou actualiser") from exc
    session.expire_all()
    current_case, current_parcel = get_case(session, principal, case_id)
    current = snapshot_for(session, current_case, current_parcel, default_policy())
    return {**project(advisory, current), "duplicate": False}
