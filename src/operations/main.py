import hashlib
import io
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Literal

from fastapi import HTTPException, Request, UploadFile
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select, true

from parcel_core.access import get_parcel, require_warehouse
from parcel_core.app import Caller, Database, create_app, logger
from parcel_core.contract import apply_at_pickup
from parcel_core.database import (
    Constraint,
    ExceptionCase,
    Outbox,
    Parcel,
    ParcelEvent,
    Position,
    Proof,
    Route,
    Transfer,
    now,
)
from parcel_core.journey import delay_basis, receipt_destination
from r4t_ai.damage_pilot import PROMPT_VERSION, DamageVision, Observation, VisionUnavailable
from r4t_ai.transport import AzureTransport

OBSERVATION_CONDITIONS = {
    Observation.NONE_VISIBLE: "Conforme",
    Observation.CRUSHED: "Anomalie",
    Observation.TORN: "Anomalie",
    Observation.UNUSABLE: None,
    Observation.UNCERTAIN: None,
}
OBSERVATION_LABELS = {
    Observation.NONE_VISIBLE: "Aucun défaut apparent sur les faces visibles.",
    Observation.CRUSHED: "Emballage écrasé ou déformé.",
    Observation.TORN: "Emballage déchiré.",
    Observation.UNUSABLE: "Photo inexploitable : reprendre une photo.",
    Observation.UNCERTAIN: "État incertain : nouvelle photo ou contrôle humain requis.",
}


class Command(BaseModel):
    model_config = ConfigDict(extra="forbid")
    event_id: uuid.UUID
    expected_version: int = Field(ge=1)
    action: Literal["receive", "inspect", "release", "load", "deliver", "fail", "return"]
    occurred_at: datetime
    destination: str = Field(default="", max_length=80)
    tour: str = Field(default="", max_length=80)
    truck: str = Field(default="", max_length=80)
    condition: Literal["Conforme", "Anomalie"] = "Conforme"
    note: str = Field(default="", max_length=500)
    proof_id: uuid.UUID | None = None
    assessment_id: str | None = Field(default=None, max_length=120)

    @field_validator("occurred_at")
    @classmethod
    def aware_time(cls, value):
        if value.tzinfo is None:
            raise ValueError("Un fuseau horaire est requis")
        if value > datetime.now(UTC) + timedelta(minutes=5):
            raise ValueError("L'événement est dans le futur")
        return value


