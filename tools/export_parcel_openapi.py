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


def apim_schema(value):
    if isinstance(value, dict):
        value = dict(value)
        if "contentMediaType" in value:
            if (
                value.get("type") != "string" or value.get("format") != "binary"
                or value["contentMediaType"] != "application/octet-stream"
            ):
                raise ValueError("APIM requires an OpenAPI 3.0 binary upload schema")
            del value["contentMediaType"]
        union = value.get("anyOf", [])
        if len(union) == 2 and {"type": "null"} in union:
            branch = next(item for item in union if item != {"type": "null"})
            value = {**value, **branch, "nullable": True}
            del value["anyOf"]
        for exclusive, inclusive in [
            ("exclusiveMinimum", "minimum"), ("exclusiveMaximum", "maximum"),
        ]:
            bound = value.get(exclusive)
            if isinstance(bound, (int, float)) and not isinstance(bound, bool):
                previous = value.get(inclusive)
                stricter = previous is None or (
                    bound >= previous if inclusive == "minimum" else bound <= previous
                )
                if stricter:
                    value[inclusive], value[exclusive] = bound, True
                else:
                    del value[exclusive]
        if "prefixItems" in value:
            items = value.pop("prefixItems")
            if (
                not items or any(item != items[0] for item in items)
                or value.get("maxItems") != len(items) or "items" in value
            ):
                raise ValueError("APIM requires a fixed homogeneous tuple schema")
            value["items"] = items[0]
        return {key: apim_schema(item) for key, item in value.items()}
    if isinstance(value, list):
        return [apim_schema(item) for item in value]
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
        document = apim_schema(app.openapi())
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
