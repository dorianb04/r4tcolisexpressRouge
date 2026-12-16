"""Human delay-claim instruction; no payment and no external transmission."""

import hashlib
import json
import uuid
from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import or_, select, true
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm.attributes import flag_modified

from parcel_core.access import get_parcel
from parcel_core.app import Caller, Database
from parcel_core.database import (
    Access,
    ClaimCommand,
    ClaimInstruction,
    Constraint,
    ExceptionCase,
    Outbox,
    Parcel,
    ParcelEvent,
    Proof,
    now,
)

router = APIRouter()
NEXT_ACTION = {
    "À instruire": "Le support doit prendre en charge la demande.",
    "En enquête": "Le support rassemble les faits de la demande.",
    "Décision requise": "Une revue humaine de la réponse factuelle est attendue.",
    "Approuvé": "La réponse factuelle est validée ; communication simulée à effectuer.",
    "Réponse simulée": "Réponse disponible en simulation ; résultat encore à confirmer.",
    "Résolution confirmée": "Le demandeur confirme le volet information/livraison ; clôture à vérifier.",
    "Volet factuel clos": (
        "Volet information/livraison clôturé après confirmation du demandeur et preuve de livraison. "
        "Aucune décision d'indemnisation ni renonciation à un droit."
    ),
    "Transmis": "Dossier transmis à décision humaine ; aucune résolution ni indemnité accordée.",
}


class InstructionCommand(BaseModel):
    model_config = ConfigDict(extra="forbid")
    event_id: uuid.UUID
    expected_version: int = Field(ge=0)
    action: Literal["assign", "investigate", "prepare", "approve", "simulate", "close",
                    "escalate", "reopen", "confirm"]
    note: str = Field(min_length=1, max_length=1000)
    due_at: datetime | None = None

    @field_validator("note")
    @classmethod
    def meaningful_note(cls, value):
        if not value.strip():
            raise ValueError("Un motif est requis")
        return value.strip()

    @field_validator("due_at")
    @classmethod
    def aware_due(cls, value):
        if value is not None and value.tzinfo is None:
            raise ValueError("Un fuseau horaire est requis")
        return value


class ResolutionConfirmation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    event_id: uuid.UUID
    expected_version: int = Field(ge=1)
    information_only: bool = Field(
        strict=True, description="Confirmation du seul volet factuel, sans décision financière.",
    )

    @field_validator("information_only")
    @classmethod
    def explicit_confirmation(cls, value):
        if not value:
            raise ValueError("La confirmation explicite du seul volet factuel est requise")
        return value


def scoped_parcels(session, principal):
    # Existing operational roles are global. Claim instruction deliberately requires a grant.
    principal.require("Support", "Tour")
    grants = session.scalars(select(Access).where(Access.subject == principal.subject)).all()
    conditions = []
    for grant in grants:
        if grant.kind == "parcel":
            conditions.append(Parcel.id == grant.resource)
        elif grant.kind == "warehouse":
            conditions.append(Parcel.warehouse == grant.resource)
        elif grant.kind == "tour":
            conditions.append(or_(Parcel.tour == grant.resource, Parcel.last_tour == grant.resource))
    return select(Parcel).where(or_(*conditions) if conditions else False)


def claim_query(session, principal):
    parcels = scoped_parcels(session, principal).with_only_columns(Parcel.id)
    return select(ExceptionCase).where(
        ExceptionCase.parcel_id.in_(parcels),
        ExceptionCase.kind == "Indemnisation",
        ExceptionCase.id == "claim-delay-" + ExceptionCase.parcel_id,
    )


def get_case(session, principal, case_id, *, lock=False):
    query = claim_query(session, principal).where(ExceptionCase.id == case_id)
    if lock:
        query = query.with_hint(ExceptionCase, "WITH (UPDLOCK, HOLDLOCK)", dialect_name="mssql")
    case = session.scalar(query)
    if case is None:
        raise HTTPException(404, "Réclamation introuvable")
    parcel = get_parcel(session, principal, case.parcel_id, lock=lock)
    return case, parcel


