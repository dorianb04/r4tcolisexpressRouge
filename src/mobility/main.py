import math
import uuid
from datetime import timedelta
from itertools import pairwise

from fastapi import HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, true

from mobility.maps import azure_headers, route
from parcel_core.access import get_parcel
from parcel_core.app import Caller, Database, create_app
from parcel_core.database import (
    Constraint,
    ExceptionCase,
    Outbox,
    Parcel,
    ParcelEvent,
    Position,
    Proposal,
    Route,
    Transfer,
    now,
)


class RouteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tour: str = Field(pattern=r"^[a-zA-Z0-9-]{1,60}$")
    truck: str = Field(min_length=1, max_length=80)
    waypoints: list[tuple[float, float]] = Field(min_length=2, max_length=25)


class Delay(BaseModel):
    model_config = ConfigDict(extra="forbid")
    incident_id: uuid.UUID
    seconds: int = Field(ge=0, le=86400)


class Replan(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: str = Field(min_length=1, max_length=500)


def interpolate(points, fraction):
    lengths = [
        math.hypot((b[0] - a[0]) * math.cos(math.radians((a[1] + b[1]) / 2)), b[1] - a[1])
        for a, b in pairwise(points)
    ]
    distance = max(0, min(1, fraction)) * sum(lengths)
    for (a, b), length in zip(pairwise(points), lengths):
        if distance <= length and length > 0:
            weight = distance / length
            return [a[0] + (b[0] - a[0]) * weight, a[1] + (b[1] - a[1]) * weight]
        distance -= length
    return points[-1]


def build_app(settings=None, engine=None):
    app = create_app("mobility", settings, engine)

    def find_route(session, tour):
        entity = session.scalar(
            select(Route)
            .where(Route.id == tour)
            .with_hint(Route, "WITH (UPDLOCK, HOLDLOCK)", dialect_name="mssql")
        )
        if entity is None:
            raise HTTPException(404, "Tournée introuvable")
        return entity

    @app.post("/mobility/routes")
    def create_route(body: RouteRequest, request: Request, principal: Caller, session: Database):
        principal.require("Tour")
        if session.get(Route, body.tour):
            raise HTTPException(409, "Tournée existante")
        if any(not (-180 <= lon <= 180 and -90 <= lat <= 90) for lon, lat in body.waypoints):
            raise HTTPException(422, "Coordonnées hors limites")
        points, duration, source = route(request.app.state.settings, body.waypoints)
        session.add(
            Route(
                id=body.tour,
                truck=body.truck,
                geometry=points,
                duration_seconds=duration,
                source=source,
            )
        )
        session.commit()
        return {"tour": body.tour, "source": source, "duration_seconds": duration}

    @app.get("/mobility/fleet")
    def fleet(principal: Caller, session: Database):
        principal.require("Tour", "Support", "Worker")
        parcels = session.scalars(select(Parcel)).all()
        pending = session.scalars(select(Transfer).where(Transfer.received_at.is_(None))).all()
        blocked = set(session.scalars(select(Constraint.parcel_id).where(Constraint.active == true())))
        returning = set(session.scalars(select(ParcelEvent.parcel_id).where(
            ParcelEvent.action == "return-approved",
        )))
        cases = session.scalars(select(ExceptionCase).where(ExceptionCase.status != "Résolu")).all()
        result = []
        for item in session.scalars(select(Route)):
            position = session.scalar(
                select(Position).where(Position.tour == item.id).order_by(Position.sequence.desc())
            )
            fresh = position and timedelta(0) <= now() - position.occurred_at <= timedelta(minutes=2)
            waiting = {transfer.parcel_id for transfer in pending if transfer.tour == item.id}
            assigned = [
                parcel for parcel in parcels
                if parcel.tour == item.id or parcel.last_tour == item.id or parcel.id in waiting
            ]
            assigned_ids = {parcel.id for parcel in assigned}
            remaining = [
                parcel for parcel in assigned
                if (parcel.tour == item.id and parcel.stage == "Acheminement"
                    or parcel.id in waiting)
                and parcel.id not in blocked and parcel.id not in returning
            ]
            result.append(
                {
                    "tour": item.id,
                    "truck": item.truck,
                    "source": item.source,
                    "geometry": item.geometry,
                    "started": item.started_at is not None and item.completed_at is None,
                    "position": [position.longitude, position.latitude] if fresh else None,
                    "position_at": position.occurred_at.isoformat() + "Z" if position else None,
                    "eta": position.eta.isoformat() + "Z" if fresh else None,
                    "status": "GPS simulé" if fresh else "Position indisponible",
                    "delay_seconds": item.delay_seconds,
                    "version": item.version,
                    "completed": item.completed_at is not None,
                    "route_state": (
                        "Trajet terminé" if item.completed_at else "À démarrer" if not item.started_at
                        else "À l'arrêt — incident simulé"
                        if item.hold_until and item.hold_until > now() else "En route"
                    ),
                    "progress_percent": round(
                        min(100, max(0, item.progress_seconds / item.duration_seconds * 100)), 1
                    ) if item.duration_seconds > 0 else None,
                    "counts": {
                        "assigned": len(assigned),
                        "onboard": sum(parcel.tour == item.id for parcel in assigned),
                        "to_load": len(waiting),
                        "remaining": len(remaining),
                        "delivered": sum(
                            parcel.stage == "Livré" and parcel.last_tour == item.id
                            for parcel in assigned
                        ),
                        "blocked": len(assigned_ids & blocked),
                        "returns": sum(
                            parcel.stage == "Retourné" or parcel.id in returning
                            for parcel in assigned
                        ),
                        "late": sum(
                            bool(fresh and parcel.reference_eta and parcel.tour == item.id
                                 and (position.eta - parcel.reference_eta).total_seconds()
                                 > app.state.settings.delay_minutes * 60)
                            for parcel in assigned
                        ),
                        "open_cases": sum(case.parcel_id in assigned_ids for case in cases),
                    },
                }
            )
        return result

    @app.post("/mobility/routes/{tour}/start")
    def start(tour: str, principal: Caller, session: Database):
        principal.require("Tour", "Worker")
        item = find_route(session, tour)
        if item.completed_at is not None:
            raise HTTPException(409, "Trajet terminé ; créer une nouvelle tournée")
        if item.started_at is None:
            item.started_at = now()
            session.commit()
        return {"status": "started", "tour": tour}

    @app.post("/mobility/routes/{tour}/delay")
    def delay(tour: str, body: Delay, principal: Caller, session: Database):
        principal.require("Tour")
        item = find_route(session, tour)
        payload = {"tour": tour, "seconds": body.seconds, "simulated": True}
        prior = session.get(Outbox, str(body.incident_id))
        if prior:
            if prior.kind != "traffic.simulated" or prior.payload != payload:
                raise HTTPException(409, "Incident déjà utilisé")
            return {"duplicate": True}
        if item.started_at is None or item.completed_at is not None:
            raise HTTPException(409, "Perturbation réservée à une tournée en cours")
        item.delay_seconds += body.seconds
        item.hold_until = max(now(), item.hold_until or now()) + timedelta(seconds=body.seconds)
        session.add(Outbox(id=str(body.incident_id), kind="traffic.simulated", payload=payload))
        session.commit()
        return {"delay_seconds": item.delay_seconds, "simulated": True}

    @app.post("/mobility/routes/{tour}/tick")
    def tick(tour: str, principal: Caller, session: Database):
        principal.require("Worker", "Tour")
        item = find_route(session, tour)
        if item.started_at is None:
            raise HTTPException(409, "Tournée non démarrée")
        stamp = now()
        prior = session.scalar(
            select(Position).where(Position.tour == tour).order_by(Position.sequence.desc())
        )
        if item.completed_at:
            return {"id": prior.id if prior else None, "duplicate": True, "completed": True}
        if prior and (stamp - prior.occurred_at).total_seconds() < 30:
            return {"id": prior.id, "duplicate": True}
        since = max(item.started_at, prior.occurred_at if prior else item.started_at)
        moving = max(0, (stamp - max(since, item.hold_until or since)).total_seconds())
        progress = min(item.duration_seconds, item.progress_seconds + moving)
        coordinates = interpolate(item.geometry, progress / item.duration_seconds)
        item.progress_seconds = progress
        remaining = max(0, (item.hold_until - stamp).total_seconds()) if item.hold_until else 0
        remaining += item.duration_seconds - progress
        if progress >= item.duration_seconds:
            item.completed_at = stamp
        position = Position(
            id=str(uuid.uuid4()),
            tour=tour,
            truck=item.truck,
            sequence=prior.sequence + 1 if prior else 1,
            longitude=coordinates[0],
            latitude=coordinates[1],
            occurred_at=stamp,
            eta=stamp + timedelta(seconds=remaining),
            simulated=True,
        )
        session.add(position)
        session.add(
            Outbox(
                id=position.id,
                kind="position.simulated",
                payload={
                    "CamionId": item.truck,
                    "TourneeId": tour,
                    "Latitude": position.latitude,
                    "Longitude": position.longitude,
                    "HorodatageEvenement": stamp.isoformat() + "Z",
                    "Simulee": True,
                    "EventId": position.id,
                },
            )
        )
        session.commit()
        return {"id": position.id, "eta": position.eta.isoformat() + "Z", "duplicate": False}

    @app.post("/mobility/routes/{tour}/proposals")
    def propose(tour: str, body: Replan, request: Request, principal: Caller, session: Database):
        principal.require("Tour")
        item = find_route(session, tour)
        if not item.started_at:
            raise HTTPException(409, "Démarrer la tournée avant une replanification")
        start_point = interpolate(item.geometry, item.progress_seconds / item.duration_seconds)
        points, duration, source = route(
            request.app.state.settings, [start_point, item.geometry[-1]]
        )
        proposal = Proposal(
            id=str(uuid.uuid4()),
            tour=tour,
            route_version=item.version,
            geometry=points,
            duration_seconds=duration,
            reason=body.reason,
        )
        session.add(proposal)
        session.commit()
        return {
            "id": proposal.id,
            "duration_seconds": duration,
            "source": source,
            "status": "Proposé — non appliqué",
        }

    @app.post("/mobility/proposals/{proposal_id}/approve")
    def approve(proposal_id: str, principal: Caller, session: Database):
        principal.require("Tour")
        proposal = session.get(Proposal, proposal_id)
        if not proposal:
            raise HTTPException(404, "Proposition introuvable")
        item = find_route(session, proposal.tour)
        if proposal.approved_at:
            return {"status": "Déjà approuvé"}
        if proposal.route_version != item.version:
            raise HTTPException(409, "La tournée a changé ; recalculer la proposition")
        proposal.approved_at, proposal.approved_by = now(), principal.subject
        item.geometry, item.duration_seconds = proposal.geometry, proposal.duration_seconds
        item.started_at, item.progress_seconds = now(), 0
        item.version += 1
        session.add(
            Outbox(
                id=str(uuid.uuid4()),
                kind="route.approved",
                payload={
                    "tour": item.id,
                    "proposal": proposal_id,
                    "actor": principal.subject,
                },
            )
        )
        session.commit()
        return {"status": "Approuvé", "tour": item.id}

    @app.get("/mobility/maps-token")
    def maps_token(request: Request, principal: Caller):
        principal.require("Tour", "Support")
        return authorize_map(request.app.state.settings)

    @app.get("/mobility/parcels/{parcel_id}/maps-token")
    def parcel_maps_token(
        parcel_id: str, request: Request, principal: Caller, session: Database
    ):
        principal.require("Client", "Sender")
        parcel = get_parcel(session, principal, parcel_id)
        if parcel.stage != "Acheminement" or not parcel.tour or not parcel.truck:
            raise HTTPException(409, "Carte de livraison disponible pendant l'acheminement")
        return authorize_map(request.app.state.settings)

    return app


def authorize_map(settings):
    if not settings.maps_client_id:
        raise HTTPException(503, "Azure Maps non configuré")
    token = azure_headers(settings.maps_client_id)["Authorization"][7:]
    from fastapi.responses import JSONResponse

    return JSONResponse(
        {"token": token, "client_id": settings.maps_client_id},
        headers={"Cache-Control": "no-store"},
    )

def factory():
    return build_app()
