import logging
import os
from contextlib import asynccontextmanager
from datetime import date, timedelta
from uuid import UUID, uuid4

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from .auth import Auth, Principal
from .emissions import EmissionsRequest, calculate_emissions
from .demo_clients import client_context
from .fixtures import demo_next_presentation as demo_next_presentation
from .fixtures import simulation_lot
from .models import (
    POLICY_VERSION,
    ROBOTS,
    VEHICLES,
    Approval,
    DailyBudgetRequest,
    Identifier,
    LoadRequest,
    PasswordLogin,
    PlanRequest,
)
from .planner import compare_plan
from .planning_models import AutomaticPlanRequest, PREDICTIVE_MODELS, PickupProposalRequest, ReturnDeclaration
from .chat_returns import ChatMessage, ReturnSubmit, build_draft
from .store import Conflict, Store

logger = logging.getLogger("r4t.simulation")


def create_app(store: Store | None = None) -> FastAPI:
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    auth = Auth()
    orders_source = os.environ.get("R4T_SIMULATION_ORDERS_SOURCE", "generated")
    if orders_source not in {"generated", "fabric"}:
        raise RuntimeError("Source de commandes de simulation inconnue.")
    lot_id = os.environ.get("R4T_SIMULATION_LOT_ID", "PARIS-20261217-V1")
    maps_client_id = os.environ.get("AZURE_MAPS_CLIENT_ID", "")
    explanation_setting = os.environ.get("R4T_SIMULATION_GENERATIVE_EXPLANATION_ENABLED", "0")
    if explanation_setting not in {"0", "1"}:
        raise RuntimeError("Activation de l'explication generative invalide : 0 ou 1 requis.")
    explanation_enabled = explanation_setting == "1"
    if store is None:
        url = os.environ.get("R4T_SIMULATION_DB_URL", "")
        if not url:
            raise RuntimeError("R4T_SIMULATION_DB_URL requis ; aucun stockage implicite.")
        local_store = auth.mode == "local" or (
            auth.mode == "password" and os.environ.get("R4T_ENVIRONMENT") == "local")
        if not local_store and not url.startswith("mssql+pyodbc://"):
            raise RuntimeError("SQL persistant avec identite managee requis en Azure.")
        store = Store(url, initialize=local_store,
                      client_id=os.environ.get("AZURE_CLIENT_ID"))

    def source_lot():
        try:
            data = store.read_lot(lot_id)
            if not isinstance(data, dict) or data.get("simulation") is not True:
                raise ValueError("Synthetic lot required")
            fields = ("service_date", "parcels", "next_presentation_date",
                      "planning_source", "route_stops")
            checked = PlanRequest(
                robot_id=ROBOTS[0]["id"], vehicle_id=VEHICLES[0]["id"], mode="sensitive",
                **{key: data[key] for key in fields})
            client_context({**data, "parcels": checked.model_dump(mode="json")["parcels"]})
        except (ValueError, KeyError) as exc:
            logger.error("simulation_source_invalid error_type=%s", type(exc).__name__)
            raise HTTPException(503, "Lot Fabric absent ou invalide ; "
                                "aucun repli invente.") from exc
        return {**data, **checked.model_dump(mode="json", include=set(fields))}

    def energy_profile(vehicle_id: str):
        try:
            return store.energy_profile(vehicle_id)
        except ValueError as exc:
            logger.error("simulation_energy_profile_invalid vehicle_id=%s", vehicle_id)
            raise HTTPException(503, "Profil energetique invalide en base ; aucun calcul invente.") from exc

    def planning_catalog():
        try:
            data = store.planning_catalog()
            if data is None:
                raise ValueError("Planning catalog missing")
            return data
        except ValueError as exc:
            logger.error("simulation_planning_catalog_invalid error_type=%s", type(exc).__name__)
            raise HTTPException(503, "Referentiel de planification absent ou invalide ; "
                                "migration explicite requise, aucun profil invente.") from exc

    @asynccontextmanager
    async def lifespan(app):
        store.check()
        if orders_source == "fabric":
            try:
                source_lot()
            except HTTPException as exc:
                raise RuntimeError("Lot de simulation Fabric requis et valide "
                                   "avant demarrage.") from exc
        yield

    api = FastAPI(title="Box Radar Transport Simulation", docs_url=None,
                  redoc_url=None, openapi_url=None, lifespan=lifespan)

    @api.exception_handler(RequestValidationError)
    async def validation_failure(request, exc):
        if request.url.path.startswith("/api/identity/"):
            return JSONResponse({"detail": "Format de connexion invalide."}, status_code=422)
        return await request_validation_exception_handler(request, exc)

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
        if orders_source == "fabric":
            source_lot()
        return {"status": "ready"}

    @api.get("/api/config")
    def config():
        return {"auth_mode": auth.mode, "tenant_id": auth.tenant,
                "client_id": auth.client, "scope": auth.scope,
                "policy_version": POLICY_VERSION, "simulation": True,
                "orders_source": orders_source, "maps_client_id": maps_client_id,
                "generative_explanation_enabled": explanation_enabled,
                "local_profile_switcher": auth.local_profile_switcher}

    if auth.local_profile_switcher:
        @api.post("/api/identity/workshop")
        def workshop_login(request: Request, authorization: str | None = Header(default=None)):
            if (request.client is None
                    or request.client.host not in {"127.0.0.1", "::1", "testclient"}
                    or request.url.hostname not in {"127.0.0.1", "localhost", "::1"}):
                raise HTTPException(403, "Selection de profil reservee a cet ordinateur.")
            origin = request.headers.get("origin")
            if origin and origin != str(request.base_url).rstrip("/"):
                raise HTTPException(403, "Origine de demonstration refusee.")
            return auth.workshop_login(authorization)

    @api.post("/api/identity/login")
    def password_login(body: PasswordLogin):
        return auth.password_login(body.username, body.password.get_secret_value())

    @api.post("/api/identity/logout")
    def password_logout(authorization: str | None = Header(default=None)):
        if auth.mode != "password":
            raise HTTPException(404, "Service indisponible dans ce mode.")
        auth.password_logout(authorization)
        return {"status": "signed_out"}

    @api.get("/api/catalog")
    def catalog(user: Principal = Depends(auth.principal)):
        data = planning_catalog()
        return {"robots": [robot.model_dump() for robot in data.robots],
                "vehicles": [vehicle.model_dump() for vehicle in data.vehicles],
                "can_approve": user.can_approve}

    @api.get("/api/planning/catalog")
    def automatic_catalog(user: Principal = Depends(auth.principal)):
        return {**planning_catalog().model_dump(mode="json"),
                "predictive_models": PREDICTIVE_MODELS,
                "generative_explanation": ("explicit-invocation-only" if explanation_enabled
                                           else "disabled-pending-explicit-activation")}

    @api.get("/api/orders/demo")
    def demo(user: Principal = Depends(auth.principal), distinct: bool = False):
        if orders_source == "generated":
            return simulation_lot(date.today() + timedelta(days=1), distinct)
        data = source_lot()
        if distinct:
            batch = uuid4().hex
            previous_ids = [p["id"] for p in data["parcels"]]
            data["parcels"] = [
                {**p, "id": f"COLIS-{batch}-{i:03}"}
                for i, p in enumerate(data["parcels"], 1)
            ]
            if data.get("demo_clients"):
                renamed = dict(zip(previous_ids, (p["id"] for p in data["parcels"]), strict=True))
                data["demo_clients"] = {**data["demo_clients"], "parcel_clients": {
                    renamed[key]: value
                    for key, value in data["demo_clients"]["parcel_clients"].items()}}
        return {**data, "data_source": "fabric-simulation", "lot_id": lot_id}

    def canonical_lot(user: Principal):
        data = demo(user, False)
        if not data.get("route_stops"):
            raise HTTPException(422, "Coordonnees du lot source absentes ; "
                                "aucun circuit ni point de collecte invente.")
        return {**data, "lot_id": data.get("lot_id", "GENERATED-DEMO"),
                "data_source": data.get("data_source", "generated-simulation")}

    @api.get("/api/returns")
    def returns(user: Principal = Depends(auth.principal)):
        source = canonical_lot(user)
        return {"lot_id": source["lot_id"],
                "returns": store.declared_returns(user.owner, source["lot_id"])}

    @api.post("/api/returns", status_code=201)
    def declare_return(body: ReturnDeclaration, user: Principal = Depends(auth.principal)):
        source = canonical_lot(user)
        if body.lot_id != source["lot_id"]:
            raise HTTPException(422, "Le retour doit referencer un arret du lot source courant.")
        known_points = {point["stop"]: point for point in source["route_stops"]}
        for saved in store.declared_returns(user.owner, source["lot_id"]):
            point = saved["declaration"].get("pickup_point")
            if point:
                known_points[point["stop"]] = point
        if body.pickup_point:
            previous = known_points.get(body.stop)
            if previous and any(previous[key] != getattr(body.pickup_point, key)
                                for key in ("longitude", "latitude")):
                raise HTTPException(422, "Cet arret a deja une position ; choisissez un identifiant libre.")
        elif body.stop not in {point["stop"] for point in source["route_stops"]}:
            raise HTTPException(422, "Coordonnees de collecte requises ; aucun point invente.")
        return store.declare_return(user.owner, body)

    @api.post("/api/chat/return-draft")
    def chat_return_draft(body: ChatMessage, user: Principal = Depends(auth.principal)):
        if not maps_client_id:
            raise HTTPException(503, "Acces Azure Maps non configure.")
        return build_draft(body.message, maps_client_id)

    @api.post("/api/chat/return-submit", status_code=201)
    def chat_return_submit(body: ReturnSubmit, user: Principal = Depends(auth.principal)):
        source = canonical_lot(user)
        saved = store.declared_returns(user.owner, source["lot_id"])
        used = {point["stop"] for point in source["route_stops"]}
        used |= {item["declaration"]["stop"] for item in saved}
        stop = next((value for value in range(60, 101) if value not in used), None)
        if stop is None:
            raise HTTPException(409, "Plus d'identifiant de collecte libre pour ce lot.")
        references = {item["declaration"]["reference"] for item in saved}
        reference, number = body.reference, 1
        while reference in references:
            number += 1
            reference = f"{body.reference}-{number}"
        ready = date.fromisoformat(source["service_date"])
        following = source.get("next_presentation_date")
        latest = date.fromisoformat(following) if following else ready + timedelta(days=1)
        declaration = ReturnDeclaration(
            lot_id=source["lot_id"], reference=reference, stop=stop,
            length_cm=body.length_cm, width_cm=body.width_cm, height_cm=body.height_cm,
            weight_kg=body.weight_kg, ready_date=ready, latest_date=max(latest, ready),
            fragile=False, transport_authorized=True, can_rotate=True, client_name=body.client_name,
            pickup_point={"stop": stop, "name": body.place[:100],
                          "longitude": body.longitude, "latitude": body.latitude})
        created = store.declare_return(user.owner, declaration)
        logger.info("simulation_chat_return_declared reference=%s stop=%s", reference, stop)
        return created

    @api.post("/api/plans/{identifier}/pickup-proposal")
    def propose_pickup(identifier: UUID, body: PickupProposalRequest,
                       user: Principal = Depends(auth.principal)):
        from azure.core.exceptions import AzureError
        from mobility.maps import matrix
        from .pickup_planner import match_pickup, pickup_points

        data = store.get(str(identifier), user.owner)
        if data is None:
            raise HTTPException(404, "Plan introuvable.")
        if data["version"] != body.version:
            raise Conflict("Version obsolete : rechargez le plan avant de demander une insertion.")
        if data["status"] not in ("proposed", "approved") or data["loaded"]:
            raise HTTPException(409, "Chargement commence ou plan clos : revision humaine de la tournee requise.")
        automatic = data["result"].get("automatic")
        if not automatic:
            raise HTTPException(422, "Une proposition automatique geolocalisee est requise.")
        declarations = store.declared_returns(user.owner, automatic["lot_id"])
        saved = next((item for item in declarations if item["id"] == body.return_id), None)
        if saved is None:
            raise HTTPException(404, "Demande d'enlevement introuvable pour ce lot et ce proprietaire.")
        required = {item["id"] for item in automatic["returns"]} | {saved["id"]}
        try:
            points = pickup_points(data, [item for item in declarations if item["id"] in required])
            catalog = planning_catalog()
            profiles = {vehicle.id: energy_profile(vehicle.id) for vehicle in catalog.vehicles}
            result = match_pickup(data, saved, declarations, catalog,
                                  matrix(maps_client_id, points), profiles, body.max_detour_m)
        except AzureError as exc:
            logger.error("simulation_pickup_maps_unavailable error_type=%s", type(exc).__name__)
            raise HTTPException(503, "Identite Azure Maps indisponible ; aucune insertion confirmee.") from exc
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        if result["status"] == "proposed":
            proposal = store.create(user.owner, result["payload"], result["result"], result["emissions"])
            logger.info("simulation_pickup_proposed source_plan_id=%s plan_id=%s", identifier, proposal["id"])
            return {"status": "proposed", "plan": proposal}
        return result

    @api.post("/api/plans/automatic", status_code=201)
    def propose_automatic(body: AutomaticPlanRequest, user: Principal = Depends(auth.principal)):
        from azure.core.exceptions import AzureError

        from mobility.maps import matrix

        from .automatic_planner import automatic_plan

        source = canonical_lot(user)
        if body.depot_id != source.get("depot_id", "DEPOT-SIM"):
            raise HTTPException(422, "Le depot doit correspondre au lot source.")
        if body.objective_policy and client_context(source) is None:
            raise HTTPException(422, "Objectif valeur : correspondance clients et donnees "
                                "contractuelles qualifiees requises ; aucun score invente.")
        catalog = planning_catalog()
        if body.trucks and any(t.vehicle_profile_id not in {v.id for v in catalog.vehicles}
                               for t in body.trucks):
            raise HTTPException(422, "Profil de camion absent du referentiel.")
        profiles = {vehicle.id: energy_profile(vehicle.id) for vehicle in catalog.vehicles}
        declarations = store.declared_returns(user.owner, source["lot_id"])
        needed = {0, *(parcel["stop"] for parcel in source["parcels"])}
        stops = [stop for stop in source["route_stops"] if stop["stop"] in needed]
        if {stop["stop"] for stop in stops} != needed:
            raise HTTPException(422, "Coordonnees manquantes : aucun circuit invente.")
        try:
            road_matrix = matrix(maps_client_id, stops)
            if body.trucks:
                from .fleet_planner import fleet_plan

                payload, result, emissions = fleet_plan(
                    source, catalog, road_matrix, declarations, profiles, body.trucks, body.mode)
            else:
                payload, result = automatic_plan(
                    source, catalog, road_matrix, declarations, profiles, body.mode)
                emissions = calculate_emissions(payload, result, profiles[payload["vehicle_id"]])
        except AzureError as exc:
            logger.error("simulation_maps_identity_unavailable error_type=%s", type(exc).__name__)
            raise HTTPException(503, "Identite Azure Maps indisponible.") from exc
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        data = store.create(user.owner, payload, result, emissions=emissions)
        logger.info("simulation_automatic_plan_created plan_id=%s", data["id"])
        return data

    @api.get("/api/maps-token")
    def maps_token(user: Principal = Depends(auth.principal)):
        from azure.core.exceptions import AzureError

        from mobility.maps import azure_headers

        if not maps_client_id:
            raise HTTPException(503, "Acces Azure Maps non configure.")
        try:
            token = azure_headers(maps_client_id)["Authorization"][7:]
        except AzureError as exc:
            logger.error("simulation_maps_identity_unavailable error_type=%s", type(exc).__name__)
            raise HTTPException(503, "Identite Azure Maps indisponible.") from exc
        return {"token": token, "client_id": maps_client_id}

    @api.post("/api/plans/{identifier}/route")
    def calculate_route(identifier: UUID, user: Principal = Depends(auth.principal),
                        truck_id: Identifier | None = None):
        from types import SimpleNamespace

        from azure.core.exceptions import AzureError

        from mobility.maps import route

        data = store.get(str(identifier), user.owner)
        if data is None:
            raise HTTPException(404, "Plan introuvable.")
        if data["result"].get("fleet"):
            trip = next((t for t in data["result"]["fleet"]["routes"]
                         if t["truck_id"] == truck_id), None)
            if trip is None:
                raise HTTPException(422, "Selectionnez un camion affecte a cette proposition.")
            data = {**data, "request": trip["request"], "result": trip["result"]}
        elif truck_id is not None:
            raise HTTPException(422, "Ce plan ne comporte pas de flotte declaree.")
        stops = {s["stop"]: s for s in data["request"].get("route_stops") or []}
        order = sorted({p["stop"] for p in data["result"]["placements"]} | {
            item["stop"] for item in data["result"].get("automatic", {}).get("returns", [])})
        if not order or 0 not in stops or any(stop not in stops for stop in order):
            raise HTTPException(409, "Coordonnees manquantes : importer un nouveau lot geolocalise.")
        visits = [stops[i] for i in [0, *order, 0]]
        if len(visits) > 25:
            raise HTTPException(422, "Ce connecteur Azure Maps accepte au plus 25 points.")
        settings = SimpleNamespace(maps_mode="azure", maps_client_id=maps_client_id)
        try:
            geometry, duration, source = route(
                settings, [(s["longitude"], s["latitude"]) for s in visits])
        except AzureError as exc:
            logger.error("simulation_maps_identity_unavailable error_type=%s", type(exc).__name__)
            raise HTTPException(503, "Identite Azure Maps indisponible.") from exc
        return {"geometry": geometry, "duration_seconds": duration, "source": source,
                "stops": visits, "order_optimized": "automatic" in data["result"],
                "simulation": True}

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
        catalog = planning_catalog()
        try:
            result = compare_plan(body, robots=[robot.model_dump() for robot in catalog.robots],
                                  vehicles=[vehicle.model_dump() for vehicle in catalog.vehicles])
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        payload = body.model_dump(mode="json")
        emissions = calculate_emissions(payload, result, energy_profile(body.vehicle_id))
        data = store.create(user.owner, payload, result, emissions=emissions)
        logger.info("simulation_plan_created plan_id=%s", data["id"])
        return data

    @api.post("/api/plans/{identifier}/emissions")
    def estimate_emissions(
        identifier: UUID, body: EmissionsRequest, user: Principal = Depends(auth.principal),
    ):
        data = store.get(str(identifier), user.owner)
        if data is None:
            raise HTTPException(404, "Plan introuvable.")
        if data["version"] != body.version:
            raise Conflict("Version obsolete : rechargez le plan avant de recalculer le CO2.")
        if data["result"].get("fleet"):
            raise HTTPException(409, "CO2 calcule par camion depuis la matrice archivee ; "
                                "aucune distance unique de remplacement pour toute la flotte.")
        profile = energy_profile(data["request"]["vehicle_id"])
        emissions = calculate_emissions(
            data["request"], data["result"], profile, body.total_distance_km,
        )
        if emissions["status"] != "estimated":
            raise HTTPException(409, emissions["reason"])
        saved = store.save_emissions(str(identifier), user.owner, body.version, emissions)
        if saved is None:
            raise HTTPException(404, "Plan introuvable.")
        logger.info("simulation_emissions_estimated plan_id=%s", identifier)
        return saved

    @api.post("/api/plans/{identifier}/explanation")
    def explain(identifier: UUID, body: Approval, user: Principal = Depends(auth.principal)):
        if not explanation_enabled:
            raise HTTPException(503, "Explication generative non activee. Autorisation et "
                                "verification Foundry requises avant activation.")
        from azure.core.exceptions import AzureError
        from requests import RequestException

        from .planning_explanation import explain_plan

        data = store.get(str(identifier), user.owner)
        if data is None:
            raise HTTPException(404, "Plan introuvable.")
        if data["version"] != body.version:
            raise Conflict("Version obsolete : rechargez le plan avant de demander une explication.")
        if "automatic" not in data["result"]:
            raise HTTPException(409, "Explication reservee aux propositions automatiques sourcees.")
        try:
            explanation = explain_plan(data)
        except (AzureError, RequestException, ValueError, KeyError, TypeError, RuntimeError) as exc:
            logger.error("simulation_explanation_unavailable error_type=%s provider_status=%s",
                         type(exc).__name__, getattr(getattr(exc, "response", None), "status_code", None))
            raise HTTPException(502, "Explication IA indisponible ou invalide. Le plan est "
                                "conserve sans modification ; aucun texte de remplacement.") from exc
        saved = store.save_explanation(str(identifier), user.owner, body.version, explanation)
        if saved is None:
            raise HTTPException(404, "Plan introuvable.")
        return saved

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
