from datetime import timedelta

from fastapi import Request
from sqlalchemy import select

from parcel_core.access import get_parcel, visible_parcels
from parcel_core.app import Caller, Database, create_app
from parcel_core.database import (
    Constraint,
    ExceptionCase,
    Incident,
    ParcelEvent,
    Position,
    Transfer,
    now,
)


def describe(session, parcel):
    constraints = session.scalars(
        select(Constraint).where(Constraint.parcel_id == parcel.id, Constraint.active.is_(True))
    ).all()
    position = (
        session.scalar(
            select(Position)
            .where(Position.tour == parcel.tour)
            .order_by(Position.occurred_at.desc())
        )
        if parcel.tour
        else None
    )
    fresh = position is not None and now() - position.occurred_at <= timedelta(minutes=2)
    cases = session.scalars(
        select(ExceptionCase)
        .where(ExceptionCase.parcel_id == parcel.id)
        .order_by(ExceptionCase.created_at)
    ).all()
    actionable = [case for case in cases if case.status != "Résolu"]
    if constraints:
        actionable = [
            case for kind in ("Rappel", "Avarie") for case in actionable if case.kind == kind
        ]
    return {
        "id": parcel.id,
        "stage": parcel.stage,
        "condition": parcel.condition,
        "version": parcel.version,
        "blocked": bool(constraints),
        "authorization": "Remise interdite" if constraints else "Selon contrôles et étape",
        "reference_eta": parcel.reference_eta.isoformat() + "Z" if parcel.reference_eta else None,
        "contract_due": parcel.contract_due.isoformat() + "Z" if parcel.contract_due else None,
        "eta": (
            position.eta.isoformat() + "Z"
            if fresh
            else parcel.reference_eta.isoformat() + "Z"
            if parcel.reference_eta
            else None
        ),
        "eta_status": "Estimation actualisée" if fresh else "Créneau de référence — non actualisé",
        "telemetry_status": ("Simulée" if fresh else "Position indisponible"),
        "delay_minutes": max(
            0, round((position.eta - parcel.reference_eta).total_seconds() / 60, 1)
        )
        if fresh and parcel.reference_eta
        else None,
        "constraints": [{"reference": c.id, "reason": c.reason} for c in constraints],
        "exceptions": [
            {
                "id": c.id,
                "kind": c.kind,
                "status": c.status,
                "next_action": c.next_action,
                "due_at": c.due_at.isoformat() + "Z",
            }
            for c in cases
        ],
        "next_action": next(
            (case.next_action for case in actionable),
            "Ne pas remettre ; traiter les contraintes actives"
            if constraints
            else "Poursuivre les opérations autorisées",
        ),
    }


def build_app(settings=None, engine=None):
    app = create_app("tracking", settings, engine)

    @app.get("/tracking/parcels")
    def parcels(principal: Caller, session: Database):
        return [
            describe(session, p)
            for p in session.scalars(visible_parcels(session, principal).order_by("id").limit(200))
        ]

    @app.get("/tracking/parcels/{parcel_id}")
    def parcel(parcel_id: str, principal: Caller, session: Database):
        entity = get_parcel(session, principal, parcel_id)
        result = describe(session, entity)
        public = bool(principal.roles.intersection({"Client", "Sender"}))
        titles = {
            "receive": "Réception confirmée",
            "inspect": "Contrôle effectué",
            "release": "Sortie validée — réception suivante attendue",
            "load": "Chargement confirmé",
            "deliver": "Livraison confirmée",
            "fail": "Tentative non aboutie",
            "return": "Retour réceptionné",
            "return-approved": "Instruction de retour validée",
        }
        result["events"] = [
            {
                "title": titles.get(e.action, e.action),
                "occurred_at": e.occurred_at.isoformat() + "Z",
                "recorded_at": e.recorded_at.isoformat() + "Z",
                **({} if public else {"actor": e.actor, "data": e.data}),
            }
            for e in session.scalars(
                select(ParcelEvent)
                .where(ParcelEvent.parcel_id == parcel_id)
                .order_by(ParcelEvent.occurred_at)
            )
        ]
        if not public:
            result.update(
                holder=entity.holder,
                warehouse=entity.warehouse,
                truck=entity.truck,
                tour=entity.tour,
            )
            result["transfers"] = [
                {
                    "id": t.id,
                    "sender": t.sender,
                    "destination": t.destination,
                    "received": t.received_at is not None,
                }
                for t in session.scalars(select(Transfer).where(Transfer.parcel_id == parcel_id))
            ]
        return result

    @app.get("/tracking/changes")
    def changes(request: Request, principal: Caller, session: Database):
        # A fresh access-filtered snapshot also works across independent replicas.
        return {"at": now().isoformat() + "Z", "parcels": parcels(principal, session)}

    @app.get("/tracking/incidents")
    def incidents(principal: Caller, session: Database):
        principal.require("Tour", "Support")
        return [
            {
                "id": item.id,
                "payload": item.payload,
                "status": "À qualifier — aucune décision automatique",
            }
            for item in session.scalars(
                select(Incident).order_by(Incident.recorded_at.desc()).limit(100)
            )
        ]

    return app


def factory():
    return build_app()
