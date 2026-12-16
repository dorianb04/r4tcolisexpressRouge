from datetime import timedelta

from fastapi import Request
from sqlalchemy import case, select, true

from parcel_core.access import get_parcel, visible_parcels
from parcel_core.app import Caller, Database, create_app
from parcel_core.contract import tower_alerts
from parcel_core.database import (
    Access,
    ClaimInstruction,
    Constraint,
    ExceptionCase,
    Incident,
    Parcel,
    ParcelEvent,
    Position,
    Route,
    Transfer,
    now,
)
from parcel_core.journey import STAGE_INDEX, STAGES, delay_basis, progress, receipt_destination


def describe(session, parcel, *, public=False):
    constraints = session.scalars(
        select(Constraint).where(Constraint.parcel_id == parcel.id, Constraint.active == true())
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
    fresh = position is not None and timedelta(0) <= now() - position.occurred_at <= timedelta(minutes=2)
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
        "constraints": [] if public else [{"reference": c.id, "reason": c.reason} for c in constraints],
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
            describe(session, p, public=bool(principal.roles.intersection({"Client", "Sender"})))
            for p in session.scalars(visible_parcels(session, principal).order_by(
                case((Parcel.stage == "À réconcilier", 1), else_=0).asc(), Parcel.id,
            ).limit(200))
        ]

    @app.get("/tracking/parcels/{parcel_id}")
    def parcel(parcel_id: str, principal: Caller, session: Database):
        entity = get_parcel(session, principal, parcel_id)
        public = bool(principal.roles.intersection({"Client", "Sender"}))
        result = describe(session, entity, public=public)
        titles = {
            "receive": "Réception confirmée",
            "inspect": "Contrôle effectué",
            "release": "Sortie validée — réception suivante attendue",
            "load": "Chargement confirmé",
            "deliver": "Livraison confirmée",
            "fail": "Tentative non aboutie",
            "return": "Retour réceptionné",
            "return-approved": "Instruction de retour validée",
            "photo-assessment": "Suggestion IA — contrôle humain attendu",
            "delay-claim": "Demande d'indemnisation transmise au support",
        }
        events = session.scalars(
            select(ParcelEvent).where(ParcelEvent.parcel_id == parcel_id)
            .order_by(ParcelEvent.occurred_at, ParcelEvent.id)
        ).all()
        result["progress"] = progress(entity, events, blocked=result["blocked"])
        latest_position = session.scalar(
            select(Position).where(Position.tour == entity.tour)
            .order_by(Position.occurred_at.desc())
        ) if entity.tour else None
        claim = next(
            (case for case in result["exceptions"] if case["kind"] == "Indemnisation"), None
        )
        if claim:
            instruction = session.get(ClaimInstruction, claim["id"])
            claim = {
                **claim,
                "financial_status": claim["status"],
                "financial_next_action": claim["next_action"],
            }
            claim.update(
                status=instruction.status if instruction else "À instruire",
                next_action=instruction.next_action if instruction else claim["next_action"],
                response=instruction.published_response if instruction else None,
                simulated=True,
                version=instruction.version if instruction else 0,
                can_confirm_resolution=any(
                    event.action == "delay-claim" and event.actor == principal.subject
                    for event in events
                ) and instruction is not None and instruction.status == "Réponse simulée",
            )
        basis = delay_basis(entity, latest_position, events)
        result["delay_claim"] = {"available": bool(basis) and claim is None, "basis": basis,
                                 "request": claim}
        result["events"] = [
            {
                "title": titles.get(e.action, e.action),
                "occurred_at": e.occurred_at.isoformat() + "Z",
                "recorded_at": e.recorded_at.isoformat() + "Z",
                **({} if public else {"actor": e.actor, "data": e.data}),
            }
            for e in events if not public or e.action != "photo-assessment"
        ]
        result["transport"] = None
        loaded = next((e for e in reversed(events) if e.action == "load"), None)
        if entity.stage == "Acheminement" and entity.tour and loaded:
            points = session.scalars(
                select(Position).where(
                    Position.tour == entity.tour, Position.truck == entity.truck,
                    Position.occurred_at >= loaded.occurred_at,
                    Position.occurred_at >= now() - timedelta(minutes=30),
                ).order_by(Position.occurred_at.desc()).limit(60)
            ).all()
            fresh = bool(points) and timedelta(0) <= now() - points[0].occurred_at <= timedelta(minutes=2)
            result["transport"] = {
                "fresh": fresh,
                "simulated": all(point.simulated for point in points) if points else True,
                "position": [points[0].longitude, points[0].latitude] if fresh else None,
                "position_at": points[0].occurred_at.isoformat() + "Z" if points else None,
                "trace": [[point.longitude, point.latitude] for point in reversed(points)],
            }
        if not public:
            pending = session.scalars(select(Transfer).where(
                Transfer.parcel_id == parcel_id, Transfer.received_at.is_(None),
            )).all()
            destination = receipt_destination(entity, pending)
            result["can_receive"] = bool(
                destination and principal.roles.intersection({"Workshop", "Tour"})
                and ("Tour" in principal.roles or session.get(
                    Access, (principal.subject, "warehouse", destination),
                ))
            )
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

    @app.get("/tracking/network")
    def network(principal: Caller, session: Database):
        principal.require("Tour", "Support")
        entities = session.scalars(select(Parcel).order_by(Parcel.id)).all()
        blocked = set(session.scalars(select(Constraint.parcel_id).where(Constraint.active == true())))
        delayed = set(session.scalars(select(ExceptionCase.parcel_id).where(
            ExceptionCase.kind == "Retard", ExceptionCase.status != "Résolu",
        )))
        nodes, links = {}, {}

        def place(label, kind):
            key = f"{kind}:{label}"
            if key not in nodes:
                nodes[key] = {"id": key, "label": label, "kind": kind, "parcels": 0,
                              "blocked": 0, "delayed": 0, "awaiting": 0}
            return nodes[key]

        route_trucks = {route.id: route.truck for route in session.scalars(select(Route))}
        trucks = set(route_trucks.values())
        for truck in sorted(trucks):
            place(truck, "truck")
        delivered = place("Livraisons confirmées", "delivery")
        for entity in entities:
            warehouse = place(entity.warehouse, "workshop")
            if entity.stage == "Livré":
                current = delivered
                truck = route_trucks.get(entity.last_tour)
                if truck:
                    source = place(truck, "truck")
                    key = source["id"], delivered["id"]
                    if key not in links:
                        links[key] = {"source": key[0], "target": key[1],
                                      "received": 0, "awaiting": 0}
                    links[key]["received"] += 1
            elif entity.truck:
                current = place(entity.truck, "truck")
            elif entity.holder == entity.warehouse:
                current = warehouse
            else:
                warehouse["awaiting"] += 1
                continue
            current["parcels"] += 1
            current["blocked"] += entity.id in blocked
            current["delayed"] += entity.id in delayed
        for transfer in session.scalars(select(Transfer)):
            source = place(transfer.sender, "truck" if transfer.sender in trucks else "workshop")
            destination = place(
                transfer.destination, "truck" if transfer.destination in trucks else "workshop"
            )
            key = source["id"], destination["id"]
            if key not in links:
                links[key] = {"source": key[0], "target": key[1], "received": 0, "awaiting": 0}
            links[key]["received" if transfer.received_at else "awaiting"] += 1
        return {
            "stages": [
                {"label": label, "count": sum(
                    STAGE_INDEX.get(entity.stage) == index for entity in entities
                )}
                for index, label in enumerate(STAGES)
            ],
            "returned": sum(entity.stage == "Retourné" for entity in entities),
            "unreconciled": sum(
                entity.stage not in STAGE_INDEX and entity.stage != "Retourné" for entity in entities
            ),
            "nodes": list(nodes.values()), "links": list(links.values()),
            "alerts": tower_alerts(session, entities),
            "at": now().isoformat() + "Z",
        }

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
