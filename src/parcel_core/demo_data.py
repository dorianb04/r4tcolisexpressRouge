"""Explicit additive synthetic scenarios, separate from unreconciled legacy parcels."""

import hashlib
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

from fastapi import Response
from sqlalchemy import func, select

from operations.main import Command, apply_command, open_delay_claim
from parcel_core.auth import Principal
from parcel_core.database import (
    Access,
    Base,
    Constraint,
    ExceptionCase,
    Parcel,
    ParcelEvent,
    Position,
    Proof,
    Route,
    Transfer,
    now,
    sessions_for,
)
from r4t_ai.damage_fixtures import fixture_image

DATASET = "r4t-global-v1"
PARCELS = tuple(f"GLOBAL-{index:03d}" for index in range(1, 13))
NOTICE = "SYNTHETIQUE : exercice uniquement, ni mouvement réel ni décision financière."
WORKSHOP = Principal("demo-workshop", frozenset({"Workshop"}))
DRIVER = Principal("demo-driver", frozenset({"Driver"}))
SUPERVISOR = Principal("demo-tour", frozenset({"Tour"}))
SUPPORT = Principal("demo-support", frozenset({"Support"}))


def key(label):
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"{DATASET}:{label}"))


def seed_global(engine, settings):
    if settings.environment not in {"local", "dev"}:
        raise ValueError("Synthetic data is restricted to local/dev")
    if engine.dialect.name != "sqlite" and not settings.proof_endpoint:
        raise ValueError("Private proof storage is required before preparing synthetic deliveries")
    factory = sessions_for(engine)
    with factory() as session:
        anchor = session.get(ParcelEvent, key("anchor"))
        if anchor:
            if anchor.data.get("dataset") != DATASET:
                raise ValueError("Synthetic dataset ownership conflict")
            instant = datetime.fromisoformat(anchor.data["prepared_at"])
            if session.get(ParcelEvent, key("ready")):
                return {"dataset": DATASET, "parcels": 12, "created": False}
        else:
            if session.scalar(select(Parcel.id).where(Parcel.id.in_(PARCELS)).limit(1)):
                raise ValueError("Reserved GLOBAL references already exist; no data overwritten")
            instant = now().replace(microsecond=0)
            for parcel_id in PARCELS:
                session.add(Parcel(
                    id=parcel_id,
                    warehouse="DEMO-TRI" if parcel_id == "GLOBAL-005" else "DEMO-TOURS",
                    stage="Expédition" if parcel_id == "GLOBAL-012" else "Prise en charge",
                    holder="Expéditeur fictif",
                    reference_eta=instant + timedelta(minutes=25),
                    contract_due=instant + timedelta(days=3),
                ))
            for route_id, truck in [("GLOBAL-TOUR", "GLOBAL-T12"), ("GLOBAL-TOUR-2", "GLOBAL-T13")]:
                if session.get(Route, route_id):
                    raise ValueError("Reserved synthetic route already exists")
                session.add(Route(
                    id=route_id, truck=truck,
                    geometry=[[0.6848, 47.3941], [0.7000, 47.4000], [0.7200, 47.4100]],
                    duration_seconds=1800, source="synthetic-demo",
                ))
            session.flush()
            session.add(ParcelEvent(
                id=key("anchor"), parcel_id=PARCELS[0], action="demo-created",
                actor="maintenance-demo", occurred_at=instant - timedelta(hours=5),
                data={"dataset": DATASET, "synthetic": True,
                      "prepared_at": instant.isoformat(), "note": NOTICE},
            ))
            for subject in ("demo-client", "demo-sender"):
                for parcel_id in PARCELS:
                    session.merge(Access(subject=subject, kind="parcel", resource=parcel_id))
            for subject in ("demo-workshop", "demo-support", "demo-tour"):
                session.merge(Access(subject=subject, kind="warehouse", resource="DEMO-TOURS"))
            session.merge(Access(subject="demo-tour", kind="warehouse", resource="DEMO-TRI"))
            for tour in ("GLOBAL-TOUR", "GLOBAL-TOUR-2"):
                session.merge(Access(subject="demo-driver", kind="tour", resource=tour))
            session.commit()

    def command(parcel_id, action, minutes_ago, principal=WORKSHOP, **kwargs):
        event_id = key(f"{parcel_id}:{action}")
        with factory() as session:
            prior = session.get(ParcelEvent, event_id)
            version = prior.data["expected_version"] if prior else session.get(
                Parcel, parcel_id,
            ).version
            return apply_command(session, principal, parcel_id, Command(
                event_id=event_id, expected_version=version, action=action,
                occurred_at=(instant - timedelta(minutes=minutes_ago)).replace(tzinfo=UTC),
                note=NOTICE, **kwargs,
            ))

    def proof(parcel_id, purpose, principal):
        proof_id = key(f"{parcel_id}:proof:{purpose}")
        with factory() as session:
            if session.get(Proof, proof_id):
                return proof_id
            data = fixture_image("intact")
            digest = hashlib.sha256(data).hexdigest()
            if settings.environment == "local":
                directory = Path(settings.proof_directory)
                directory.mkdir(parents=True, exist_ok=True)
                path = directory / proof_id
                if path.exists():
                    if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
                        raise ValueError("Existing synthetic proof differs; refusing overwrite")
                else:
                    with path.open("xb") as target:
                        target.write(data)
            else:
                from azure.identity import DefaultAzureCredential
                from azure.storage.blob import BlobServiceClient, ContentSettings

                with BlobServiceClient(
                    settings.proof_endpoint, DefaultAzureCredential(),
                ) as storage:
                    blob = storage.get_blob_client("preuves", proof_id)
                    if blob.exists():
                        if hashlib.sha256(blob.download_blob().readall()).hexdigest() != digest:
                            raise ValueError("Existing synthetic blob differs; refusing overwrite")
                    else:
                        blob.upload_blob(
                            data, overwrite=False, metadata={"synthetic": "true", "dataset": DATASET},
                            content_settings=ContentSettings(content_type="image/jpeg"),
                        )
            session.add(Proof(
                id=proof_id, parcel_id=parcel_id, actor=principal.subject, digest=digest,
                media_type="image/jpeg", purpose=purpose, created_at=instant,
            ))
            session.commit()
        return proof_id

    for parcel_id in PARCELS:
        if parcel_id in {"GLOBAL-003", "GLOBAL-012"}:
            continue
        principal = SUPERVISOR if parcel_id == "GLOBAL-005" else WORKSHOP
        command(parcel_id, "receive", 180, principal)
        command(
            parcel_id, "inspect", 170, principal,
            condition="Anomalie" if parcel_id == "GLOBAL-002" else "Conforme",
        )
        if parcel_id in {"GLOBAL-002", "GLOBAL-004"}:
            continue
        if parcel_id == "GLOBAL-005":
            command(parcel_id, "release", 160, principal, destination="DEMO-TOURS")
            continue
        tour = "GLOBAL-TOUR" if parcel_id in {"GLOBAL-001", "GLOBAL-006", "GLOBAL-010"} else "GLOBAL-TOUR-2"
        truck = "GLOBAL-T12" if tour == "GLOBAL-TOUR" else "GLOBAL-T13"
        command(parcel_id, "release", 160, destination=truck, tour=tour)
        if parcel_id == "GLOBAL-006":
            continue
        command(parcel_id, "load", 150, DRIVER, truck=truck, tour=tour)
        if parcel_id in {"GLOBAL-007", "GLOBAL-011"}:
            with factory() as session:
                if not session.get(ParcelEvent, key(f"{parcel_id}:deliver")):
                    session.get(Parcel, parcel_id).contract_due = instant + timedelta(
                        minutes=-120 if parcel_id == "GLOBAL-011" else 60,
                    )
                    session.commit()
            command(parcel_id, "deliver", 60, DRIVER, proof_id=proof(parcel_id, "deliver", DRIVER))
        if parcel_id == "GLOBAL-008":
            event_id = key(f"{parcel_id}:fail")
            with factory() as session:
                prior = session.get(ParcelEvent, event_id)
                apply_command(session, DRIVER, parcel_id, Command(
                    event_id=event_id,
                    expected_version=prior.data["expected_version"] if prior else session.get(
                        Parcel, parcel_id,
                    ).version,
                    action="fail", occurred_at=(instant - timedelta(minutes=60)).replace(tzinfo=UTC),
                    note="Absent", proof_id=proof(parcel_id, "fail", DRIVER),
                ))

    with factory() as session:
        for parcel_id in ("GLOBAL-009", "GLOBAL-010"):
            if not session.get(Constraint, (key("recall"), parcel_id)):
                session.add(Constraint(
                    id=key("recall"), parcel_id=parcel_id, reason=NOTICE + " Rappel ciblé.",
                    source=DATASET,
                ))
                session.add(ExceptionCase(
                    id=f"recall-{parcel_id}", parcel_id=parcel_id, kind="Rappel",
                    owner="demo-tour", next_action="Ne pas remettre ; organiser le retour fictif",
                    due_at=instant + timedelta(hours=2),
                ))
        if not session.get(ParcelEvent, "return-GLOBAL-009"):
            session.add(ParcelEvent(
                id="return-GLOBAL-009", parcel_id="GLOBAL-009", action="return-approved",
                actor=SUPERVISOR.subject, occurred_at=instant - timedelta(minutes=30),
                recorded_at=instant - timedelta(minutes=30),
                data={"destination": "DEMO-TOURS", "reason": NOTICE},
            ))
        session.commit()
    command(
        "GLOBAL-009", "return", 10, proof_id=proof("GLOBAL-009", "return", WORKSHOP),
        destination="DEMO-TOURS",
    )
    with factory() as session:
        for parcel_id, kind, case_id in [
            ("GLOBAL-001", "Retard", "delay-GLOBAL-001"),
        ]:
            if not session.get(ExceptionCase, case_id):
                session.add(ExceptionCase(
                    id=case_id, parcel_id=parcel_id, kind=kind, owner="demo-support",
                    status="À instruire",
                    next_action=NOTICE + " Vérifier les faits et la recevabilité.",
                    due_at=instant + timedelta(hours=2),
                ))
        for tour in ("GLOBAL-TOUR", "GLOBAL-TOUR-2"):
            route = session.get(Route, tour)
            if not route.started_at:
                route.started_at = instant - timedelta(minutes=5)
                route.progress_seconds = 300
                route.delay_seconds = 1200
                route.hold_until = instant + timedelta(minutes=20)
            for sequence in range(1, 4):
                elapsed = 300 - (3 - sequence) * 20
                fraction = elapsed / route.duration_seconds * 2
                start, end = route.geometry[:2]
                longitude = start[0] + (end[0] - start[0]) * fraction
                latitude = start[1] + (end[1] - start[1]) * fraction
                position_id = key(f"{tour}:position:{sequence}")
                if not session.get(Position, position_id):
                    session.add(Position(
                        id=position_id, tour=tour, truck=route.truck, sequence=sequence,
                        longitude=longitude, latitude=latitude,
                        occurred_at=instant - timedelta(seconds=(3 - sequence) * 20),
                        eta=instant + timedelta(minutes=45), simulated=True,
                    ))
        session.commit()

    with factory() as session:
        open_delay_claim(session, Principal("demo-client", frozenset({"Client"})), "GLOBAL-011")

    from operations.quality import CreateCase, Source, create_case
    from operations.receipts import CreateManifest, create_manifest

    with factory() as session:
        create_manifest(CreateManifest(
            event_id=key("manifest"), expected_version=0, warehouse="DEMO-TOURS",
            expected=["GLOBAL-002", "GLOBAL-003"],
            window_start=(instant - timedelta(hours=4)).replace(tzinfo=UTC),
            window_end=(instant - timedelta(minutes=5)).replace(tzinfo=UTC),
        ), WORKSHOP, session, Response())
    with factory() as session:
        create_case(CreateCase(
            event_id=key("quality"), expected_version=0, parcel_id="GLOBAL-002",
            source=Source(kind="event", id=key("GLOBAL-002:inspect")),
            finding=NOTICE + " Emballage abîmé, contenu non contrôlé.",
            scope="GLOBAL-002 uniquement", owner=SUPPORT.subject,
            next_action="Investiguer sans lever le blocage",
            due_at=(instant + timedelta(days=1)).replace(tzinfo=UTC),
        ), SUPPORT, session)
    with factory() as session:
        session.add(ParcelEvent(
            id=key("ready"), parcel_id=PARCELS[0], action="demo-ready",
            actor="maintenance-demo", occurred_at=instant,
            data={"dataset": DATASET, "synthetic": True, "note": NOTICE},
        ))
        session.commit()
    return {"dataset": DATASET, "parcels": 12, "created": True}