class Recall(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reference: str = Field(min_length=1, max_length=100, pattern=r"^[a-zA-Z0-9._-]+$")
    parcels: list[str] = Field(min_length=1, max_length=200)
    reason: str = Field(min_length=1, max_length=500)
    source: str = Field(min_length=1, max_length=120)
    owner: str = Field(min_length=1, max_length=120)
    due_at: datetime

    @field_validator("due_at")
    @classmethod
    def due_time(cls, value):
        if value.tzinfo is None:
            raise ValueError("Un fuseau horaire est requis")
        return value


class Declaration(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    event_id: uuid.UUID
    parcel_id: str = Field(pattern=r"^[A-Za-z0-9-]{1,60}$")
    warehouse: str = Field(min_length=1, max_length=80)
    destination: str = Field(min_length=1, max_length=200)
    tour: str = Field(min_length=1, max_length=80)


def emit(session, kind, payload):
    session.add(Outbox(id=str(uuid.uuid4()), kind=kind, payload=payload))


def apply_command(session, principal, parcel_id, command):
    permissions = {
        "receive": ("Workshop", "Tour"),
        "inspect": ("Workshop", "Tour"),
        "release": ("Workshop", "Tour"),
        "load": ("Driver", "Tour"),
        "deliver": ("Driver", "Tour"),
        "fail": ("Driver", "Tour"),
        "return": ("Workshop", "Tour"),
    }
    principal.require(*permissions[command.action])
    parcel = get_parcel(session, principal, parcel_id, lock=True)
    payload = command.model_dump(
        mode="json", exclude={"assessment_id"} if command.assessment_id is None else set()
    )
    prior = session.get(ParcelEvent, str(command.event_id))
    if prior:
        if (
            prior.parcel_id != parcel_id
            or prior.actor != principal.subject
            or {k: v for k, v in prior.data.items() if not k.startswith("_")} != payload
        ):
            raise HTTPException(409, "Identifiant d'événement déjà utilisé pour une autre commande")
        return {"id": prior.id, "version": parcel.version, "duplicate": True}
    if parcel.version != command.expected_version:
        raise HTTPException(409, "Version périmée ; actualisez le dossier")
    occurred = command.occurred_at.astimezone(UTC).replace(tzinfo=None)
    last = session.scalar(
        select(ParcelEvent)
        .where(
            ParcelEvent.parcel_id == parcel_id,
            ParcelEvent.action.not_in(["photo-assessment", "delay-claim"]),
        )
        .order_by(ParcelEvent.occurred_at.desc())
    )
    if last and occurred < last.occurred_at:
        raise HTTPException(409, "Événement ancien : réconciliation humaine requise")
    if command.action == "inspect" and command.proof_id:
        proof = session.get(Proof, str(command.proof_id))
        if (
            not proof
            or proof.parcel_id != parcel_id
            or proof.purpose != "inspect"
            or proof.used_by is not None
            or proof.actor != principal.subject
        ):
            raise HTTPException(422, "Preuve de contrôle enregistrée pour ce colis requise")
        proof.used_by = str(command.event_id)
    if command.assessment_id:
        assessment = session.get(ParcelEvent, command.assessment_id)
        if (
            command.action != "inspect" or not command.proof_id or not assessment
            or assessment.action != "photo-assessment" or assessment.parcel_id != parcel_id
            or assessment.actor != principal.subject
            or assessment.data.get("prompt_version") != PROMPT_VERSION
            or assessment.data.get("proof_id") != str(command.proof_id)
            or assessment.data.get("parcel_version") != parcel.version
        ):
            raise HTTPException(422, "Analyse liée à cette photo et à cette version requise")
        expected = assessment.data["condition"]
        if expected is None:
            raise HTTPException(422, "Photo incertaine ou inexploitable ; reprendre le contrôle")
        if expected != command.condition:
            raise HTTPException(422, "Le constat ne correspond pas à l'analyse présentée")
    blocked = session.scalars(
        select(Constraint).where(Constraint.parcel_id == parcel_id, Constraint.active == true())
    ).all()
    if blocked and command.action in {"release", "load", "deliver"}:
        raise HTTPException(409, "Opération interdite : blocage actif")
    if parcel.stage in {"Livré", "Retourné"} and command.action != "return":
        raise HTTPException(409, "Parcours terminé")
    pending_transfers = session.scalars(
        select(Transfer).where(Transfer.parcel_id == parcel_id, Transfer.received_at.is_(None))
    ).all()
    if len(pending_transfers) > 1:
        raise HTTPException(409, "Plusieurs remises ouvertes : réconciliation requise")
    open_transfer = pending_transfers[0] if pending_transfers else None
    decision = None
    if command.action == "receive":
        destination = receipt_destination(parcel, pending_transfers)
        if destination is None:
            raise HTTPException(409, "Aucune réception atelier attendue à cette étape")
        require_warehouse(session, principal, destination)
        # DEC-001: the first receipt is the pickup (FR-003); later receipts are transfers.
        decision = apply_at_pickup(
            parcel, command.occurred_at, first_pickup=parcel.stage == "Prise en charge",
        )
        if open_transfer:
            parcel.warehouse = open_transfer.destination
            open_transfer.received_at = occurred
        parcel.stage, parcel.holder = "Préparation", parcel.warehouse
        parcel.condition = "Non contrôlé"
    elif command.action == "inspect":
        if parcel.stage != "Préparation" or parcel.truck or open_transfer:
            raise HTTPException(409, "Contrôle impossible hors préparation au dépôt")
        parcel.condition = command.condition
        if command.condition == "Anomalie":
            if not command.note:
                raise HTTPException(422, "Décrire l'anomalie")
            session.add(
                Constraint(
                    id=f"damage-{command.event_id}",
                    parcel_id=parcel_id,
                    reason=command.note,
                    source="Contrôle atelier",
                )
            )
            session.add(
                ExceptionCase(
                    id=f"damage-{command.event_id}",
                    parcel_id=parcel_id,
                    kind="Avarie",
                    owner=parcel.warehouse,
                    next_action="Isoler et faire instruire le colis",
                    due_at=now() + timedelta(hours=1),
                )
            )
    elif command.action == "release":
        if parcel.stage != "Préparation" or parcel.condition != "Conforme" or open_transfer:
            raise HTTPException(409, "Contrôle conforme requis et transfert précédent clos")
        if not command.destination:
            raise HTTPException(422, "Destination requise")
        route = session.get(Route, command.tour) if command.tour else None
        if command.tour and (route is None or route.truck != command.destination):
            raise HTTPException(422, "La tournée ne correspond pas au camion destinataire")
        session.add(
            Transfer(
                id=str(command.event_id),
                parcel_id=parcel_id,
                sender=parcel.holder,
                destination=command.destination,
                tour=command.tour or None,
            )
        )
    elif command.action == "load":
        route = session.get(Route, command.tour)
        if not route or route.truck != command.truck:
            raise HTTPException(422, "Tournée et camion incompatibles")
        if parcel.stage != "Préparation" or parcel.condition != "Conforme" or not open_transfer:
            raise HTTPException(409, "Sortie contrôlée et transfert ouvert requis")
        if open_transfer.destination != command.truck:
            raise HTTPException(409, "Le camion n'est pas le destinataire du transfert")
        if open_transfer.tour != command.tour:
            raise HTTPException(409, "Le transfert n'est pas affecté à cette tournée")
        open_transfer.received_at = occurred
        parcel.truck, parcel.tour = command.truck, command.tour
        parcel.last_tour = command.tour
        parcel.holder, parcel.stage = command.truck, "Acheminement"
    elif command.action in {"deliver", "fail"}:
        if parcel.stage != "Acheminement" or not parcel.truck:
            raise HTTPException(409, "Colis non chargé")
        proof = session.get(Proof, str(command.proof_id)) if command.proof_id else None
        if (
            not proof
            or proof.parcel_id != parcel_id
            or proof.purpose != command.action
            or proof.used_by is not None
            or proof.actor != principal.subject
        ):
            raise HTTPException(422, "Preuve enregistrée pour ce colis requise")
        proof.used_by = str(command.event_id)
        if command.action == "deliver":
            parcel.stage, parcel.holder = "Livré", "Destinataire"
            parcel.truck = parcel.tour = None
        else:
            if command.note not in {
                "Absent",
                "Refus",
                "Accès impossible",
                "Adresse incorrecte",
                "Autre",
            }:
                raise HTTPException(422, "Motif structuré de tentative requis")
            session.add(
                ExceptionCase(
                    id=f"attempt-{command.event_id}",
                    parcel_id=parcel_id,
                    kind="Tentative",
                    owner=parcel.warehouse,
                    next_action="Proposer une nouvelle remise",
                    due_at=now() + timedelta(hours=1),
                )
            )
    elif command.action == "return":
        if not blocked:
            raise HTTPException(409, "Une instruction de retour approuvée est requise")
        if parcel.stage == "Retourné":
            raise HTTPException(409, "Retour déjà réceptionné")
        approval = session.get(ParcelEvent, f"return-{parcel_id}")
        if not approval:
            raise HTTPException(409, "Le retour n'a pas été approuvé")
        if not command.destination or command.destination != approval.data["destination"]:
            raise HTTPException(409, "Destination différente de l'instruction approuvée")
        require_warehouse(session, principal, command.destination)
        proof = session.get(Proof, str(command.proof_id)) if command.proof_id else None
        if (
            not proof
            or proof.parcel_id != parcel_id
            or proof.purpose != "return"
            or proof.used_by is not None
            or proof.actor != principal.subject
            or proof.created_at < approval.recorded_at
        ):
            raise HTTPException(422, "Preuve de réception du retour requise")
        proof.used_by = str(command.event_id)
        parcel.stage, parcel.holder = "Retourné", command.destination
        parcel.truck = parcel.tour = None
        for case in session.scalars(
            select(ExceptionCase).where(
                ExceptionCase.parcel_id == parcel_id, ExceptionCase.kind == "Rappel"
            )
        ):
            case.status = "Résolu"
            case.next_action = "Retour réceptionné ; interdiction de remise conservée"
    parcel.version += 1
    if command.action == "receive":
        payload["_receipt_warehouse"] = parcel.warehouse
        if decision:
            payload["_contract"] = decision
    session.add(
        ParcelEvent(
            id=str(command.event_id),
            parcel_id=parcel_id,
            action=command.action,
            actor=principal.subject,
            occurred_at=occurred,
            data=payload,
        )
    )
    emit(session, "parcel.changed", {"parcel_id": parcel_id, "action": command.action})
    session.commit()
    return {"id": str(command.event_id), "version": parcel.version, "duplicate": False}


class Instruction(BaseModel):
    model_config = ConfigDict(extra="forbid")
    destination: str = Field(min_length=1, max_length=80)
    reason: str = Field(min_length=1, max_length=500)


def open_delay_claim(session, principal, parcel_id):
    principal.require("Client", "Sender")
    parcel = get_parcel(session, principal, parcel_id, lock=True)
    case_id = f"claim-delay-{parcel_id}"
    existing = session.get(ExceptionCase, case_id)
    if existing:
        return {"id": existing.id, "status": existing.status, "duplicate": True}
    position = session.scalar(
        select(Position).where(Position.tour == parcel.tour)
        .order_by(Position.occurred_at.desc())
    ) if parcel.tour else None
    events = session.scalars(
        select(ParcelEvent).where(ParcelEvent.parcel_id == parcel_id)
        .order_by(ParcelEvent.occurred_at, ParcelEvent.id)
    ).all()
    basis = delay_basis(parcel, position, events)
    if not basis:
        raise HTTPException(409, "Aucun retard documenté ; contactez le support si nécessaire")
    session.add(ExceptionCase(
        id=case_id, parcel_id=parcel_id, kind="Indemnisation",
        owner="Support", status="À instruire",
        next_action=(
            "Vérifier le délai contractuel, les exclusions et le payeur du transport ; "
            "aucun remboursement automatique"
        ),
        due_at=now() + timedelta(days=1),
    ))
    session.add(ParcelEvent(
        id=case_id, parcel_id=parcel_id, action="delay-claim", actor=principal.subject,
        occurred_at=now(), data={"basis": basis, "advisory_only": True},
    ))
    emit(session, "delay.claim.requested", {"parcel_id": parcel_id, "case_id": case_id})
    session.commit()
    return {"id": case_id, "status": "À instruire", "duplicate": False}


def build_app(settings=None, engine=None):
    app = create_app("operations", settings, engine)
    from operations.claim_advisory import router as advisory_router
    from operations.claims import router as claims_router
    from operations.quality import router as quality_router
    from operations.receipts import router as receipts_router

    app.router.routes.extend(claims_router.routes)
    app.router.routes.extend(advisory_router.routes)
    app.router.routes.extend(receipts_router.routes)
    app.router.routes.extend(quality_router.routes)
    settings = app.state.settings
    app.state.vision = (
        DamageVision(AzureTransport(), settings.vision_endpoint, settings.vision_deployment)
        if settings.vision_endpoint else None
    )

    @app.get("/operations/declaration-options")
    def declaration_options(principal: Caller, session: Database):
        principal.require("Workshop", "Tour")
        warehouses = session.scalars(select(Parcel.warehouse).distinct()).all()
        if "Tour" not in principal.roles:
            from parcel_core.database import Access

            warehouses = session.scalars(select(Access.resource).where(
                Access.subject == principal.subject, Access.kind == "warehouse",
            )).all()
        return {
            "warehouses": sorted(warehouses),
            "routes": [{"id": item.id, "truck": item.truck}
                       for item in session.scalars(select(Route).order_by(Route.id))],
        }

    @app.post("/operations/parcels", status_code=201)
    def declare_parcel(body: Declaration, principal: Caller, session: Database):
        principal.require("Workshop", "Tour")
        require_warehouse(session, principal, body.warehouse)
        payload = body.model_dump(mode="json")
        prior = session.get(ParcelEvent, str(body.event_id))
        if prior:
            if prior.actor != principal.subject or prior.action != "declare" or prior.data != payload:
                raise HTTPException(409, "Identifiant de declaration deja utilise")
            return {"id": prior.parcel_id, "duplicate": True}
        if session.get(Parcel, body.parcel_id):
            raise HTTPException(409, "Reference colis deja utilisee")
        planned = session.get(Route, body.tour)
        if planned is None:
            raise HTTPException(422, "Tournee introuvable")
        session.add(Parcel(
            id=body.parcel_id, warehouse=body.warehouse, stage="Prise en charge",
            condition="Non contrôlé", holder="À confirmer",
        ))
        session.flush()
        session.add(ParcelEvent(
            id=str(body.event_id), parcel_id=body.parcel_id, action="declare",
            actor=principal.subject, occurred_at=now(), data=payload,
        ))
        emit(session, "parcel.declared", {"parcel_id": body.parcel_id, "planned_tour": body.tour})
        session.commit()
        logger.info("parcel_declared parcel_id=%s planned_tour=%s", body.parcel_id, body.tour)
        return {"id": body.parcel_id, "duplicate": False, "planned_tour": body.tour}

    @app.get("/operations/parcels/{parcel_id}/planned-route")
    def planned_route(parcel_id: str, principal: Caller, session: Database):
        principal.require("Workshop", "Driver", "Tour")
        get_parcel(session, principal, parcel_id)
        declaration = session.scalar(select(ParcelEvent).where(
            ParcelEvent.parcel_id == parcel_id, ParcelEvent.action == "declare",
        ).order_by(ParcelEvent.occurred_at))
        planned = session.get(Route, declaration.data["tour"]) if declaration else None
        return {"tour": planned.id, "truck": planned.truck} if planned else None

    @app.post("/operations/parcels/{parcel_id}/commands")
    def command(parcel_id: str, body: Command, principal: Caller, session: Database):
        return apply_command(session, principal, parcel_id, body)

    @app.post("/operations/parcels/{parcel_id}/delay-claim")
    def request_delay_claim(parcel_id: str, principal: Caller, session: Database):
        return open_delay_claim(session, principal, parcel_id)

    @app.post("/operations/parcels/{parcel_id}/proofs/{proof_id}/assessment")
    def assess_photo(
        parcel_id: str, proof_id: uuid.UUID, principal: Caller, session: Database
    ):
        from PIL import Image, ImageOps

        principal.require("Workshop", "Tour")
        parcel = get_parcel(session, principal, parcel_id)
        if parcel.stage != "Préparation" or parcel.truck or session.scalar(
            select(Transfer).where(Transfer.parcel_id == parcel_id, Transfer.received_at.is_(None))
        ):
            raise HTTPException(409, "Réceptionner le colis avant le contrôle au dépôt")
        proof = session.get(Proof, str(proof_id))
        if (
            not proof or proof.parcel_id != parcel_id or proof.actor != principal.subject
            or proof.purpose != "inspect" or proof.used_by is not None
        ):
            raise HTTPException(422, "Photo de contrôle privée et inutilisée requise")
        assessment_id = f"vision-{PROMPT_VERSION}-{proof_id}"
        existing = session.get(ParcelEvent, assessment_id)
        if existing:
            if existing.data["parcel_version"] != parcel.version:
                raise HTTPException(409, "Le dossier a changé ; reprendre le contrôle")
            return {"id": existing.id, **existing.data}
        if app.state.vision is None:
            raise HTTPException(503, "Analyse IA non configurée ; aucun constat automatique")
        data = read_proof(settings, proof)
        if hashlib.sha256(data).hexdigest() != proof.digest:
            raise HTTPException(503, "Intégrité de la preuve non vérifiée")
        with Image.open(io.BytesIO(data)) as original:
            image = ImageOps.exif_transpose(original).convert("RGB")
            image.thumbnail((1280, 1280))
            normalized = io.BytesIO()
            image.save(normalized, format="JPEG", quality=90)
        try:
            assessment = app.state.vision.assess(normalized.getvalue())
        except VisionUnavailable as exc:
            logger.warning("Photo assessment failed: %s", type(exc.__cause__).__name__)
            raise HTTPException(503, "Analyse IA indisponible ; réessayez, aucun contrôle validé") from exc
        outcome = {
            "proof_id": proof.id, "parcel_version": parcel.version,
            "observation": assessment.observation.value,
            "condition": (
                OBSERVATION_CONDITIONS[assessment.observation] if assessment.can_confirm else None
            ),
            "comment": (
                OBSERVATION_LABELS[assessment.observation] if assessment.can_confirm
                or assessment.observation in (Observation.UNUSABLE, Observation.UNCERTAIN)
                else "Score insuffisant : nouvelle photo ou contrôle humain requis."
            ),
            "confidence": assessment.confidence, "probabilities": assessment.probabilities,
            "model_version": "microsoft-decision-1.1",
            "model": app.state.vision.deployment, "prompt_version": PROMPT_VERSION,
            "proof_sha256": proof.digest, "advisory_only": True,
        }
        session.add(ParcelEvent(
            id=assessment_id, parcel_id=parcel_id, action="photo-assessment",
            actor=principal.subject, occurred_at=now(), data=outcome,
        ))
        session.commit()
        return {"id": assessment_id, **outcome}

    @app.post("/operations/recalls")
    def recall(body: Recall, principal: Caller, session: Database):
        principal.require("Tour", "Worker")
        for parcel_id in sorted(set(body.parcels)):
            parcel = get_parcel(session, principal, parcel_id, lock=True)
            existing = session.get(Constraint, (body.reference, parcel_id))
            if existing:
                if existing.reason != body.reason or existing.source != body.source:
                    raise HTTPException(
                        409, "Référence de rappel réutilisée avec un contenu différent"
                    )
                continue
            session.add(
                Constraint(
                    id=body.reference,
                    parcel_id=parcel_id,
                    reason=body.reason,
                    source=body.source,
                )
            )
            session.add(
                ExceptionCase(
                    id=f"recall-{body.reference}-{parcel_id}",
                    parcel_id=parcel_id,
                    kind="Rappel",
                    owner=body.owner,
                    due_at=body.due_at.astimezone(UTC).replace(tzinfo=None),
                    next_action=(
                        "Contacter le destinataire et organiser le retour"
                        if parcel.stage == "Livré"
                        else "Ne pas remettre ; attendre l'instruction de retour"
                    ),
                )
            )
            parcel.version += 1
            emit(session, "recall.created", {"parcel_id": parcel_id, "reference": body.reference})
        session.commit()
        return {"reference": body.reference, "parcels": sorted(set(body.parcels))}

    @app.post("/operations/parcels/{parcel_id}/return-instruction")
    def approve_return(parcel_id: str, body: Instruction, principal: Caller, session: Database):
        principal.require("Tour")
        parcel = get_parcel(session, principal, parcel_id, lock=True)
        if not session.scalar(
            select(Constraint).where(Constraint.parcel_id == parcel_id, Constraint.active == true())
        ):
            raise HTTPException(409, "Aucun blocage à traiter")
        event_id = f"return-{parcel_id}"
        if session.get(ParcelEvent, event_id):
            raise HTTPException(409, "Instruction déjà enregistrée")
        session.add(
            ParcelEvent(
                id=event_id,
                parcel_id=parcel_id,
                action="return-approved",
                actor=principal.subject,
                occurred_at=now(),
                data=body.model_dump(),
            )
        )
        for case in session.scalars(
            select(ExceptionCase).where(
                ExceptionCase.parcel_id == parcel_id,
                ExceptionCase.kind == "Rappel",
                ExceptionCase.status != "Résolu",
            )
        ):
            case.next_action = "Exécuter le retour approuvé ; ne pas remettre"
        parcel.version += 1
        emit(session, "return.approved", {"parcel_id": parcel_id})
        session.commit()
        return {"status": "Instruction approuvée", "version": parcel.version}

    @app.post("/operations/parcels/{parcel_id}/proofs")
    def upload_proof(
        parcel_id: str,
        file: UploadFile,
        request: Request,
        principal: Caller,
        session: Database,
        purpose: Literal["deliver", "return", "fail", "inspect"],
    ):
        principal.require("Driver", "Workshop", "Tour")
        get_parcel(session, principal, parcel_id)
        data = file.file.read(8 * 1024 * 1024 + 1)
        if len(data) > 8 * 1024 * 1024:
            raise HTTPException(413, "Preuve limitée à 8 Mio")
        media = (
            "image/png"
            if data.startswith(b"\x89PNG\r\n\x1a\n")
            else "image/jpeg"
            if data.startswith(b"\xff\xd8\xff")
            else None
        )
        if media is None:
            raise HTTPException(422, "Photo PNG ou JPEG requise")
        from PIL import Image, UnidentifiedImageError

        try:
            with Image.open(io.BytesIO(data)) as image:
                if image.width * image.height > 25_000_000 or image.format not in {"PNG", "JPEG"}:
                    raise HTTPException(422, "Photo trop grande ou format non accepté")
                image.verify()
        except (UnidentifiedImageError, OSError, SyntaxError, Image.DecompressionBombError) as exc:
            raise HTTPException(422, "Photo illisible ou corrompue") from exc
        proof_id = str(uuid.uuid4())
        settings = request.app.state.settings
        if settings.environment == "local":
            target = Path(settings.proof_directory)
            target.mkdir(parents=True, exist_ok=True)
            (target / proof_id).write_bytes(data)
        else:
            from azure.identity import DefaultAzureCredential
            from azure.storage.blob import BlobServiceClient, ContentSettings

            if not settings.proof_endpoint:
                raise HTTPException(503, "Stockage des preuves non configuré")
            blob = BlobServiceClient(settings.proof_endpoint, DefaultAzureCredential())
            blob.get_blob_client("preuves", proof_id).upload_blob(
                data,
                overwrite=False,
                content_settings=ContentSettings(content_type=media),
            )
        session.add(
            Proof(
                id=proof_id,
                parcel_id=parcel_id,
                actor=principal.subject,
                digest=hashlib.sha256(data).hexdigest(),
                media_type=media,
                purpose=purpose,
            )
        )
        session.commit()
        return {"id": proof_id}

    @app.post("/operations/reconcile")
    def reconcile(principal: Caller, session: Database):
        principal.require("Worker", "Tour")
        count = 0
        for parcel in session.scalars(select(Parcel).where(Parcel.tour.is_not(None))):
            position = session.scalar(
                select(Position)
                .where(Position.tour == parcel.tour)
                .order_by(Position.occurred_at.desc())
            )
            if (
                not parcel.reference_eta
                or not position
                or now() - position.occurred_at > timedelta(minutes=2)
            ):
                continue
            key = f"delay-{parcel.id}"
            case = session.get(ExceptionCase, key)
            late = (
                position.eta - parcel.reference_eta
            ).total_seconds() > app.state.settings.delay_minutes * 60
            if late and not case:
                session.add(
                    ExceptionCase(
                        id=key,
                        parcel_id=parcel.id,
                        kind="Retard",
                        owner="Tour de contrôle",
                        due_at=now() + timedelta(minutes=15),
                        next_action="Examiner une alternative et informer les parties concernées",
                    )
                )
                emit(session, "delay.created", {"parcel_id": parcel.id})
                count += 1
            elif case and late and case.status == "Résolu":
                case.status = "Ouvert"
                case.next_action = "Nouvelle dégradation ; arbitrage requis"
                emit(session, "delay.reopened", {"parcel_id": parcel.id})
            elif case and not late and case.status != "Résolu":
                case.status, case.next_action = "Résolu", "Estimation revenue dans le seuil"
                emit(session, "delay.resolved", {"parcel_id": parcel.id})
        session.commit()
        return {"created": count}

    @app.get("/operations/parcels/{parcel_id}/proofs/{proof_id}")
    def retrieve_proof(
        parcel_id: str, proof_id: uuid.UUID, request: Request, principal: Caller, session: Database
    ):
        from fastapi.responses import Response

        principal.require("Driver", "Workshop", "Tour", "Support")
        get_parcel(session, principal, parcel_id)
        proof = session.get(Proof, str(proof_id))
        if proof is None or proof.parcel_id != parcel_id:
            raise HTTPException(404, "Preuve introuvable")
        headers = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"}
        return Response(
            read_proof(request.app.state.settings, proof),
            media_type=proof.media_type, headers=headers,
        )

    return app


def read_proof(settings, proof):
    if settings.environment == "local":
        path = Path(settings.proof_directory) / proof.id
        if not path.is_file():
            raise HTTPException(503, "Fichier de preuve indisponible")
        return path.read_bytes()
    from azure.core.exceptions import AzureError
    from azure.identity import DefaultAzureCredential
    from azure.storage.blob import BlobServiceClient

    try:
        with BlobServiceClient(settings.proof_endpoint, DefaultAzureCredential()) as client:
            return client.get_blob_client("preuves", proof.id).download_blob().readall()
    except AzureError as exc:
        logger.error("Proof retrieval failed: %s", type(exc).__name__)
        raise HTTPException(503, "Stockage des preuves indisponible") from exc


def factory():
    return build_app()
