"""Local-only fixture runner. Cloud uses separate Terraform-managed services."""

import argparse
import json
import os
import secrets
import sys
import threading
import time
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from r4t_ai.damage_fixtures import PHOTO_CARDS as DEMO_PHOTOS


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--auth-mode", choices=["password", "demo"], default="password")
    parser.add_argument("--accounts-file", type=Path)
    parser.add_argument("--profile-switcher", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument(
        "--scenario", choices=["hackathon"],
        help="Opt in to synthetic P06/P15/P16/P22 facts; P23 network fixtures stay unchanged.",
    )
    parser.add_argument(
        "--database", type=Path,
        help="Required with --scenario: NEW local .db file, never an existing database.",
    )
    args = parser.parse_args(argv)
    if not 1 <= args.port <= 65535:
        parser.error("--port must be between 1 and 65535")
    if bool(args.scenario) != bool(args.database):
        parser.error("--scenario and --database must be supplied together")
    return args


def reserve_scenario_database(path):
    """Reserve a new file exclusively before any schema, accounts or facts are written."""
    path = path.expanduser().absolute()
    if str(path).startswith(("\\\\", "//")) or path.suffix.lower() != ".db":
        raise ValueError("Scenario requires a local .db file (no network path)")
    path.parent.mkdir(parents=True, exist_ok=True)
    if any(Path(str(path) + suffix).exists() for suffix in ("-wal", "-shm", "-journal")):
        raise ValueError(f"Scenario SQLite sidecar already exists; choose a NEW .db file: {path}")
    try:
        descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError as exc:
        raise ValueError(f"Scenario database already exists; choose a NEW .db file: {path}") from exc
    os.close(descriptor)
    proofs = path.with_name(path.name + ".proofs")
    try:
        proofs.mkdir()
    except FileExistsError as exc:
        raise ValueError(
            f"Scenario proof directory already exists: {proofs}. "
            f"Reserved database retained, not initialized: {path}; choose another NEW .db file."
        ) from exc
    return path, proofs


def prepare_hackathon(app, passwords):
    """Prepare fictional observations through normal commands, not completed decisions."""
    from fastapi.testclient import TestClient

    from parcel_core.auth import demo_token
    from parcel_core.database import Parcel
    from r4t_ai.damage_fixtures import fixture_image

    settings = app.state.settings
    if (
        settings.environment != "local" or settings.maps_mode != "fixture"
        or settings.auth_mode not in {"password", "demo"} or settings.vision_endpoint
        or app.state.engine.dialect.name != "sqlite"
        or app.state.engine.url.database in {None, "", ":memory:"}
    ):
        raise ValueError("Hackathon requires local, file-backed SQLite and offline fixtures")
    instant = datetime.now(UTC)
    with app.state.sessions() as session:
        parcel = session.get(Parcel, "DEMO-001")
        # Initial fictional dates are distinct; neither is an accepted commercial commitment.
        parcel.contract_due = (instant - timedelta(days=3)).replace(tzinfo=None)
        parcel.reference_eta = (instant - timedelta(hours=2)).replace(tzinfo=None)
        session.add(Parcel(
            id="DEMO-004", warehouse="DEMO-TOURS",
            reference_eta=(instant + timedelta(hours=2)).replace(tzinfo=None),
            contract_due=(instant + timedelta(days=3)).replace(tzinfo=None),
        ))
        session.commit()
        versions = {
            key: session.get(Parcel, key).version for key in ["DEMO-001", "DEMO-002", "DEMO-004"]
        }

    def event_id(label):
        return str(uuid.uuid5(uuid.NAMESPACE_URL, "r4t:synthetic:hackathon:" + label))

    with TestClient(app, base_url="http://127.0.0.1") as client:
        tokens = {}

        def post(path, actor="atelier", **kwargs):
            if actor not in tokens:
                if passwords is None:
                    tokens[actor] = demo_token(settings, actor)
                else:
                    login = client.post("/identity/login", json={
                        "username": actor, "password": passwords[actor],
                    })
                    login.raise_for_status()
                    tokens[actor] = login.json()["access_token"]
            response = client.post(
                path, headers={"Authorization": "Bearer " + tokens[actor]}, **kwargs,
            )
            if not response.is_success:
                raise RuntimeError(
                    f"Synthetic preparation refused: {path} HTTP {response.status_code}: "
                    f"{response.text}"
                )
            return response.json()

        def command(parcel_id, action, minutes_ago, actor="atelier", **kwargs):
            body = {
                "event_id": event_id(f"{parcel_id}:{action}"),
                "expected_version": versions[parcel_id], "action": action,
                "occurred_at": (instant - timedelta(minutes=minutes_ago)).isoformat(),
                "note": "SYNTHETIC hackathon observation; no real parcel or delivery.",
                **kwargs,
            }
            result = post(f"/operations/parcels/{parcel_id}/commands", actor, json=body)
            versions[parcel_id] = result["version"]
            return result["id"]

        def proof(parcel_id, purpose, image, actor="atelier"):
            return post(
                f"/operations/parcels/{parcel_id}/proofs?purpose={purpose}",
                actor,
                files={"file": ("SYNTHETIC.jpg", fixture_image(image), "image/jpeg")},
            )["id"]

        command("DEMO-001", "receive", 240)
        command("DEMO-001", "inspect", 180)
        command("DEMO-001", "release", 120, destination="DEMO-T12", tour="DEMO-TOUR")
        command("DEMO-001", "load", 90, "chauffeur", tour="DEMO-TOUR", truck="DEMO-T12")
        delivery_proof = proof("DEMO-001", "deliver", "intact", "chauffeur")
        command("DEMO-001", "deliver", 60, "chauffeur", proof_id=delivery_proof)

        command("DEMO-002", "receive", 30)
        quality_proof = proof("DEMO-002", "inspect", "torn")
        quality_source = command(
            "DEMO-002", "inspect", 20, condition="Anomalie", proof_id=quality_proof,
            note="SYNTHETIC: torn packaging observed manually; contents not checked.",
        )
        command("DEMO-004", "receive", 25)
        manifest = post("/operations/receipts/manifests", json={
            "event_id": event_id("manifest"), "expected_version": 0,
            "warehouse": "DEMO-TOURS", "expected": ["DEMO-002", "DEMO-003"],
            "window_start": (instant - timedelta(minutes=45)).isoformat(),
            "window_end": (instant - timedelta(minutes=5)).isoformat(),
        })

    return {
        "scenario": "hackathon", "synthetic": True,
        "warning": "FICTION ONLY: no AI, Maps, cloud, real sending or financial decision. "
                   "Inspection is manual; uploaded pictures are synthetic fixtures. "
                   "P16 invoice, customer profile and exclusions remain unverified.",
        "prepared_at": instant.isoformat(), "warehouse": "DEMO-TOURS",
        "parcels": 4,
        "P06": {
            "manifest": manifest["id"], "status": "open; close manually",
            "expected_received": ["DEMO-002"], "expected_absent": ["DEMO-003"],
            "unexpected_received": ["DEMO-004"],
            "next": "Atelier: close manifest, then receive DEMO-003; frozen absence stays, "
                    "snapshot becomes stale. No loss inferred.",
        },
        "P15_P16": {
            "parcel": "DEMO-001", "claim": "claim-delay-DEMO-001",
            "delivery_proof": delivery_proof,
            "next": "Client: request delay claim. Support: open it, calculate with empty "
                    "hypotheses first (incomplete), then explicit simulation inputs. "
                    "Assign/prepare as support, approve as superviseur, communicate only "
                    "in simulation, confirm information as client. No payment.",
            "simulation_only": {
                "transport_price_cents": 803, "sender_kind": "business",
                "recipient_kind": "individual", "key_account": False,
                "client_parcels_last_12_months": 0, "payer": "sender", "exclusions": [],
            },
            "dates": {"recorded_contract_due": (instant - timedelta(days=3)).isoformat(),
                      "reference_eta": (instant - timedelta(hours=2)).isoformat(),
                      "delivered_at": (instant - timedelta(hours=1)).isoformat()},
        },
        "P22": {
            "parcel": "DEMO-002", "source": {"kind": "event", "id": quality_source},
            "evidence": {"kind": "proof", "id": quality_proof},
            "next": "Support: create sourced finding, investigate, plan, execute. "
                    "Superviseur (distinct actor): verify and close only the quality case. "
                    "The parcel damage constraint remains active.",
        },
        "P23": "Unchanged stateless network fixtures at /network; no live service.",
    }


def mount_local_demo_tools(app, settings, passwords, *, profile_switcher=True):
    from functools import lru_cache

    from fastapi import HTTPException, Request, Response
    from sqlalchemy import delete

    from parcel_core.auth import DEMO_PROFILES
    from parcel_core.passwords import LoginSession, login, session_digest
    from r4t_ai.damage_fixtures import fixture_image

    if settings.environment != "local" or settings.auth_mode not in {"password", "demo"}:
        raise ValueError("Demonstration tools are restricted to the local fixture runner")
    app.state.local_profile_switcher = profile_switcher
    app.state.demo_photos = [
        {"id": case, "label": label, "description": description, "url": f"/demo/photos/{case}.jpg"}
        for case, label, description in DEMO_PHOTOS
    ]

    def require_loopback(request):
        if (
            request.client is None
            or request.client.host not in {"127.0.0.1", "::1", "testclient"}
            or request.url.hostname not in {"127.0.0.1", "localhost", "::1"}
        ):
            raise HTTPException(403, "Démonstration accessible sur cet ordinateur uniquement")
        origin = request.headers.get("origin")
        if origin and origin != str(request.base_url).rstrip("/"):
            raise HTTPException(403, "Origine de démonstration refusée")

    photo_bytes = lru_cache(maxsize=4)(fixture_image)

    if settings.auth_mode == "demo":
        from parcel_core.auth import demo_token

        # Replace only the runner's existing demo shortcut with the same loopback guard.
        app.router.routes[:] = [
            route for route in app.router.routes if route.path != "/demo/session/{profile}"
        ]

        @app.post("/demo/session/{profile}", include_in_schema=False)
        def demo_session(profile: str, request: Request):
            require_loopback(request)
            return {"access_token": demo_token(settings, profile), "mode": "local-demo"}

    @app.get("/demo/photos/{case}.jpg", include_in_schema=False)
    def photo(case: str, request: Request):
        require_loopback(request)
        if case not in {item[0] for item in DEMO_PHOTOS}:
            raise HTTPException(404, "Visuel de démonstration inconnu")
        return Response(
            photo_bytes(case),
            media_type="image/jpeg",
            headers={"Cache-Control": "private, max-age=3600", "X-R4T-Synthetic": "true"},
        )

    if profile_switcher and settings.auth_mode == "password":

        @app.post("/demo/session/{profile}", include_in_schema=False)
        def switch_profile(profile: str, request: Request):
            require_loopback(request)
            if profile not in DEMO_PROFILES:
                raise HTTPException(404, "Profil de démonstration inconnu")
            with app.state.sessions() as session:
                bearer = request.headers.get("authorization", "")
                if bearer.startswith("Bearer "):
                    session.execute(
                        delete(LoginSession).where(
                            LoginSession.digest == session_digest(bearer[7:])
                        )
                    )
                return login(session, profile, passwords[profile])


def main():
    args = parse_args()
    database = Path(".local/parcels.db").resolve()
    if args.scenario:
        try:
            database, proofs = reserve_scenario_database(args.database)
        except (OSError, ValueError) as exc:
            raise SystemExit(f"Scenario refused: {exc}") from exc
        os.environ.update({
            "R4T_PROOF_DIRECTORY": str(proofs), "R4T_DAMAGE_FOUNDRY_ENDPOINT": "",
            "PROOFS_BLOB_ENDPOINT": "", "AZURE_MAPS_CLIENT_ID": "",
            "R4T_BUSINESS_GATEWAY_URL": "", "R4T_OPERATIONS_URL": "",
            "R4T_TRACKING_URL": "", "R4T_MOBILITY_URL": "",
        })
    os.environ.update(
        {
            "R4T_ENVIRONMENT": "local",
            "R4T_PARCEL_AUTH_MODE": args.auth_mode,
            "R4T_DEMO_SECRET": secrets.token_urlsafe(48),
            "R4T_MAPS_MODE": "fixture",
            "R4T_DATABASE_URL": "sqlite:///" + str(database),
        }
    )
    Path(".local").mkdir(exist_ok=True)
    import httpx
    import uvicorn
    from fastapi.testclient import TestClient
    from sqlalchemy.exc import SQLAlchemyError

    from mobility.main import build_app as mobility_app
    from operations.main import build_app as operations_app
    from parcel_core.auth import demo_token
    from parcel_core.database import engine_for
    from parcel_core.manage import migrate, seed
    from parcel_core.settings import Settings
    from portal.main import mount_portal
    from tracking.main import build_app as tracking_app

    settings = Settings.from_env()
    engine = engine_for(settings)
    migrate(engine, password_auth=args.auth_mode == "password")
    passwords = None
    if args.auth_mode == "password":
        from identity.main import build_app as identity_app
        from parcel_core.passwords import ACCOUNTS, bootstrap_accounts

        accounts_file = args.accounts_file or (
            Path(os.environ.get("LOCALAPPDATA", str(Path.home() / ".local" / "share")))
            / "R4TColisExpress"
            / "parcel-demo-accounts.json"
        )
        accounts_file.parent.mkdir(parents=True, exist_ok=True)
        if not accounts_file.exists():
            passwords = {name: secrets.token_urlsafe(24) for name in ACCOUNTS}
            descriptor = os.open(accounts_file, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            with os.fdopen(descriptor, "w", encoding="utf-8") as output:
                json.dump(passwords, output, indent=2)
        else:
            passwords = json.loads(accounts_file.read_text(encoding="utf-8"))
        bootstrap_accounts(engine, passwords)
        print(f"Fictitious account credentials (keep private): {accounts_file}", flush=True)
    seed(engine, settings)
    app = operations_app(settings, engine)
    services = [tracking_app(settings, engine), mobility_app(settings, engine)]
    if args.auth_mode == "password":
        services.append(identity_app(settings, engine))
    for service in services:
        for route in service.router.routes:
            if route.path.startswith(("/tracking/", "/mobility/", "/identity/")):
                app.router.routes.append(route)
    mount_local_demo_tools(app, settings, passwords, profile_switcher=args.profile_switcher)
    mount_portal(app)
    if args.scenario:
        report = prepare_hackathon(app, passwords)
        print(json.dumps({
            **report, "database": str(database), "proof_directory": str(proofs),
            "url": f"http://127.0.0.1:{args.port}",
        }, ensure_ascii=True, indent=2), flush=True)
    client = TestClient(app)
    stop = threading.Event()

    def simulator():
        while not stop.wait(30):
            try:
                if passwords is not None:
                    session = client.post(
                        "/identity/login",
                        json={"username": "worker", "password": passwords["worker"]},
                    )
                    session.raise_for_status()
                    access_token = session.json()["access_token"]
                else:
                    access_token = demo_token(settings, "superviseur")
                headers = {"Authorization": "Bearer " + access_token}
                response = client.get("/mobility/fleet", headers=headers)
                response.raise_for_status()
                for route in response.json():
                    if route["started"]:
                        tick = client.post(
                            f"/mobility/routes/{route['tour']}/tick", headers=headers
                        )
                        tick.raise_for_status()
                result = client.post("/operations/reconcile", headers=headers)
                result.raise_for_status()
            except (httpx.HTTPError, SQLAlchemyError, OSError, ValueError) as exc:
                print(f"Simulation failed: {exc}", file=sys.stderr)
                return

    worker = threading.Thread(target=simulator, daemon=True)
    worker.start()
    try:
        uvicorn.run(app, host="127.0.0.1", port=args.port, proxy_headers=False)
    finally:
        stop.set()
        worker.join(timeout=3)
        client.close()
        engine.dispose()
        time.sleep(0)


if __name__ == "__main__":
    main()
