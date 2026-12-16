"""Explicit, additive schema deployment and isolated demonstration data."""

import argparse
import os
import uuid
from datetime import UTC, timedelta

from sqlalchemy import select, text

from parcel_core.database import (
    Access,
    Base,
    Parcel,
    ParcelEvent,
    Route,
    engine_for,
    now,
    sessions_for,
)
from parcel_core.settings import Settings

TOURS = (0.6848, 47.3941)
# Fictitious DEC-001 facts of the demo parcels, as measured at pickup. The road distance comes
# from Azure Maps when available; otherwise the declared distance below is used.
DEMO_FACTS = {
    # Léa's parcel (AC-005, AC-028): big parcel from Tours to Lyon, between individuals.
    "DEMO-001": {"measured": (50, 40, 30), "waypoints": [TOURS, (4.8357, 45.7640)],
                 "distance_km": 450, "pickup_country": "France", "delivery_country": "France"},
    "DEMO-002": {"measured": (30, 20, 10), "waypoints": [TOURS, (1.9093, 47.9030)],
                 "distance_km": 115, "pickup_country": "France", "delivery_country": "France"},
    "DEMO-003": {"measured": (40, 30, 20), "waypoints": [TOURS, (4.3517, 50.8503)],
                 "distance_km": 560, "pickup_country": "France",
                 "delivery_country": "Belgique"},
}


def require_password_mirroring_exclusion(engine):
    if engine.dialect.name == "mssql" and os.getenv("R4T_PASSWORD_MIRRORING_EXCLUDED") != "true":
        raise ValueError(
            "Exclude all r4t_login_* tables from Fabric/OneLake replication and verify "
            "the exclusion before setting R4T_PASSWORD_MIRRORING_EXCLUDED=true"
        )


def migrate(engine, password_auth=False):
    if password_auth:
        require_password_mirroring_exclusion(engine)
    Base.metadata.create_all(engine)
    if password_auth:
        from parcel_core.passwords import IdentityBase

        IdentityBase.metadata.create_all(engine)


def prepare_receipt_schema(engine):
    Base.metadata.create_all(engine, tables=[
        Base.metadata.tables["r4t_receipt_manifest"],
        Base.metadata.tables["r4t_receipt_command"],
    ])


def prepare_quality_schema(engine):
    Base.metadata.create_all(engine, tables=[
        Base.metadata.tables["r4t_quality_case"],
        Base.metadata.tables["r4t_quality_command"],
    ])


def ensure_sql_principal(connection, name, client_id):
    client_id = uuid.UUID(client_id)
    sid = connection.scalar(
        text("SELECT sid FROM sys.database_principals WHERE name=:name"), {"name": name}
    )
    if sid is not None and bytes(sid) != client_id.bytes_le:
        raise ValueError(f"Existing SQL principal {name} has a different SID")
    if sid is None:
        connection.execute(
            text(f"CREATE USER [{name}] WITH SID=0x{client_id.bytes_le.hex()}, TYPE=E")
        )


