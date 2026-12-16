"""Generate APIM contracts from the actual business and identity routes."""

import json
import sys
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from identity.main import build_app as identity_app
from mobility.main import build_app as mobility_app
from operations.main import build_app as operations_app
from parcel_core.settings import Settings
from tracking.main import build_app as tracking_app


def nullable(value):
    if isinstance(value, dict):
        union = value.get("anyOf", [])
        if len(union) == 2 and {"type": "null"} in union:
            branch = next(item for item in union if item != {"type": "null"})
            value = {**value, **branch, "nullable": True}
            del value["anyOf"]
        return {key: nullable(item) for key, item in value.items()}
    if isinstance(value, list):
        return [nullable(item) for item in value]
    return value


def contracts():
    settings = Settings(
        tenant="00000000-0000-0000-0000-000000000001",
        audience="00000000-0000-0000-0000-000000000002",
        database_url="sqlite:///:memory:",
    )
    for name, factory in [
        ("operations", operations_app),
        ("tracking", tracking_app),
        ("mobility", mobility_app),
        ("identity", identity_app),
    ]:
        app = factory(replace(settings, auth_mode="password") if name == "identity" else settings)
        document = nullable(app.openapi())
        document["openapi"] = "3.0.3"
        document["paths"] = {
            path.removeprefix("/" + name): entry
            for path, entry in document["paths"].items()
            if path.startswith(f"/{name}/")
        }
        document.setdefault("components", {})["securitySchemes"] = {
            "ParcelBearer": {"type": "http", "scheme": "bearer"}
        }
        document["security"] = [{"ParcelBearer": []}]
        if name == "identity":
            document["paths"]["/login"]["post"]["security"] = []
        yield name, document
        app.state.engine.dispose()


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    for name, document in contracts():
        (root / "infra" / "api" / f"{name}.openapi.json").write_text(
            json.dumps(document, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
