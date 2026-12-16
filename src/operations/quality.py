"""Private, partial human quality cycle; never releases operational constraints."""

import uuid
from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from operations.claims import scoped_parcels
from parcel_core.app import Caller, Database, logger
from parcel_core.database import Parcel, ParcelEvent, Proof, QualityCase, QualityCommand

router = APIRouter()
LIMITS = (
    "Démonstration privée et partielle. Rôles d'organisation uniquement, sans délégation "
    "qualité légale. Obligations, conformité réglementaire et assurance : à instruire. "
    "Critère et échéance déclarés par un humain, pas une règle réglementaire. "
    "Aucun confinement physique, mouvement, notification, paiement ou levée de blocage. "
    "Clôture locale du dossier qualité seulement ; colis et réclamations restent inchangés."
)


class StrictBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    @field_validator("*")
    @classmethod
    def meaningful_strings(cls, value):
        if isinstance(value, str) and (not value.strip() or value != value.strip()):
            raise ValueError("Texte non vide sans espaces en bordure requis")
        return value


class Source(StrictBody):
    kind: Literal["parcel", "event", "proof"]
    id: str = Field(min_length=1, max_length=120)


class CreateCase(StrictBody):
    event_id: uuid.UUID
    expected_version: int = Field(strict=True, ge=0, le=0)
    parcel_id: str = Field(min_length=1, max_length=80)
    source: Source
    finding: str = Field(min_length=1, max_length=1000)
    scope: str = Field(min_length=1, max_length=500)
    owner: str = Field(min_length=1, max_length=120)
    next_action: str = Field(min_length=1, max_length=500)
    due_at: datetime

    @field_validator("due_at")
    @classmethod
    def aware_time(cls, value):
        if value.tzinfo is None:
            raise ValueError("Un fuseau horaire est requis")
        return value.astimezone(UTC)


class Command(StrictBody):
    event_id: uuid.UUID
    expected_version: int = Field(strict=True, ge=1)
    action: Literal["investigate", "plan", "execute", "verify", "close", "reopen"]
    note: str = Field(min_length=1, max_length=1000)
    next_action: str = Field(min_length=1, max_length=500)
    hypothesis: str | None = Field(default=None, min_length=1, max_length=1000)
    corrective_action: str | None = Field(default=None, min_length=1, max_length=1000)
    criterion: str | None = Field(default=None, min_length=1, max_length=1000)
    evidence: Source | None = None
    outcome: Literal["unknown", "failed", "passed"] | None = None

    @model_validator(mode="after")
    def action_fields(self):
        required = {
            "investigate": {"hypothesis"}, "plan": {"corrective_action", "criterion"},
            "execute": {"evidence"}, "verify": {"evidence", "outcome"},
            "close": set(), "reopen": set(),
        }[self.action]
        optional = {"hypothesis", "corrective_action", "criterion", "evidence", "outcome"}
        supplied = self.model_fields_set & optional
        if supplied != required or any(getattr(self, field) is None for field in required):
            raise ValueError("Champs spécifiques requis uniquement pour cette action")
        if self.evidence and self.evidence.kind == "parcel":
            raise ValueError("Événement ou preuve serveur requis pour le traitement et le contrôle")
        return self


def parcel_for(session, principal, parcel_id, *, lock=False):
    query = scoped_parcels(session, principal).where(Parcel.id == parcel_id)
    if lock:
        query = query.with_hint(Parcel, "WITH (UPDLOCK, HOLDLOCK)", dialect_name="mssql")
    parcel = session.scalar(query)
    if parcel is None:
        raise HTTPException(404, "Dossier ou source hors périmètre")
    return parcel


