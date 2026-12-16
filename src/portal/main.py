import os
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles


def mount_portal(app):
    workshop_url = os.getenv("R4T_LOADING_WORKSHOP_URL", "")
    if workshop_url:
        target = urlsplit(workshop_url)
        local_http = (
            os.getenv("R4T_ENVIRONMENT") == "local"
            and target.scheme == "http"
            and target.hostname in {"localhost", "127.0.0.1", "::1"}
        )
        if (
            not target.hostname or target.port == 0
            or (target.scheme != "https" and not local_http)
            or target.username is not None or target.password is not None
            or target.query or target.fragment or any(c.isspace() for c in workshop_url)
        ):
            raise ValueError("R4T_LOADING_WORKSHOP_URL requires HTTPS without credentials, query or fragment.")
    directory = Path(__file__).parent / "static"
    app.mount("/static", StaticFiles(directory=directory), name="static")
    network_demo = os.getenv("R4T_ENVIRONMENT") in {"local", "dev"}
    if network_demo:
        from r4t_network.router import router as network_router

        app.include_router(network_router)

        @app.get("/network", include_in_schema=False)
        def network():
            return FileResponse(directory / "network.html")

    gallery = []
    if os.getenv("R4T_ENVIRONMENT") == "dev" and os.getenv("R4T_DEMO_GALLERY") == "true":
        from functools import lru_cache

        from r4t_ai.damage_fixtures import PHOTO_CARDS, fixture_image

        gallery = [
            {"id": case, "label": label, "description": description,
             "url": f"/demo/photos/{case}.jpg"}
            for case, label, description in PHOTO_CARDS
        ]
        photo_bytes = lru_cache(maxsize=4)(fixture_image)

        @app.get("/demo/photos/{case}.jpg", include_in_schema=False)
        def demo_photo(case: str):
            if case not in {item[0] for item in PHOTO_CARDS}:
                raise HTTPException(404, "Visuel de démonstration inconnu")
            return Response(photo_bytes(case), media_type="image/jpeg", headers={
                "X-R4T-Synthetic": "true", "Cache-Control": "public, max-age=3600",
            })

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
            "loading_workshop_url": workshop_url,
            "network_demo": network_demo,
            "network_local_decisions": os.getenv("R4T_ENVIRONMENT") == "local",
            "demo_photos": getattr(app.state, "demo_photos", gallery),
        }


def factory():
    app = FastAPI(title="Box Radar Portail")

    @app.get("/healthz")
    def health():
        return {"status": "alive"}

    mount_portal(app)
    return app