def grant_sql_permissions(engine, client_ids):
    if engine.dialect.name != "mssql":
        raise ValueError("SQL grants require Fabric SQL")
    writable = {
        "operations": {
            "r4t_parcel",
            "r4t_event",
            "r4t_transfer",
            "r4t_constraint",
            "r4t_exception",
            "r4t_proof",
            "r4t_outbox",
        },
        "mobility": {"r4t_route", "r4t_position", "r4t_proposal", "r4t_outbox"},
        "tracking": set(),
        "collector": {"r4t_incident"},
        "simulator": {"r4t_outbox", "r4t_position"},
    }
    with engine.begin() as connection:
        for component, tables in writable.items():
            name = f"r4t-{component}"
            ensure_sql_principal(connection, name, client_ids[component])
            for table in Base.metadata.tables:
                if table in {"r4t_quality_case", "r4t_quality_command"}:
                    if component == "operations":
                        verbs = (
                            "SELECT, INSERT, UPDATE" if table == "r4t_quality_case"
                            else "SELECT, INSERT"
                        )
                        connection.execute(
                            text(f"GRANT {verbs} ON OBJECT::dbo.[{table}] TO [{name}]")
                        )
                    continue
                if table in {"r4t_receipt_manifest", "r4t_receipt_command"}:
                    if component == "operations":
                        verbs = (
                            "SELECT, INSERT, UPDATE" if table == "r4t_receipt_manifest"
                            else "SELECT, INSERT"
                        )
                        connection.execute(
                            text(f"GRANT {verbs} ON OBJECT::dbo.[{table}] TO [{name}]")
                        )
                    continue
                if table in {"r4t_claim_instruction", "r4t_claim_command", "r4t_claim_advisory"}:
                    verbs = {
                        ("operations", "r4t_claim_instruction"): "SELECT, INSERT, UPDATE",
                        ("operations", "r4t_claim_command"): "SELECT, INSERT",
                        ("operations", "r4t_claim_advisory"): "SELECT, INSERT",
                        ("tracking", "r4t_claim_instruction"): "SELECT",
                    }.get((component, table))
                    if verbs:
                        connection.execute(
                            text(f"GRANT {verbs} ON OBJECT::dbo.[{table}] TO [{name}]")
                        )
                    continue
                # Identifiers come only from the fixed model and component allowlist.
                connection.execute(text(f"GRANT SELECT ON OBJECT::dbo.[{table}] TO [{name}]"))
                if table in tables:
                    verbs = (
                        "UPDATE, DELETE" if component == "simulator" else "INSERT, UPDATE, DELETE"
                    )
                    connection.execute(text(f"GRANT {verbs} ON OBJECT::dbo.[{table}] TO [{name}]"))
            if "identity" in client_ids and component in {"operations", "tracking", "mobility"}:
                for table in ["r4t_login_account", "r4t_login_session"]:
                    connection.execute(text(f"GRANT SELECT ON OBJECT::dbo.[{table}] TO [{name}]"))
            if "identity" in client_ids:
                connection.execute(
                    text(
                        f"DENY SELECT, INSERT, UPDATE, DELETE "
                        f"ON OBJECT::dbo.[r4t_login_credential] TO [{name}]"
                    )
                )
        if "identity" in client_ids:
            from parcel_core.passwords import IdentityBase

            name = "r4t-identity"
            ensure_sql_principal(connection, name, client_ids["identity"])
            for table in IdentityBase.metadata.tables:
                connection.execute(
                    text(
                        f"GRANT SELECT, INSERT, UPDATE, DELETE ON OBJECT::dbo.[{table}] TO [{name}]"
                    )
                )
        if "loading" in client_ids:
            ensure_sql_principal(connection, "r4t-loading", client_ids["loading"])
            for table, verbs in {
                "TransportSimulationLots": "SELECT",
                "TransportSimulationPlans": "SELECT, INSERT, UPDATE",
                "TransportSimulationDailyBudgets": "SELECT, INSERT, UPDATE",
                "TransportSimulationReservations": "SELECT, INSERT, DELETE",
                "TransportSimulationVehicleEnergyProfiles": "SELECT",
            }.items():
                connection.execute(text(f"GRANT {verbs} ON OBJECT::dbo.[{table}] TO [r4t-loading]"))
            if "identity" in client_ids:
                connection.execute(
                    text(
                        "DENY SELECT, INSERT, UPDATE, DELETE "
                        "ON OBJECT::dbo.[r4t_login_credential] TO [r4t-loading]"
                    )
                )


def seed(engine, settings, bindings=None):
    """Seed the demo tour and parcels; returns the DEC-001 journal entries of new parcels."""
    from mobility.maps import route, route_distance_km
    from parcel_core.contract import deadline_at_pickup, due_at

    decisions = {}
    with sessions_for(engine)() as session:
        if not session.get(Route, "DEMO-TOUR"):
            points, duration, source = route(settings, [(0.6848, 47.3941), (0.7200, 47.4100)])
            session.add(
                Route(
                    id="DEMO-TOUR",
                    truck="DEMO-T12",
                    geometry=points,
                    duration_seconds=duration,
                    source=source,
                )
            )
            session.flush()
        route_record = session.get(Route, "DEMO-TOUR")
        for key in ["DEMO-001", "DEMO-002", "DEMO-003"]:
            if not session.get(Parcel, key):
                facts = dict(DEMO_FACTS[key])
                road = route_distance_km(settings, facts.pop("waypoints"))
                if road is not None:
                    facts["distance_km"] = road
                result = deadline_at_pickup(key, now().replace(tzinfo=UTC), **facts)
                decisions[key] = result.to_record()
                session.add(
                    Parcel(
                        id=key,
                        warehouse="DEMO-TOURS",
                        reference_eta=now() + timedelta(seconds=route_record.duration_seconds),
                        contract_due=due_at(result),
                    )
                )
        session.flush()
        principals = (
            bindings
            if bindings is not None
            else {
                "demo-client": ("parcel", "DEMO-001"),
                "demo-sender": ("parcel", "DEMO-001"),
                "demo-workshop": ("warehouse", "DEMO-TOURS"),
                "demo-driver": ("tour", "DEMO-TOUR"),
            }
        )
        if settings.environment == "local" and bindings is None:
            principals = {
                **principals,
                "demo-support": ("warehouse", "DEMO-TOURS"),
                "demo-tour": ("warehouse", "DEMO-TOURS"),
            }
        for subject, (kind, resource) in principals.items():
            if not session.get(Access, (subject, kind, resource)):
                session.add(Access(subject=subject, kind=kind, resource=resource))
        session.commit()
    return decisions


