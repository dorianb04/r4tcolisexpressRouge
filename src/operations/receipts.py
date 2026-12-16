"""Bounded reception reconciliation, never a custody or safety decision."""

import uuid
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError

from parcel_core.app import Caller, Database
from parcel_core.database import (
    Access,
    Parcel,
    ParcelEvent,
    ReceiptManifest,
    ReceiptManifestCommand,
    Transfer,
    now,
)

router = APIRouter()
MAX_RECEIPTS = 500
LIMITS = (
    "Rapprochement borné, pas un processus WMS complet. Seuls les événements de réception "
    "portant un dépôt confirmé par le serveur sont rapprochables ; l'historique antérieur "
    "sans ce dépôt reste non qualifié. Attendu absent ne signifie pas perdu. "
    "Aucun mouvement, prise de garde, contrôle physique, levée de blocage ou décision financière."
)


class CreateManifest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    event_id: uuid.UUID
    expected_version: int = Field(ge=0, le=0)
    warehouse: str = Field(min_length=1, max_length=80)
    window_start: datetime
    window_end: datetime
    expected: list[str] = Field(min_length=1, max_length=200)

    @field_validator("window_start", "window_end")
    @classmethod
    def aware_time(cls, value):
        if value.tzinfo is None:
            raise ValueError("Un fuseau horaire est requis")
        return value.astimezone(UTC)

    @field_validator("expected")
    @classmethod
    def exact_references(cls, values):
        if any(not value or len(value) > 80 or value != value.strip() for value in values):
            raise ValueError("Références canoniques exactes requises (80 caractères maximum)")
        if len(set(values)) != len(values):
            raise ValueError("Références attendues en double")
        return sorted(values)

    @model_validator(mode="after")
    def bounded_window(self):
        if not timedelta(0) < self.window_end - self.window_start <= timedelta(days=7):
            raise ValueError("Fenêtre strictement positive de sept jours maximum")
        return self


class CloseManifest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    event_id: uuid.UUID
    expected_version: int = Field(ge=1)


def grants_for(session, principal):
    principal.require("Workshop", "Tour")
    return session.scalars(select(Access).where(Access.subject == principal.subject)).all()


def visible_ids(session, grants):
    conditions = []
    for grant in grants:
        if grant.kind == "warehouse":
            inbound = select(Transfer.parcel_id).where(
                Transfer.destination == grant.resource, Transfer.received_at.is_(None),
            )
            conditions.append(or_(Parcel.warehouse == grant.resource, Parcel.id.in_(inbound)))
        elif grant.kind == "parcel":
            conditions.append(Parcel.id == grant.resource)
        elif grant.kind == "tour":
            conditions.append(or_(Parcel.tour == grant.resource, Parcel.last_tour == grant.resource))
    return select(Parcel.id).where(or_(*conditions) if conditions else False)


def require_depot(grants, warehouse):
    if not any(g.kind == "warehouse" and g.resource == warehouse for g in grants):
        raise HTTPException(404, "Manifeste ou dépôt hors périmètre")


def require_references(session, grants, references):
    if not references:
        return
    visible = set(session.scalars(visible_ids(session, grants).where(Parcel.id.in_(references))))
    if visible != set(references):
        raise HTTPException(404, "Manifeste ou colis hors périmètre")


def receipt_query(manifest):
    return select(ParcelEvent).where(
        ParcelEvent.action == "receive",
        ParcelEvent.data["_receipt_warehouse"].as_string() == manifest.warehouse,
        ParcelEvent.occurred_at >= manifest.window_start,
        ParcelEvent.occurred_at <= manifest.window_end,
    )


def receipts_for(session, manifest):
    events = session.scalars(receipt_query(manifest).order_by(
        ParcelEvent.occurred_at, ParcelEvent.id,
    ).limit(MAX_RECEIPTS + 1)).all()
    if len(events) > MAX_RECEIPTS and not manifest.closed_at:
        raise HTTPException(409, "Plus de 500 réceptions : réduire la fenêtre et créer un manifeste")
    return events


