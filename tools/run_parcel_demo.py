"""Local-only fixture runner. Cloud uses separate Terraform-managed services."""

import argparse
import os
import secrets
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--auth-mode", choices=["password", "demo"], default="password")
    parser.add_argument("--accounts-file", type=Path)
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