def import_existing(engine):
    if engine.dialect.name != "mssql":
        raise ValueError("Import requires the existing Fabric transactional SQL database")
    with sessions_for(engine)() as session:
        rows = session.execute(text(
            "SELECT Id, CONVERT(varchar(36), C01) AS Tracking, EntrepotId, C19 "
            "FROM dbo.Colis"
        )).mappings().all()
        existing = {key.casefold() for key in session.scalars(select(Parcel.id))}
        events = []
        count = 0
        for row in rows:
            if row["Tracking"].casefold() not in existing:
                session.add(
                    Parcel(
                        id=row["Tracking"],
                        source_id=row["Id"],
                        warehouse=str(row["EntrepotId"] or "À confirmer"),
                        stage="À réconcilier",
                        holder="Historique existant — à réconcilier",
                        reference_eta=None,
                        contract_due=None,
                    )
                )
                events.append(ParcelEvent(
                    id=f"legacy-import-{row['Id']}",
                    parcel_id=row["Tracking"],
                    action="legacy-import",
                    actor="maintenance-import",
                    occurred_at=now(),
                    data={
                        "source": "dbo.Colis",
                        "source_id": row["Id"],
                        "source_stage": row["C19"],
                        "custody_reconciled": False,
                        "note": "Import du statut source, pas une preuve de réception ou livraison.",
                    },
                ))
                existing.add(row["Tracking"].casefold())
                count += 1
        session.flush()
        session.add_all(events)
        session.commit()
        return count


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "command",
        choices=["prepare-auth-schema", "prepare-receipt-schema", "prepare-quality-schema",
                 "prepare-loading-schema", "migrate-business", "seed-global", "migrate", "seed",
                 "import-existing", "rotate-accounts"],
    )
    args = parser.parse_args()
    settings = Settings.from_env()
    settings.validate(require_gateway=False)
    engine = engine_for(settings)
    if args.command == "migrate-business":
        migrate(engine, password_auth=False)
    elif args.command == "prepare-loading-schema":
        from app.init_store import initialize_store

        initialize_store()
    elif args.command == "seed-global":
        from parcel_core.demo_data import seed_global

        print(seed_global(engine, settings))
    elif args.command == "prepare-quality-schema":
        prepare_quality_schema(engine)
    elif args.command == "prepare-receipt-schema":
        prepare_receipt_schema(engine)
    elif args.command == "prepare-auth-schema":
        from parcel_core.passwords import IdentityBase

        if settings.auth_mode != "password":
            raise ValueError("Authentication schema preparation requires password authentication")
        IdentityBase.metadata.create_all(engine)
    elif args.command == "migrate":
        migrate(engine, password_auth=settings.auth_mode == "password")
        if settings.auth_mode == "password":
            import json

            from parcel_core.passwords import bootstrap_accounts

            bootstrap_accounts(
                engine,
                json.loads(os.environ["R4T_BOOTSTRAP_PASSWORDS"]),
                expires_at=os.getenv("R4T_PASSWORD_EXPIRES_AT"),
            )
        if os.getenv("R4T_SQL_CLIENT_IDS"):
            import json

            grant_sql_permissions(engine, json.loads(os.environ["R4T_SQL_CLIENT_IDS"]))
    elif args.command == "seed":
        import json

        bindings = json.loads(os.getenv("R4T_DEMO_BINDINGS", "{}"))
        decisions = seed(
            engine,
            settings,
            bindings
            if settings.environment != "local" and settings.auth_mode != "password"
            else None,
        )
        for record in decisions.values():
            print(json.dumps(record, ensure_ascii=False))
    elif args.command == "rotate-accounts":
        import json

        from parcel_core.passwords import bootstrap_accounts

        if settings.auth_mode != "password":
            raise ValueError("Account rotation requires explicit password authentication")
        require_password_mirroring_exclusion(engine)
        bootstrap_accounts(
            engine,
            json.loads(os.environ["R4T_BOOTSTRAP_PASSWORDS"]),
            rotate=True,
            expires_at=os.getenv("R4T_PASSWORD_EXPIRES_AT"),
        )
    else:
        print(f"Imported {import_existing(engine)} parcels; no legacy states overwritten")
    engine.dispose()


if __name__ == "__main__":
    main()