def observed_snapshot(manifest, events):
    expected = set(manifest.expected)
    received = {event.parcel_id for event in events}
    return {
        "expected_received": sorted(expected & received),
        "expected_absent": sorted(expected - received),
        "unexpected_received": sorted(received - expected),
        "receipts": [{
            "event_id": event.id, "parcel_id": event.parcel_id,
            "occurred_at": event.occurred_at.isoformat() + "Z",
            "recorded_at": event.recorded_at.isoformat() + "Z",
        } for event in events],
        "controls": "Inconnus dans ce rapprochement ; consulter les constats du dossier colis.",
        "measured_weight": None,
        "measurements_status": "Inconnues : aucune mesure n'est saisie dans cet incrément.",
    }


def manifest_for(session, principal, manifest_id, *, lock=False):
    grants = grants_for(session, principal)
    query = select(ReceiptManifest).where(ReceiptManifest.id == str(manifest_id))
    if lock:
        query = query.with_hint(ReceiptManifest, "WITH (UPDLOCK, HOLDLOCK)", dialect_name="mssql")
    manifest = session.scalar(query)
    if manifest is None:
        raise HTTPException(404, "Manifeste introuvable")
    require_depot(grants, manifest.warehouse)
    snapshot_ids = {
        entry["parcel_id"] for entry in (manifest.snapshot or {}).get("receipts", [])
    }
    require_references(session, grants, set(manifest.expected) | snapshot_ids)
    return manifest, grants


def summary(manifest):
    return {
        "id": manifest.id, "warehouse": manifest.warehouse, "version": manifest.version,
        "window_start": manifest.window_start.isoformat() + "Z",
        "window_end": manifest.window_end.isoformat() + "Z",
        "created_at": manifest.created_at.isoformat() + "Z",
        "closed_at": manifest.closed_at.isoformat() + "Z" if manifest.closed_at else None,
        "status": "Clôturé" if manifest.closed_at else "Ouvert",
    }


def detail(session, manifest, grants):
    events = receipts_for(session, manifest)
    require_references(session, grants, {event.parcel_id for event in events})
    current = observed_snapshot(manifest, events)
    stale = False
    if manifest.closed_at:
        stale = len(events) > MAX_RECEIPTS or current != manifest.snapshot
        # A receipt outside the fixed window does not rewrite its historical absence.
        later = session.scalar(select(ParcelEvent.id).where(
            ParcelEvent.action == "receive",
            ParcelEvent.data["_receipt_warehouse"].as_string() == manifest.warehouse,
            ParcelEvent.parcel_id.in_(manifest.expected),
            ParcelEvent.recorded_at > manifest.closed_at,
        ).limit(1))
        stale = stale or later is not None
    return {
        **summary(manifest), "expected": manifest.expected, "stale": stale,
        "reconciliation": manifest.snapshot if manifest.closed_at else current,
        "limits": LIMITS,
        "next_action": (
            "Données nouvelles : instantané périmé, créer un nouveau manifeste ; historique conservé."
            if stale else "Qualifier les écarts humainement ; aucune perte ni conformité déduite."
        ),
    }


def prior_result(session, principal, event_id, manifest_id, payload):
    prior = session.get(ReceiptManifestCommand, str(event_id))
    if prior is None:
        return None
    if prior.actor != principal.subject or prior.manifest_id != manifest_id or prior.payload != payload:
        raise HTTPException(409, "Clé d'idempotence déjà utilisée pour une autre commande")
    manifest_for(session, principal, manifest_id)
    return {**prior.result, "duplicate": True}


