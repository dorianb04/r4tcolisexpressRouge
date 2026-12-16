"""Read-only adapters for the parcel service's single-tenant SQL model.

Support/Tour have global parcel visibility in parcel_core.access and global
incident visibility in tracking.main.incidents. Warehouse reception grants are
NOT a warehouse directory: that missing contract deliberately keeps readiness
and incident qualification unavailable.
"""

from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select

from parcel_core.access import get_parcel, visible_parcels
from parcel_core.auth import Principal as BusinessPrincipal
from parcel_core.database import Constraint, ExceptionCase, Incident, Parcel, ParcelEvent, Transfer

from .http import (
    SUPPORT_ROLE,
    TOUR_ROLE,
    Principal,
    ProviderUnavailable,
    ResourceKind,
    ResourceNotVisible,
    TrustedEvidence,
)


class BusinessData:
    def __init__(self, sessions, tenant_id: str):
        if str(UUID(tenant_id)) != tenant_id:
            raise ValueError("The business database requires an exact tenant UUID.")
        self.sessions = sessions
        self.tenant_id = tenant_id

    def _actor(self, principal: Principal) -> BusinessPrincipal:
        # Map only token-granted Support/Tour, whose business rules are global.
        # Never use the unnamespaced Access.subject grants for native/local users,
        # or replace this verified user oid with the gateway/SQL managed identity.
        if principal.tenant_id != self.tenant_id:
            raise ResourceNotVisible()
        try:
            valid_object = str(UUID(principal.object_id)) == principal.object_id
        except (ValueError, TypeError, AttributeError):
            valid_object = False
        roles = principal.roles.intersection({SUPPORT_ROLE, TOUR_ROLE})
        if (
            not valid_object or not roles or "access_as_user" not in principal.scopes
            or not principal.user_assertion
        ):
            raise ResourceNotVisible()
        return BusinessPrincipal(
            principal.object_id, frozenset(role.removeprefix("R4T.") for role in roles),
        )

    def read(self, principal: Principal, kind: ResourceKind, resource_id: str) -> TrustedEvidence:
        actor = self._actor(principal)
        if kind not in {"parcel", "incident"}:
            raise ResourceNotVisible()
        with self.sessions() as session:
            if kind == "incident":
                # The actual incident listing authorizer permits both roles globally;
                # Incident.payload has no parcel/warehouse ACL or typed relationship.
                actor.require("Tour", "Support")
                incident = session.get(Incident, resource_id)
                if incident is None:
                    raise ResourceNotVisible()
                data = {
                    "id": incident.id,
                    "payload": incident.payload,
                    "recorded_at": incident.recorded_at.isoformat() + "Z",
                }
            else:
                # Resolve visibility using the business query before reading dossier facts.
                allowed = session.scalar(
                    visible_parcels(session, actor)
                    .with_only_columns(Parcel.id)
                    .where(Parcel.id == resource_id)
                )
                if allowed is None:
                    raise ResourceNotVisible()
                try:
                    parcel = get_parcel(session, actor, resource_id)
                except HTTPException as exc:
                    if exc.status_code != 404:
                        raise
                    raise ResourceNotVisible() from None
                data = {
                    field: getattr(parcel, field)
                    for field in (
                        "id", "stage", "condition", "holder", "warehouse", "truck",
                        "tour", "last_tour", "version",
                    )
                }
                for field in ("reference_eta", "contract_due"):
                    value = getattr(parcel, field)
                    data[field] = value.isoformat() + "Z" if value else None
                data["constraints"] = [
                    {"id": item.id, "reason": item.reason, "source": item.source}
                    for item in session.scalars(
                        select(Constraint).where(
                            Constraint.parcel_id == resource_id, Constraint.active.is_(True),
                        ).order_by(Constraint.id)
                    )
                ]
                data["exceptions"] = [
                    {
                        "id": item.id, "kind": item.kind, "status": item.status,
                        "owner": item.owner, "next_action": item.next_action,
                        "due_at": item.due_at.isoformat() + "Z",
                    }
                    for item in session.scalars(
                        select(ExceptionCase).where(ExceptionCase.parcel_id == resource_id)
                        .order_by(ExceptionCase.created_at, ExceptionCase.id)
                    )
                ]
                data["events"] = [
                    {
                        "action": item.action, "data": item.data,
                        "occurred_at": item.occurred_at.isoformat() + "Z",
                        "recorded_at": item.recorded_at.isoformat() + "Z",
                    }
                    for item in session.scalars(
                        select(ParcelEvent).where(ParcelEvent.parcel_id == resource_id)
                        .order_by(ParcelEvent.occurred_at, ParcelEvent.id)
                    )
                ]
                data["transfers"] = [
                    {
                        "id": item.id, "sender": item.sender, "destination": item.destination,
                        "tour": item.tour,
                        "received_at": (
                            item.received_at.isoformat() + "Z" if item.received_at else None
                        ),
                    }
                    for item in session.scalars(
                        select(Transfer).where(Transfer.parcel_id == resource_id)
                        .order_by(Transfer.id)
                    )
                ]
        return TrustedEvidence(kind, resource_id, data)

    def permitted_warehouses(self, principal: Principal) -> dict[str, str]:
        self._actor(principal).require("Tour")
        raise ProviderUnavailable(
            "The business model has no authoritative warehouse ID/name directory "
            "and warehouse visibility enumeration contract. Reception grants are insufficient.",
        )

    def ready(self) -> bool:
        # Probe schema/SELECT permission without loading any resource data or migrating.
        with self.sessions() as session:
            for model in (Parcel, Constraint, ExceptionCase, ParcelEvent, Transfer, Incident):
                session.execute(select(model).limit(0))
        raise ProviderUnavailable(
            "Authoritative warehouse directory and visibility enumeration are not configured.",
        )
