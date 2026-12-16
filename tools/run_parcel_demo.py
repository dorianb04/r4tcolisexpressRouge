"""Local-only fixture runner. Cloud uses separate Terraform-managed services."""

import argparse
import os
import secrets
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

DEMO_PHOTOS = (
    ("intact", "Emballage intact", "Aucun défaut apparent"),
    ("crushed", "Colis écrasé", "Un coin du carton est déformé"),
    ("torn", "Emballage déchiré", "Une déchirure est visible"),
    ("unusable", "Photo inexploitable", "Image sombre et floue"),
)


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
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--auth-mode", choices=["password", "demo"], default="password")
    parser.add_argument("--accounts-file", type=Path)
    parser.add_argument("--profile-switcher", action=argparse.BooleanOptionalAction, default=True)
    args = parser.parse_args()
    os.environ.update(
        {
            "R4T_ENVIRONMENT": "local",
            "R4T_PARCEL_AUTH_MODE": args.auth_mode,
            "R4T_DEMO_SECRET": secrets.token_urlsafe(48),
            "R4T_MAPS_MODE": "fixture",
            "R4T_DATABASE_URL": "sqlite:///" + str(Path(".local/parcels.db").resolve()),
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
        import json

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
        time.sleep(0)


if __name__ == "__main__":
    main()