def commit_command(session, principal, manifest, payload):
    result = {"id": manifest.id, "version": manifest.version, "duplicate": False}
    session.add(ReceiptManifestCommand(
        id=payload["event_id"], manifest_id=manifest.id, actor=principal.subject,
        payload=payload, result=result,
    ))
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(409, "Commande concurrente ; relire puis rejouer la même clé") from exc
    return result


@router.get("/operations/receipts/manifests")
def list_manifests(
    principal: Caller, session: Database, response: Response,
    limit: int = Query(default=20, ge=1, le=100), offset: int = Query(default=0, ge=0, le=10000),
):
    response.headers["Cache-Control"] = "no-store"
    grants = grants_for(session, principal)
    depots = [g.resource for g in grants if g.kind == "warehouse"]
    manifests = session.scalars(select(ReceiptManifest).where(
        ReceiptManifest.warehouse.in_(depots),
    ).order_by(ReceiptManifest.created_at.desc(), ReceiptManifest.id).offset(offset).limit(limit))
    items = []
    for manifest in manifests:
        try:
            manifest_for(session, principal, manifest.id)
            items.append(summary(manifest))
        except HTTPException as exc:
            if exc.status_code != 404:
                raise
    return {"items": items, "limit": limit, "offset": offset, "next_offset": offset + limit}


@router.post("/operations/receipts/manifests")
def create_manifest(body: CreateManifest, principal: Caller, session: Database, response: Response):
    response.headers["Cache-Control"] = "no-store"
    grants = grants_for(session, principal)
    require_depot(grants, body.warehouse)
    payload = body.model_dump(mode="json")
    manifest_id = str(body.event_id)
    prior = prior_result(session, principal, body.event_id, manifest_id, payload)
    if prior:
        return prior
    require_references(session, grants, body.expected)
    inbound = select(Transfer.parcel_id).where(
        Transfer.destination == body.warehouse, Transfer.received_at.is_(None),
    )
    at_depot = set(session.scalars(select(Parcel.id).where(
        Parcel.id.in_(body.expected),
        or_(Parcel.warehouse == body.warehouse, Parcel.id.in_(inbound)),
    )))
    if at_depot != set(body.expected):
        raise HTTPException(422, "Attendus sans affectation au dépôt ni transfert entrant confirmé")
    manifest = ReceiptManifest(
        id=manifest_id, warehouse=body.warehouse, expected=body.expected,
        window_start=body.window_start.replace(tzinfo=None),
        window_end=body.window_end.replace(tzinfo=None),
        created_by=principal.subject, version=1,
    )
    session.add(manifest)
    try:
        session.flush()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(409, "Création concurrente ; rejouer la même clé") from exc
    return commit_command(session, principal, manifest, payload)


@router.get("/operations/receipts/manifests/{manifest_id}")
def read_manifest(manifest_id: uuid.UUID, principal: Caller, session: Database, response: Response):
    response.headers["Cache-Control"] = "no-store"
    manifest, grants = manifest_for(session, principal, manifest_id)
    return detail(session, manifest, grants)


@router.post("/operations/receipts/manifests/{manifest_id}/close")
def close_manifest(
    manifest_id: uuid.UUID, body: CloseManifest, principal: Caller,
    session: Database, response: Response,
):
    response.headers["Cache-Control"] = "no-store"
    manifest, grants = manifest_for(session, principal, manifest_id, lock=True)
    payload = body.model_dump(mode="json")
    prior = prior_result(session, principal, body.event_id, manifest.id, payload)
    if prior:
        return prior
    if manifest.version != body.expected_version or manifest.closed_at:
        raise HTTPException(409, "Version périmée ou manifeste déjà clôturé")
    if now() < manifest.window_end:
        raise HTTPException(409, "La fenêtre de réception n'est pas terminée")
    events = receipts_for(session, manifest)
    require_references(session, grants, {event.parcel_id for event in events})
    manifest.snapshot = observed_snapshot(manifest, events)
    manifest.closed_at = now()
    manifest.version += 1
    return commit_command(session, principal, manifest, payload)
