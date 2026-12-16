"""Read-only adapters for the parcel service's single-tenant SQL model.

Support/Tour have global parcel visibility in parcel_core.access and global
incident visibility in tracking.main.incidents. Warehouse qualification requires
explicit r4t_access warehouse grants for the verified Entra oid and reference
names from dbo.Entrepots(Id,C02); neither role alone nor reception bypasses grant
directory visibility. No addresses, schema changes or inferred grants are used.
"""

from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import Column, Integer, MetaData, String, Table, Unicode, cast, func, select, true
from sqlalchemy.exc import SQLAlchemyError

from parcel_core.access import get_parcel, visible_parcels
from parcel_core.auth import Principal as BusinessPrincipal
from parcel_core.database import (
    Access,
    Constraint,
    ExceptionCase,
    Incident,
    Parcel,
    ParcelEvent,
    Transfer,
)

from .http import (
    SUPPORT_ROLE,
    TOUR_ROLE,
    Principal,
    ProviderUnavailable,
    ResourceKind,
    ResourceNotVisible,
    TrustedEvidence,
)

# A read-only SQL projection, deliberately absent from the shared migration metadata.
_WAREHOUSES = Table(
    "Entrepots", MetaData(), Column("Id", Integer), Column("C02", Unicode), schema="dbo",
)


class BusinessData:
    def __init__(self, sessions, tenant_id: str):
        if str(UUID(tenant_id)) != tenant_id:
            raise ValueError("The business database requires an exact tenant UUID.")
        self.sessions = sessions
        self.tenant_id = tenant_id

    def _actor(self, principal: Principal) -> BusinessPrincipal:
        # Map only verified Entra roles/oid, never native/session identifiers or
        # the gateway/SQL managed identity. Warehouse reads still require grants.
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
                            Constraint.parcel_id == resource_id, Constraint.active == true(),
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
        actor = self._actor(principal)
        if "Tour" not in actor.roles:
            raise ResourceNotVisible()
        try:
            with self.sessions() as session:
                # Do not use require_warehouse's Tour reception bypass to enumerate names.
                resources = session.scalars(
                    select(Access.resource).where(
                        Access.subject == actor.subject, Access.kind == "warehouse",
                    ),
                ).all()
                if not resources:
                    raise ResourceNotVisible()
                identifiers = []
                for resource in resources:
                    try:
                        identifier = int(resource)
                    except (ValueError, TypeError):
                        raise ProviderUnavailable("Malformed warehouse grant.") from None
                    if (
                        not isinstance(resource, str) or str(identifier) != resource
                        or not 0 < identifier <= 2147483647
                    ):
                        raise ProviderUnavailable("Malformed warehouse grant.")
                    identifiers.append(identifier)
                rows = session.execute(
                    select(_WAREHOUSES.c.Id, _WAREHOUSES.c.C02)
                    .where(_WAREHOUSES.c.Id.in_(identifiers)).order_by(_WAREHOUSES.c.Id),
                ).all()
                warehouses = {}
                for identifier, name in rows:
                    if (
                        type(identifier) is not int or not 0 < identifier <= 2147483647
                        or not isinstance(name, str) or not name.strip()
                        or str(identifier) in warehouses
                    ):
                        raise ProviderUnavailable("Malformed warehouse directory.")
                    warehouses[str(identifier)] = name
                if set(warehouses) != set(resources):
                    raise ProviderUnavailable("Granted warehouse directory entries unavailable.")
                return warehouses
        except SQLAlchemyError:
            raise ProviderUnavailable("Warehouse ACL or directory unavailable.") from None

    def ready(self) -> bool:
        # Probe schema/SELECT permission without loading any resource data or migrating.
        try:
            with self.sessions() as session:
                for model in (
                    Parcel, Constraint, ExceptionCase, ParcelEvent, Transfer, Incident, Access,
                ):
                    session.execute(select(model).limit(0))
                session.execute(select(_WAREHOUSES.c.Id, _WAREHOUSES.c.C02).limit(0))
                # Read only an ID to check for usable reference data with an explicit
                # grant. This health check never substitutes for per-user authorization.
                available = session.scalar(
                    select(_WAREHOUSES.c.Id).join(
                        Access, Access.resource == cast(_WAREHOUSES.c.Id, String(80)),
                    ).where(
                        Access.kind == "warehouse", _WAREHOUSES.c.Id > 0,
                        _WAREHOUSES.c.C02.is_not(None),
                        func.ltrim(func.rtrim(_WAREHOUSES.c.C02)) != "",
                    ).limit(1),
                )
                if available is None:
                    raise ProviderUnavailable("Warehouse directory or explicit grants unavailable.")
        except SQLAlchemyError:
            raise ProviderUnavailable(
                "Business SQL schema, warehouse ACL or directory unavailable.",
            ) from None
        return True