def public_progress(session, case):
    instruction = session.get(ClaimInstruction, case.id)
    state = instruction.status if instruction else "À instruire"
    return {
        "id": case.id, "status": state,
        "financial_status": case.status,
        "financial_next_action": case.next_action,
        "next_action": NEXT_ACTION[state],
        "due_at": case.due_at.isoformat() + "Z",
        "response": instruction.published_response if instruction else None,
        "simulated": True,
    }


def facts_for(session, parcel):
    events = session.scalars(select(ParcelEvent).where(
        ParcelEvent.parcel_id == parcel.id,
        ParcelEvent.action.in_(["receive", "inspect", "release", "load", "deliver", "fail",
                                "return", "return-approved", "delay-claim"]),
    ).order_by(ParcelEvent.occurred_at, ParcelEvent.id)).all()
    facts = [{
        "reference": f"parcel:{parcel.id}:v{parcel.version}",
        "kind": "observation", "stage": parcel.stage,
        "reference_eta": parcel.reference_eta.isoformat() + "Z" if parcel.reference_eta else None,
        "contract_due": parcel.contract_due.isoformat() + "Z" if parcel.contract_due else None,
    }]
    for event in events:
        proof = session.get(Proof, event.data["proof_id"]) if event.data.get("proof_id") else None
        verified = bool(
            event.action == "deliver" and proof and proof.parcel_id == parcel.id
            and proof.purpose == "deliver" and proof.used_by == event.id
            and proof.actor == event.actor
        )
        facts.append({
            "reference": f"event:{event.id}", "kind": "observation",
            "action": event.action, "occurred_at": event.occurred_at.isoformat() + "Z",
            "delivery_proof_verified": verified,
            "proof_digest": proof.digest if verified else None,
            "basis": event.data.get("basis") if event.action == "delay-claim" else None,
        })
    for constraint in session.scalars(select(Constraint).where(
        Constraint.parcel_id == parcel.id, Constraint.active == true(),
    ).order_by(Constraint.id)):
        facts.append({"reference": f"constraint:{constraint.id}", "kind": "observation",
                      "active": True, "source": constraint.source})
    return facts


def fingerprint(facts):
    return hashlib.sha256(json.dumps(facts, sort_keys=True).encode()).hexdigest()


def factual_response(parcel, facts):
    references = ", ".join(fact["reference"] for fact in [facts[0], *facts[1:][-2:]])
    return (
        f"RÉPONSE SIMULÉE — rédaction factuelle sans IA. Réclamation de retard : {parcel.id}. "
        f"Dernière étape enregistrée : {parcel.stage}. "
        "Le retard signalé fait l'objet d'une instruction humaine. "
        "L'éligibilité contractuelle et les éventuelles exclusions restent à vérifier. "
        "Aucun remboursement accordé, aucune responsabilité attribuée. "
        f"Sources serveur : {references}."
    )


def summary(session, case):
    instruction = session.get(ClaimInstruction, case.id)
    return {
        **public_progress(session, case), "parcel_id": case.parcel_id,
        "version": instruction.version if instruction else 0,
        "assignee": instruction.assignee if instruction else None,
        "approved_by": instruction.approved_by if instruction else None,
    }


@router.get("/operations/claims")
def list_claims(principal: Caller, session: Database, response: Response):
    response.headers["Cache-Control"] = "no-store"
    return [summary(session, case) for case in session.scalars(
        claim_query(session, principal).order_by(ExceptionCase.created_at, ExceptionCase.id).limit(200)
    )]


