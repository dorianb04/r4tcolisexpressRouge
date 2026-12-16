import logging
import os
from contextlib import asynccontextmanager
from datetime import date, timedelta
from uuid import UUID, uuid4

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from .auth import Auth, Principal
from .models import POLICY_VERSION, ROBOTS, VEHICLES, Approval, DailyBudgetRequest
from .models import Identifier, LoadRequest, PlanRequest
from .planner import compare_plan
from .store import Conflict, Store

logger = logging.getLogger("r4t.simulation")


def demo_next_presentation(service_date: date) -> date:
    # Explicit fictitious depot timetable, not a road-time or capacity forecast.
    # A real adapter must supply dates from the route/resource planner instead.
    return next(day for offset in range(1, 15)
                if (day := service_date + timedelta(days=offset)).weekday() in (0, 2, 4)
                and (day.month, day.day) not in ((1, 1), (12, 25)))


def create_app(store: Store | None = None) -> FastAPI:
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    auth = Auth()
    if store is None:
        url = os.environ.get("R4T_SIMULATION_DB_URL", "")
        if not url:
            raise RuntimeError("R4T_SIMULATION_DB_URL requis ; aucun stockage implicite.")
        if auth.mode != "local" and not url.startswith("mssql+pyodbc://"):
            raise RuntimeError("SQL persistant avec identite managee requis en Azure.")
        store = Store(url, initialize=auth.mode == "local",
                      client_id=os.environ.get("AZURE_CLIENT_ID"))

    @asynccontextmanager
    async def lifespan(app):
        store.check()
        yield

    api = FastAPI(title="R4T Transport Simulation", docs_url=None,
                  redoc_url=None, openapi_url=None, lifespan=lifespan)

    @api.middleware("http")
    async def request_controls(request: Request, call_next):
        # Read at most 128 KiB, including chunked requests. No body or token logs.
        size = 0
        chunks = []
        async for chunk in request.stream():
            size += len(chunk)
            if size > 131_072:
                return JSONResponse({"detail": "Requete trop volumineuse."}, status_code=413)
            chunks.append(chunk)
        request._body = b"".join(chunks)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        return response

    @api.exception_handler(SQLAlchemyError)
    async def database_failure(request, exc):
        # SQL exceptions may contain a connection string or request payload.
        logger.error("simulation_store_unavailable error_type=%s", type(exc).__name__)
        return JSONResponse({"detail": "Stockage indisponible ; action non confirmee."}, status_code=503)

    @api.exception_handler(Conflict)
    async def conflict(request, exc):
        return JSONResponse({"detail": str(exc)}, status_code=409)

    @api.get("/healthz")
    def health():
        return {"status": "alive"}

    @api.get("/readyz")
    def ready():
        store.check()
        return {"status": "ready"}

    @api.get("/api/config")
    def config():
        return {"auth_mode": auth.mode, "tenant_id": auth.tenant,
                "client_id": auth.client, "scope": auth.scope,
                "policy_version": POLICY_VERSION, "simulation": True}

    @api.get("/api/catalog")
    def catalog(user: Principal = Depends(auth.principal)):
        return {"robots": ROBOTS, "vehicles": VEHICLES, "can_approve": user.can_approve}

    @api.get("/api/orders/demo")
    def demo(user: Principal = Depends(auth.principal), distinct: bool = False):
        tomorrow = date.today() + timedelta(days=1)
        next_date = demo_next_presentation(tomorrow)
        batch = f"{uuid4().hex}-" if distinct else ""
        parcels = []
        # Capacity pressure is deliberate: both modes retain protected promises,
        # then arbitrate many small parcels versus fewer higher-revenue parcels.
        for i in range(1, 57):
            small = 19 <= i <= 54
            premium = 7 <= i <= 18
            parcels.append({
                "id": f"COLIS-{batch}{i:03}", "length_cm": 60 if small else 80,
                "width_cm": 40 if small else 60,
                "height_cm": 40 if small else 80 if premium else 60,
                "weight_kg": 4 if small else 12,
                "revenue_cents": 800 if small else 4000 if premium else 2000,
                "sla_refund_percent": 50 if premium else 25,
                "due": str(tomorrow + timedelta(days=-1 if i == 1 else
                           0 if i <= 3 else
                           min(1, (next_date - tomorrow).days - 1) if i == 4 else
                           (next_date - tomorrow).days + 1)),
                "occasion": str(tomorrow) if i == 5 else None,
                "reports": 2 if i == 6 else 0, "available": i != 55,
                "damage_hold": i == 56, "fragile": i == 5,
                "can_rotate": True, "can_tilt": False,
                "stackable": i != 5, "max_supported_load_kg": 100 if i != 5 else 0,
                "stop": 1 + (i - 1) // 8,
            })
        return {"service_date": str(tomorrow), "parcels": parcels, "simulation": True,
                "next_presentation_date": str(next_date),
                "planning_source": "fictitious-calendar",
                "planning_note": "Calendrier fictif fourni : lundi, mercredi, vendredi ; "
                                 "fermeture du depot les 25/12 et 01/01. Aucun routage calcule."}

    @api.get("/api/budgets/{depot_id}/{service_date}")
    def read_budget(depot_id: Identifier, service_date: date,
                    user: Principal = Depends(auth.principal)):
        return {"budget": store.daily_budget(depot_id, service_date)}

    @api.post("/api/budgets", status_code=201)
    def open_budget(body: DailyBudgetRequest, user: Principal = Depends(auth.principal)):
        if not user.can_approve:
            raise HTTPException(403, "Role Simulation.Supervisor requis.")
        budget = store.open_budget(user.owner, body)
        logger.info("simulation_daily_budget_opened depot_id=%s service_date=%s",
                    body.depot_id, body.service_date)
        return budget

    @api.post("/api/plans", status_code=201)
    def propose(body: PlanRequest, user: Principal = Depends(auth.principal)):
        try:
            result = compare_plan(body)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        data = store.create(user.owner, body.model_dump(mode="json"), result)
        logger.info("simulation_plan_created plan_id=%s", data["id"])
        return data

    @api.get("/api/plans/{identifier}")
    def read(identifier: UUID, user: Principal = Depends(auth.principal)):
        data = store.get(str(identifier), user.owner)
        if data is None:
            raise HTTPException(404, "Plan introuvable.")
        return data

    def change(identifier, version, user, action, parcel_id=None):
        data = store.mutate(str(identifier), user.owner, version, action, parcel_id)
        if data is None:
            raise HTTPException(404, "Plan introuvable.")
        logger.info("simulation_transition action=%s plan_id=%s version=%s",
                    action, identifier, data["version"])
        return data

    @api.post("/api/plans/{identifier}/approve")
    def approve(identifier: UUID, body: Approval, user: Principal = Depends(auth.principal)):
        if not user.can_approve:
            raise HTTPException(403, "Role Simulation.Supervisor requis.")
        return change(identifier, body.version, user, "approve")

    @api.post("/api/plans/{identifier}/load")
    def load(identifier: UUID, body: LoadRequest, user: Principal = Depends(auth.principal)):
        return change(identifier, body.version, user, "load", body.parcel_id)

    @api.post("/api/plans/{identifier}/cancel")
    def cancel(identifier: UUID, body: Approval, user: Principal = Depends(auth.principal)):
        if not user.can_approve:
            raise HTTPException(403, "Role Simulation.Supervisor requis.")
        return change(identifier, body.version, user, "cancel")

    return api