def source_snapshot(session, parcel, source):
    if source.kind == "parcel" and source.id == parcel.id:
        return {"kind": "parcel", "id": parcel.id, "version": parcel.version,
                "stage": parcel.stage, "condition": parcel.condition}
    if source.kind == "event":
        event = session.get(ParcelEvent, source.id)
        if event and event.parcel_id == parcel.id:
            return {"kind": "event", "id": event.id, "action": event.action,
                    "actor": event.actor, "occurred_at": event.occurred_at.isoformat() + "Z",
                    "recorded_at": event.recorded_at.isoformat() + "Z",
                    "condition": event.data.get("condition"),
                    "note": event.data.get("note")}
    if source.kind == "proof":
        proof = session.get(Proof, source.id)
        if proof and proof.parcel_id == parcel.id:
            return {"kind": "proof", "id": proof.id, "digest": proof.digest,
                    "actor": proof.actor, "purpose": proof.purpose,
                    "created_at": proof.created_at.isoformat() + "Z"}
    raise HTTPException(404, "Dossier ou source hors périmètre")


def case_for(session, principal, case_id, *, lock=False):
    # The strict grant query is reapplied even for an idempotent replay.
    visible = scoped_parcels(session, principal).with_only_columns(Parcel.id)
    query = select(QualityCase).where(
        QualityCase.id == case_id, QualityCase.parcel_id.in_(visible),
    )
    if lock:
        query = query.with_hint(QualityCase, "WITH (UPDLOCK, HOLDLOCK)", dialect_name="mssql")
    case = session.scalar(query)
    if case is None:
        raise HTTPException(404, "Dossier ou source hors périmètre")
    parcel = parcel_for(session, principal, case.parcel_id, lock=lock)
    source_snapshot(session, parcel, Source(kind=case.source["kind"], id=case.source["id"]))
    for key in ["execution_evidence", "verification_evidence"]:
        evidence = case.cycle.get(key)
        if evidence:
            source_snapshot(session, parcel, Source(kind=evidence["kind"], id=evidence["id"]))
    return case, parcel


def summary(case):
    return {
        "id": case.id, "parcel_id": case.parcel_id, "version": case.version,
        "status": case.status, "owner": case.owner, "next_action": case.next_action,
        "due_at": case.due_at.isoformat() + "Z",
        "created_at": case.created_at.isoformat() + "Z",
    }


def prior_result(session, principal, case_id, payload):
    prior = session.get(QualityCommand, payload["event_id"])
    if prior is None:
        return None
    if prior.actor != principal.subject or prior.case_id != case_id or prior.payload != payload:
        raise HTTPException(409, "Clé d'idempotence déjà utilisée pour une autre commande")
    return {**prior.result, "duplicate": True}


def refuse(principal, case, body, status, reason):
    logger.warning(
        "Quality decision refused actor=%s case=%s version=%s expected_version=%s "
        "action=%s at=%s reason=%s",
        principal.subject, case.id, case.version, body.expected_version, body.action,
        datetime.now(UTC).isoformat(), reason,
    )
    raise HTTPException(status, reason)


def save(session, principal, case, payload, evidence):
    try:
        session.flush()
        result = {"id": case.id, "version": case.version, "status": case.status, "duplicate": False}
        session.add(QualityCommand(
            id=payload["event_id"], case_id=case.id, actor=principal.subject,
            version=case.version, payload=payload, evidence=evidence, result=result,
        ))
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(409, "Commande concurrente ; relire et rejouer la même clé") from exc
    return result


@router.get("/operations/quality/cases")
def list_cases(
    principal: Caller, session: Database, response: Response,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=10000),
):
    response.headers["Cache-Control"] = "no-store"
    parcels = scoped_parcels(session, principal).with_only_columns(Parcel.id)
    cases = session.scalars(select(QualityCase).where(
        QualityCase.parcel_id.in_(parcels),
    ).order_by(QualityCase.created_at.desc(), QualityCase.id).offset(offset).limit(limit)).all()
    for case in cases:
        case_for(session, principal, case.id)
    return {"items": [summary(case) for case in cases], "limit": limit, "offset": offset}


@router.post("/operations/quality/cases")
def create_case(body: CreateCase, principal: Caller, session: Database):
    parcel = parcel_for(session, principal, body.parcel_id, lock=True)
    source = source_snapshot(session, parcel, body.source)
    payload = body.model_dump(mode="json")
    case_id = str(body.event_id)
    prior = prior_result(session, principal, case_id, payload)
    if prior:
        case_for(session, principal, case_id)
        return prior
    case = QualityCase(
        id=case_id, parcel_id=parcel.id, source=source, finding=body.finding,
        scope=body.scope, owner=body.owner, next_action=body.next_action,
        due_at=body.due_at.replace(tzinfo=None), created_by=principal.subject,
    )
    session.add(case)
    return save(session, principal, case, payload, source)