@router.get("/operations/claims/{case_id}")
def read_claim(case_id: str, principal: Caller, session: Database, response: Response):
    response.headers["Cache-Control"] = "no-store"
    case, parcel = get_case(session, principal, case_id)
    instruction = session.get(ClaimInstruction, case.id)
    return {
        **summary(session, case), "facts": facts_for(session, parcel),
        "draft": instruction.response if instruction else None,
        "history": [{
            "event_id": command.id, "actor": command.actor, "version": command.version,
            "action": command.payload["action"], "note": command.payload["note"],
            "due_at": command.payload["due_at"],
            "recorded_at": command.recorded_at.isoformat() + "Z",
            "evidence": command.evidence,
        } for command in session.scalars(select(ClaimCommand).where(
            ClaimCommand.case_id == case.id,
        ).order_by(ClaimCommand.version))],
    }


@router.post("/operations/claims/{case_id}/commands")
def instruct_claim(
    case_id: str, body: InstructionCommand, principal: Caller, session: Database,
):
    case, parcel = get_case(session, principal, case_id, lock=True)
    if body.action == "confirm":
        raise HTTPException(403, "Confirmation réservée au demandeur dans son espace client")
    return apply_instruction(session, principal, case, parcel, body)


@router.post("/operations/parcels/{parcel_id}/delay-claim/confirmation")
def confirm_resolution(
    parcel_id: str, body: ResolutionConfirmation, principal: Caller, session: Database,
):
    principal.require("Client", "Sender")
    # A mixed operational/client role must not turn its global read scope into a client grant.
    if not session.get(Access, (principal.subject, "parcel", parcel_id)):
        raise HTTPException(404, "Réclamation introuvable")
    case = session.scalar(select(ExceptionCase).where(
        ExceptionCase.id == f"claim-delay-{parcel_id}",
    ).with_hint(ExceptionCase, "WITH (UPDLOCK, HOLDLOCK)", dialect_name="mssql"))
    opening = session.get(ParcelEvent, f"claim-delay-{parcel_id}")
    if (
        not case or case.kind != "Indemnisation" or case.parcel_id != parcel_id or not opening
        or opening.parcel_id != parcel_id or opening.action != "delay-claim"
        or opening.actor != principal.subject
    ):
        raise HTTPException(404, "Réclamation introuvable")
    parcel = get_parcel(session, principal, parcel_id, lock=True)
    command = InstructionCommand(
        event_id=body.event_id, expected_version=body.expected_version, action="confirm",
        note=(
            "Le demandeur confirme en simulation la résolution du volet information/livraison, "
            "sans décision financière ni renonciation à un droit."
        ),
    )
    return apply_instruction(session, principal, case, parcel, command, customer=True)


