import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

from azure.core.exceptions import AzureError
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from sqlalchemy.orm.exc import StaleDataError
from starlette.middleware.cors import CORSMiddleware

from parcel_core.auth import Principal, authenticate, demo_token
from parcel_core.database import Base, engine_for, sessions_for
from parcel_core.settings import Settings

logger = logging.getLogger("r4t.parcels")


def create_app(component, settings=None, engine=None):
    settings = settings or Settings.from_env()
    settings.validate()
    engine = engine if engine is not None else engine_for(settings)

    @asynccontextmanager
    async def lifespan(app):
        # Schema changes are an explicit deployment step, never a web startup side effect.
        yield
        engine.dispose()

    app = FastAPI(title=f"Box Radar {component}", version="1.0.0", lifespan=lifespan)
    app.state.settings = settings
    app.state.sessions = sessions_for(engine)
    app.state.engine = engine
    if settings.auth_mode == "password":

        @app.middleware("http")
        async def no_cache(request, call_next):
            response = await call_next(request)
            response.headers["Cache-Control"] = "no-store"
            response.headers["Pragma"] = "no-cache"
            return response

        @app.exception_handler(RequestValidationError)
        async def validation_error(request, exc):
            if request.url.path.startswith("/identity/"):
                return JSONResponse(status_code=422, content={"detail": "Format de connexion invalide"})
            return await request_validation_exception_handler(request, exc)
    import os

    origins = [x for x in os.getenv("R4T_ALLOWED_ORIGINS", "").split(",") if x]
    if origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=origins,
            allow_methods=["GET", "POST"],
            allow_headers=["Authorization", "Content-Type"],
            allow_credentials=False,
        )

    @app.get("/healthz", include_in_schema=False)
    def health():
        return {"component": component, "status": "alive"}

    @app.get("/readyz", include_in_schema=False)
    def ready():
        if settings.environment != "local":
            if component == "mobility" and not settings.maps_client_id:
                raise HTTPException(503, "Azure Maps non configuré")
            if component == "operations" and not settings.proof_endpoint:
                raise HTTPException(503, "Stockage des preuves non configuré")
        with app.state.sessions() as session:
            tables = list(Base.metadata.sorted_tables)
            if settings.auth_mode == "password":
                from parcel_core.passwords import Credential, IdentityBase

                identity_tables = list(IdentityBase.metadata.sorted_tables)
                tables = (
                    identity_tables
                    if component == "identity"
                    else tables + [t for t in identity_tables if t is not Credential.__table__]
                )
            for table in tables:
                if table.name in {"r4t_quality_case", "r4t_quality_command"} and component != "operations":
                    continue
                if table.name in {"r4t_receipt_manifest", "r4t_receipt_command"} and component != "operations":
                    continue
                if table.name == "r4t_claim_instruction" and component not in {"operations", "tracking"}:
                    continue
                if table.name in {"r4t_claim_command", "r4t_claim_advisory"} and component != "operations":
                    continue
                session.execute(select(1).select_from(table).limit(1))
        return {"status": "ready", "component": component}

    @app.exception_handler(StaleDataError)
    async def stale(request, exc):
        return JSONResponse(
            status_code=409, content={"detail": "Le dossier a changé ; actualisez-le"}
        )

    @app.exception_handler(SQLAlchemyError)
    async def sql_error(request, exc):
        logger.error("Database operation failed: %s", type(exc).__name__)
        return JSONResponse(status_code=503, content={"detail": "Persistance indisponible"})

    @app.exception_handler(AzureError)
    async def azure_error(request, exc):
        logger.error("Azure dependency failed: %s", type(exc).__name__)
        return JSONResponse(status_code=503, content={"detail": "Dépendance Azure indisponible"})

    @app.get(f"/{component}/whoami")
    def whoami(principal: Caller):
        return {"subject": principal.subject, "roles": sorted(principal.roles)}

    if settings.auth_mode == "demo":

        @app.post("/demo/session/{profile}")
        def demo_session(profile: str, request: Request):
            if request.client and request.client.host not in {"127.0.0.1", "::1", "testclient"}:
                return JSONResponse(status_code=403, content={"detail": "Local access only"})
            return {"access_token": demo_token(settings, profile), "mode": "local-demo"}

    return app


def get_session(request: Request):
    with request.app.state.sessions() as session:
        yield session


Caller = Annotated[Principal, Depends(authenticate)]
Database = Annotated[Session, Depends(get_session)]


def static_directory():
    return Path(__file__).parent.parent / "portal" / "static"
