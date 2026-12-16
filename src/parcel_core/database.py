import os
import struct
from datetime import UTC, datetime
from typing import ClassVar

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
    create_engine,
    event,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker
from sqlalchemy.pool import StaticPool


def now():
    return datetime.now(UTC).replace(tzinfo=None)


class Base(DeclarativeBase):
    pass


class Parcel(Base):
    __tablename__ = "r4t_parcel"
    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    source_id: Mapped[int | None] = mapped_column(Integer)
    warehouse: Mapped[str] = mapped_column(String(80))
    stage: Mapped[str] = mapped_column(String(40), default="Prise en charge")
    condition: Mapped[str] = mapped_column(String(40), default="Non contrôlé")
    holder: Mapped[str] = mapped_column(String(120), default="À confirmer")
    truck: Mapped[str | None] = mapped_column(String(80))
    tour: Mapped[str | None] = mapped_column(String(80))
    last_tour: Mapped[str | None] = mapped_column(String(80))
    reference_eta: Mapped[datetime | None] = mapped_column(DateTime)
    contract_due: Mapped[datetime | None] = mapped_column(DateTime)
    version: Mapped[int] = mapped_column(Integer, default=1)
    __mapper_args__: ClassVar[dict] = {"version_id_col": version}


class Access(Base):
    __tablename__ = "r4t_access"
    subject: Mapped[str] = mapped_column(String(80), primary_key=True)
    kind: Mapped[str] = mapped_column(String(30), primary_key=True)
    resource: Mapped[str] = mapped_column(String(80), primary_key=True)


class ParcelEvent(Base):
    __tablename__ = "r4t_event"
    id: Mapped[str] = mapped_column(String(120), primary_key=True)
    parcel_id: Mapped[str] = mapped_column(ForeignKey("r4t_parcel.id"), index=True)
    action: Mapped[str] = mapped_column(String(40))
    actor: Mapped[str] = mapped_column(String(80))
    occurred_at: Mapped[datetime] = mapped_column(DateTime)
    recorded_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    data: Mapped[dict] = mapped_column(JSON)


class Transfer(Base):
    __tablename__ = "r4t_transfer"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    parcel_id: Mapped[str] = mapped_column(ForeignKey("r4t_parcel.id"), index=True)
    sender: Mapped[str] = mapped_column(String(120))
    destination: Mapped[str] = mapped_column(String(80))
    tour: Mapped[str | None] = mapped_column(String(80))
    received_at: Mapped[datetime | None] = mapped_column(DateTime)


class Constraint(Base):
    __tablename__ = "r4t_constraint"
    id: Mapped[str] = mapped_column(String(120), primary_key=True)
    parcel_id: Mapped[str] = mapped_column(ForeignKey("r4t_parcel.id"), primary_key=True)
    reason: Mapped[str] = mapped_column(String(500))
    source: Mapped[str] = mapped_column(String(120))
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class ExceptionCase(Base):
    __tablename__ = "r4t_exception"
    id: Mapped[str] = mapped_column(String(240), primary_key=True)
    parcel_id: Mapped[str] = mapped_column(ForeignKey("r4t_parcel.id"), index=True)
    kind: Mapped[str] = mapped_column(String(30))
    status: Mapped[str] = mapped_column(String(30), default="Ouvert")
    owner: Mapped[str] = mapped_column(String(120))
    next_action: Mapped[str] = mapped_column(String(500))
    due_at: Mapped[datetime] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class ClaimInstruction(Base):
    __tablename__ = "r4t_claim_instruction"
    id: Mapped[str] = mapped_column(ForeignKey("r4t_exception.id"), primary_key=True)
    assignee: Mapped[str] = mapped_column(String(80))
    status: Mapped[str] = mapped_column(String(30))
    next_action: Mapped[str] = mapped_column(String(500))
    version: Mapped[int] = mapped_column(Integer, default=1)
    response: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    approved_by: Mapped[str | None] = mapped_column(String(80))
    published_response: Mapped[str | None] = mapped_column(String(4000))
    __mapper_args__: ClassVar[dict] = {"version_id_col": version}