@router.get("/operations/quality/cases/{case_id}")
def read_case(case_id: uuid.UUID, principal: Caller, session: Database, response: Response):
    response.headers["Cache-Control"] = "no-store"
    case, parcel = case_for(session, principal, str(case_id))
    history = session.scalars(select(QualityCommand).where(
        QualityCommand.case_id == case.id,
    ).order_by(QualityCommand.version).limit(200)).all()
    for command in history:
        reference = command.payload.get("evidence")
        if reference:
            source_snapshot(session, parcel, Source.model_validate(reference))
    return {
        **summary(case), "source": case.source, "finding": case.finding, "scope": case.scope,
        "cycle": case.cycle, "limits": LIMITS, "compliance_status": "À instruire",
        "available_evidence": [
            source_snapshot(session, parcel, Source(kind=kind, id=entry.id))
            for kind, model in [("event", ParcelEvent), ("proof", Proof)]
            for entry in session.scalars(select(model).where(
                model.parcel_id == parcel.id,
            ).order_by(model.id).limit(100))
        ],
        "history": [{
            "event_id": command.id, "actor": command.actor, "version": command.version,
            "payload": command.payload, "evidence": command.evidence,
            "recorded_at": command.recorded_at.isoformat() + "Z",
        } for command in history],
    }


@router.post("/operations/quality/cases/{case_id}/commands")
def command_case(case_id: uuid.UUID, body: Command, principal: Caller, session: Database):
    case, parcel = case_for(session, principal, str(case_id), lock=True)
    payload = body.model_dump(mode="json")
    prior = prior_result(session, principal, case.id, payload)
    if prior:
        return prior
    if case.version != body.expected_version:
        refuse(principal, case, body, 409, "Version périmée ; actualisez le dossier")
    if case.version >= 200:
        refuse(principal, case, body, 409, "Limite de 200 traces atteinte ; instruction humaine requise")
    evidence = source_snapshot(session, parcel, body.evidence) if body.evidence else {}
    cycle = dict(case.cycle)
    if body.action == "investigate" and case.status in {"reported", "investigating"}:
        cycle["hypothesis"] = body.hypothesis
        case.status = "investigating"
    elif body.action == "plan" and case.status == "investigating":
        cycle.update(corrective_action=body.corrective_action, criterion=body.criterion,
                     planned_by=principal.subject, planned_version=case.version + 1)
        case.status = "planned"
    elif body.action == "execute" and case.status == "planned":
        cycle.update(executed_by=principal.subject, execution_evidence=evidence,
                     execution_note=body.note)
        case.status = "executed"
    elif body.action == "verify" and case.status == "executed":
        if principal.subject == cycle["executed_by"]:
            refuse(principal, case, body, 403, "Contrôleur distinct de l'auteur de l'action requis en démo")
        cycle.update(outcome=body.outcome, verified_by=principal.subject,
                     verification_evidence=evidence, verification_note=body.note)
        case.status = {
            "unknown": "executed", "failed": "verification_failed", "passed": "verified",
        }[body.outcome]
    elif body.action == "close" and case.status == "verified":
        if principal.subject != cycle["verified_by"]:
            refuse(principal, case, body, 403, "Clôture locale réservée au contrôleur de ce résultat")
        case.status = "closed"
    elif body.action == "reopen":
        cycle = {"reopened_from": case.status, "reason": body.note}
        case.status = "investigating"
    else:
        refuse(principal, case, body, 409, "Transition refusée : cause, action puis efficacité vérifiée requises")
    if body.action == "plan" and not cycle.get("hypothesis"):
        refuse(principal, case, body, 409, "Hypothèse de cause à instruire avant le plan")
    case.cycle = cycle
    case.next_action = body.next_action
    case.version += 1
    return save(session, principal, case, payload, evidence)
