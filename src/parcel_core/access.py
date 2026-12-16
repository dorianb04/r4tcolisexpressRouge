from fastapi import HTTPException
from sqlalchemy import or_, select

from parcel_core.database import Access, Parcel, Transfer


def visible_parcels(session, principal):
    query = select(Parcel)
    if principal.roles.intersection({"Tour", "Support", "Worker"}):
        return query
    grants = session.scalars(select(Access).where(Access.subject == principal.subject)).all()
    conditions = []
    for grant in grants:
        if grant.kind == "parcel" and principal.roles.intersection({"Client", "Sender"}):
            conditions.append(Parcel.id == grant.resource)
        if grant.kind == "warehouse" and "Workshop" in principal.roles:
            inbound = select(Transfer.parcel_id).where(
                Transfer.destination == grant.resource, Transfer.received_at.is_(None)
            )
            conditions.append(or_(Parcel.warehouse == grant.resource, Parcel.id.in_(inbound)))
        if grant.kind == "tour" and "Driver" in principal.roles:
            conditions.append(
                or_(
                    Parcel.tour == grant.resource,
                    Parcel.last_tour == grant.resource,
                    Parcel.id.in_(
                        select(Transfer.parcel_id).where(
                            Transfer.tour == grant.resource, Transfer.received_at.is_(None)
                        )
                    ),
                )
            )
    return query.where(or_(*conditions) if conditions else False)


def get_parcel(session, principal, parcel_id, *, lock=False):
    query = visible_parcels(session, principal).where(Parcel.id == parcel_id)
    if lock:
        query = query.with_hint(Parcel, "WITH (UPDLOCK, HOLDLOCK)", dialect_name="mssql")
    parcel = session.scalar(query)
    if parcel is None:
        raise HTTPException(404, "Colis introuvable")
    return parcel


def require_warehouse(session, principal, warehouse):
    if "Tour" not in principal.roles and not session.get(
        Access, (principal.subject, "warehouse", warehouse)
    ):
        raise HTTPException(403, "Réception réservée au responsable du dépôt destinataire")
