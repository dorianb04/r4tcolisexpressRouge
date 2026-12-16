import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles


def mount_portal(app):
    directory = Path(__file__).parent / "static"
    app.mount("/static", StaticFiles(directory=directory), name="static")

    @app.get("/", include_in_schema=False)
    def index():
        return FileResponse(directory / "index.html")

    @app.get("/config", include_in_schema=False)
    def config():
        gateway = os.getenv("R4T_BUSINESS_GATEWAY_URL", "")
        return {
            "space": os.getenv("R4T_APP", "tour"),
            "auth_mode": os.getenv("R4T_PARCEL_AUTH_MODE", "entra"),
            "local": (
                os.getenv("R4T_ENVIRONMENT") == "local"
                and os.getenv("R4T_PARCEL_AUTH_MODE") in {"demo", "password"}
            ),
            "tenant": os.getenv("R4T_API_TENANT_ID", ""),
            "client_id": os.getenv("R4T_PORTAL_CLIENT_ID", ""),
            "audience": os.getenv("R4T_API_AUDIENCE", ""),
            "operations": gateway or os.getenv("R4T_OPERATIONS_URL", ""),
            "tracking": gateway or os.getenv("R4T_TRACKING_URL", ""),
            "mobility": gateway or os.getenv("R4T_MOBILITY_URL", ""),
            "identity": gateway,
            "profile_switcher": getattr(app.state, "local_profile_switcher", False),
            "demo_photos": getattr(app.state, "demo_photos", []),
        }


def factory():
    app = FastAPI(title="R4T Portail")

    @app.get("/healthz")
    def health():
        return {"status": "alive"}

    mount_portal(app)
    return app
