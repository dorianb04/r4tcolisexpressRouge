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
    args = parser.parse_args()
    os.environ.update(
        {
            "R4T_ENVIRONMENT": "local",
            "R4T_PARCEL_AUTH_MODE": "demo",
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
    migrate(engine)
    seed(engine, settings)
    app = operations_app(settings, engine)
    for service in [tracking_app(settings, engine), mobility_app(settings, engine)]:
        for route in service.router.routes:
            if route.path.startswith(("/tracking/", "/mobility/")):
                app.router.routes.append(route)
    mount_portal(app)
    client = TestClient(app)
    stop = threading.Event()

    def simulator():
        while not stop.wait(30):
            try:
                headers = {"Authorization": "Bearer " + demo_token(settings, "superviseur")}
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