def check_consistency(engine):
    """Return observed invariants, not a financial or operational certification."""
    with sessions_for(engine)() as session:
        failures = {}
        for table in Base.metadata.sorted_tables:
            for foreign_key in table.foreign_keys:
                column, parent = foreign_key.parent, foreign_key.column
                missing = session.scalar(select(func.count()).select_from(
                    table.outerjoin(parent.table, column == parent),
                ).where(column.is_not(None), parent.is_(None)))
                if missing:
                    failures[f"{table.name}.{column.name}"] = missing
        multiple = session.execute(select(Transfer.parcel_id).where(
            Transfer.received_at.is_(None),
        ).group_by(Transfer.parcel_id).having(func.count() > 1)).all()
        if multiple:
            failures["multiple_pending_transfers"] = len(multiple)
        custody = 0
        for parcel in session.scalars(select(Parcel)):
            loaded = bool(parcel.truck and parcel.tour)
            if (
                bool(parcel.truck) != bool(parcel.tour)
                or loaded != (parcel.stage == "Acheminement")
            ):
                custody += 1
        if custody:
            failures["stage_transport_mismatch"] = custody
        proof_errors = 0
        for proof in session.scalars(select(Proof).where(Proof.used_by.is_not(None))):
            event = session.get(ParcelEvent, proof.used_by)
            if (
                event is None or event.parcel_id != proof.parcel_id
                or event.actor != proof.actor or event.action != proof.purpose
                or event.data.get("proof_id") != proof.id
            ):
                proof_errors += 1
        if proof_errors:
            failures["consumed_proof_event_mismatch"] = proof_errors
        stages = dict(session.execute(select(Parcel.stage, func.count()).group_by(Parcel.stage)).all())
        return {"stages": stages, "foreign_key_or_custody_errors": failures}
