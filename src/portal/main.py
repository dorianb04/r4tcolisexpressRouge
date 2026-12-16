import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .demo_photos import photo_cards, photo_response


def mount_portal(app):
    directory = Path(__file__).parent / "static"
    app.mount("/static", StaticFiles(directory=directory), name="static")
    gallery = []
    if os.getenv("R4T_ENVIRONMENT") == "dev" and os.getenv("R4T_DEMO_GALLERY") == "true":
        gallery = photo_cards()

        @app.get("/demo/photos/{case}.jpg", include_in_schema=False)
        def demo_photo(case: str):
            return photo_response(case, cache_control="public, max-age=3600")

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
            "maps_enabled": bool(os.getenv("AZURE_MAPS_CLIENT_ID", "")),
            "profile_switcher": getattr(app.state, "local_profile_switcher", False),
            "demo_photos": getattr(app.state, "demo_photos", gallery),
        }


def factory():
    app = FastAPI(title="R4T Portail")

    @app.get("/healthz")
    def health():
        return {"status": "alive"}

    mount_portal(app)
    return app