def apply_instruction(session, principal, case, parcel, body, *, customer=False):
    case_id = case.id
    payload = body.model_dump(mode="json")
    prior = session.get(ClaimCommand, str(body.event_id))
    if prior:
        if prior.case_id != case_id or prior.actor != principal.subject or prior.payload != payload:
            raise HTTPException(409, "Clé d'idempotence déjà utilisée pour une autre commande")
        return {**prior.result, "duplicate": True}
    instruction = session.get(ClaimInstruction, case.id)
    previous_status = instruction.status if instruction else "À instruire"
    version = instruction.version if instruction else 0
    if body.expected_version != version:
        raise HTTPException(409, "Version périmée ; actualisez la réclamation")
    if body.action == "assign":
        if instruction or case.status != "À instruire":
            raise HTTPException(409, "Réclamation déjà attribuée")
        instruction = ClaimInstruction(
            id=case.id, assignee=principal.subject, status="En enquête",
            next_action=NEXT_ACTION["En enquête"], response=None,
        )
    elif not instruction:
        raise HTTPException(409, "Attribuer la réclamation avant son instruction")
    elif customer and body.action == "confirm":
        pass
    elif body.action == "approve":
        principal.require("Tour")
        if principal.subject == instruction.assignee:
            raise HTTPException(403, "La revue doit être effectuée par une autre personne habilitée")
    elif instruction.assignee != principal.subject:
        raise HTTPException(403, "Action réservée au responsable de cette réclamation")

    transitions = {
        "assign": ({"À instruire"}, "En enquête"),
        "investigate": (
            {"En enquête", "Décision requise", "Approuvé", "Réponse simulée", "Résolution confirmée"},
            "En enquête",
        ),
        "prepare": ({"En enquête"}, "Décision requise"),
        "approve": ({"Décision requise"}, "Approuvé"),
        "simulate": ({"Approuvé"}, "Réponse simulée"),
        "confirm": ({"Réponse simulée"}, "Résolution confirmée"),
        "close": ({"Résolution confirmée"}, "Volet factuel clos"),
        "escalate": (
            {"En enquête", "Décision requise", "Approuvé", "Réponse simulée", "Résolution confirmée"},
            "Transmis",
        ),
        "reopen": ({"Volet factuel clos", "Transmis"}, "En enquête"),
    }
    allowed, target = transitions[body.action]
    if previous_status not in allowed:
        raise HTTPException(409, "Transition impossible depuis cet état")
    if body.action in {"assign", "investigate", "escalate", "reopen"}:
        if body.due_at is None or body.due_at.astimezone(UTC).replace(tzinfo=None) <= now():
            raise HTTPException(422, "Prochaine échéance future explicite requise")
        case.due_at = body.due_at.astimezone(UTC).replace(tzinfo=None)
    elif body.due_at is not None:
        raise HTTPException(422, "Cette commande ne modifie pas l'échéance")

    with session.no_autoflush:
        facts = facts_for(session, parcel)
    if body.action in {"approve", "simulate", "confirm", "close"} and (
        not instruction.response or instruction.response["fingerprint"] != fingerprint(facts)
    ):
        raise HTTPException(409, "Les faits ont changé ; reprendre l'enquête et la revue")
    if body.action == "prepare":
        instruction.response = {
            "text": factual_response(parcel, facts), "fingerprint": fingerprint(facts),
            "facts": facts, "author": principal.subject, "simulated": True,
        }
    if body.action == "approve":
        instruction.approved_by = principal.subject
    if body.action == "simulate":
        if not instruction.approved_by:
            raise HTTPException(409, "Revue humaine requise")
        instruction.published_response = instruction.response["text"]
    if body.action in {"confirm", "close"} and (
        parcel.stage != "Livré"
        or not any(f.get("delivery_proof_verified") for f in facts)
        or any(f.get("active") for f in facts)
    ):
        raise HTTPException(409, "Résolution interdite sans livraison et preuve confirmées")
    if body.action in {"investigate", "reopen"}:
        instruction.response = None
        instruction.approved_by = None
    instruction.status = target
    instruction.next_action = NEXT_ACTION[target]
    case.owner = instruction.assignee
    if body.action in {"close", "escalate"}:
        case.status = "Décision requise"
    case.next_action = "Faire instruire humainement l'indemnisation ; aucune décision financière prise."
    # Touch the versioned row even when only the shared exception state changes.
    flag_modified(instruction, "response")
    try:
        session.add(instruction)
        session.flush()
        result = {"id": case.id, "version": instruction.version, "status": target,
                  "financial_status": case.status}
        session.add(ClaimCommand(
            id=str(body.event_id), case_id=case.id, actor=principal.subject,
            version=instruction.version, payload=payload, result=result,
            evidence={
                "facts": facts, "draft": instruction.response,
                "approved_by": instruction.approved_by,
                "published_response": instruction.published_response,
                "from_status": previous_status, "to_status": target,
                "financial_status": case.status,
                "assignee": instruction.assignee, "due_at": case.due_at.isoformat() + "Z",
            },
        ))
        session.add(Outbox(
            id=str(uuid.uuid4()), kind="delay.claim.changed",
            payload={"case_id": case.id, "parcel_id": parcel.id,
                     "version": instruction.version, "status": target, "simulated": True},
        ))
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(409, "Commande concurrente ; actualisez puis réessayez") from exc
    return {**result, "duplicate": False}