class ClaimCommand(Base):
    __tablename__ = "r4t_claim_command"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    case_id: Mapped[str] = mapped_column(ForeignKey("r4t_exception.id"), index=True)
    actor: Mapped[str] = mapped_column(String(80))
    version: Mapped[int] = mapped_column(Integer)
    payload: Mapped[dict] = mapped_column(JSON)
    result: Mapped[dict] = mapped_column(JSON)
    evidence: Mapped[dict] = mapped_column(JSON)
    recorded_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class ClaimAdvisory(Base):
    __tablename__ = "r4t_claim_advisory"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    case_id: Mapped[str] = mapped_column(ForeignKey("r4t_exception.id"), index=True)
    actor: Mapped[str] = mapped_column(String(80))
    payload: Mapped[dict] = mapped_column(JSON)
    result: Mapped[dict] = mapped_column(JSON)
    recorded_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class Proof(Base):
    __tablename__ = "r4t_proof"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    parcel_id: Mapped[str] = mapped_column(ForeignKey("r4t_parcel.id"), index=True)
    actor: Mapped[str] = mapped_column(String(80))
    digest: Mapped[str] = mapped_column(String(64))
    media_type: Mapped[str] = mapped_column(String(30))
    purpose: Mapped[str] = mapped_column(String(20))
    used_by: Mapped[str | None] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class ReceiptManifest(Base):
    __tablename__ = "r4t_receipt_manifest"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    warehouse: Mapped[str] = mapped_column(String(80), index=True)
    window_start: Mapped[datetime] = mapped_column(DateTime)
    window_end: Mapped[datetime] = mapped_column(DateTime)
    expected: Mapped[list] = mapped_column(JSON)
    created_by: Mapped[str] = mapped_column(String(80))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime)
    snapshot: Mapped[dict | None] = mapped_column(JSON)
    version: Mapped[int] = mapped_column(Integer, default=1)
    __mapper_args__: ClassVar[dict] = {"version_id_col": version}


class ReceiptManifestCommand(Base):
    __tablename__ = "r4t_receipt_command"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    manifest_id: Mapped[str] = mapped_column(ForeignKey("r4t_receipt_manifest.id"), index=True)
    actor: Mapped[str] = mapped_column(String(80))
    payload: Mapped[dict] = mapped_column(JSON)
    result: Mapped[dict] = mapped_column(JSON)
    recorded_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class QualityCase(Base):
    __tablename__ = "r4t_quality_case"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    parcel_id: Mapped[str] = mapped_column(ForeignKey("r4t_parcel.id"), index=True)
    status: Mapped[str] = mapped_column(String(30), default="reported")
    owner: Mapped[str] = mapped_column(String(120))
    next_action: Mapped[str] = mapped_column(String(500))
    due_at: Mapped[datetime] = mapped_column(DateTime)
    source: Mapped[dict] = mapped_column(JSON)
    finding: Mapped[str] = mapped_column(String(1000))
    scope: Mapped[str] = mapped_column(String(500))
    cycle: Mapped[dict] = mapped_column(JSON, default=dict)
    created_by: Mapped[str] = mapped_column(String(80))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    version: Mapped[int] = mapped_column(Integer, default=1)
    __mapper_args__: ClassVar[dict] = {"version_id_col": version}


class QualityCommand(Base):
    __tablename__ = "r4t_quality_command"
    __table_args__ = (UniqueConstraint("case_id", "version"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    case_id: Mapped[str] = mapped_column(ForeignKey("r4t_quality_case.id"), index=True)
    actor: Mapped[str] = mapped_column(String(80))
    version: Mapped[int] = mapped_column(Integer)
    payload: Mapped[dict] = mapped_column(JSON)
    evidence: Mapped[dict] = mapped_column(JSON)
    result: Mapped[dict] = mapped_column(JSON)
    recorded_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class Route(Base):
    __tablename__ = "r4t_route"
    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    truck: Mapped[str] = mapped_column(String(80))
    geometry: Mapped[list] = mapped_column(JSON)
    duration_seconds: Mapped[int] = mapped_column(Integer)
    source: Mapped[str] = mapped_column(String(30))
    started_at: Mapped[datetime | None] = mapped_column(DateTime)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime)
    hold_until: Mapped[datetime | None] = mapped_column(DateTime)
    progress_seconds: Mapped[float] = mapped_column(Float, default=0)
    delay_seconds: Mapped[int] = mapped_column(Integer, default=0)
    version: Mapped[int] = mapped_column(Integer, default=1)
    __mapper_args__: ClassVar[dict] = {"version_id_col": version}


class Position(Base):
    __tablename__ = "r4t_position"
    __table_args__ = (UniqueConstraint("tour", "sequence"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    tour: Mapped[str] = mapped_column(ForeignKey("r4t_route.id"), index=True)
    truck: Mapped[str] = mapped_column(String(80))
    sequence: Mapped[int] = mapped_column(Integer)
    latitude: Mapped[float] = mapped_column(Float)
    longitude: Mapped[float] = mapped_column(Float)
    occurred_at: Mapped[datetime] = mapped_column(DateTime)
    eta: Mapped[datetime] = mapped_column(DateTime)
    simulated: Mapped[bool] = mapped_column(Boolean, default=True)


class Proposal(Base):
    __tablename__ = "r4t_proposal"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    tour: Mapped[str] = mapped_column(ForeignKey("r4t_route.id"))
    route_version: Mapped[int] = mapped_column(Integer)
    geometry: Mapped[list] = mapped_column(JSON)
    duration_seconds: Mapped[int] = mapped_column(Integer)
    reason: Mapped[str] = mapped_column(String(500))
    approved_by: Mapped[str | None] = mapped_column(String(80))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime)


class Outbox(Base):
    __tablename__ = "r4t_outbox"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    kind: Mapped[str] = mapped_column(String(40), index=True)
    payload: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    published_at: Mapped[datetime | None] = mapped_column(DateTime)


class Incident(Base):
    __tablename__ = "r4t_incident"
    id: Mapped[str] = mapped_column(String(160), primary_key=True)
    payload: Mapped[dict] = mapped_column(JSON)
    recorded_at: Mapped[datetime] = mapped_column(DateTime, default=now)


def engine_for(settings):
    if settings.database_url:
        if settings.environment != "local" and not settings.database_url.startswith("mssql"):
            raise ValueError("Cloud deployment requires Fabric SQL, not a local database")
        options = {}
        if settings.database_url.startswith("sqlite"):
            options["connect_args"] = {"check_same_thread": False}
            if ":memory:" in settings.database_url:
                options["poolclass"] = StaticPool
        return create_engine(settings.database_url, **options)
    server, database = os.getenv("SQL_SERVER_FQDN"), os.getenv("SQL_DATABASE_NAME")
    if not server or not database:
        raise ValueError("SQL_SERVER_FQDN and SQL_DATABASE_NAME are required")
    from azure.identity import DefaultAzureCredential
    from sqlalchemy.engine import URL

    credential = DefaultAzureCredential()
    url = URL.create(
        "mssql+pyodbc",
        query={
            "odbc_connect": (
                f"Driver={{ODBC Driver 18 for SQL Server}};Server=tcp:{server};"
                f"Database={database};Encrypt=yes;TrustServerCertificate=no;Connection Timeout=15;"
            )
        },
    )
    engine = create_engine(url, pool_pre_ping=True)

    @event.listens_for(engine, "do_connect")
    def sql_token(dialect, conn_rec, cargs, cparams):
        token = credential.get_token("https://database.windows.net/.default").token
        encoded = token.encode("utf-16-le")
        cparams["attrs_before"] = {1256: struct.pack(f"<I{len(encoded)}s", len(encoded), encoded)}

    return engine


def sessions_for(engine):
    return sessionmaker(engine, expire_on_commit=False)
