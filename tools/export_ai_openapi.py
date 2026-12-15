"""Export the application's routing contract for APIM, without running the server."""

import argparse
import json
from copy import deepcopy
from pathlib import Path

from api.main import app

DESTINATION = Path(__file__).resolve().parents[1] / "infra" / "api" / "ai.openapi.json"


def build_contract() -> dict:
    schema = deepcopy(app.openapi())
    if not schema["paths"] or any(
        not path.startswith("/ai/") for path in schema["paths"]
    ):
        raise ValueError("Only the governed /ai routes may be exposed by this API.")
    schema["paths"] = {
        path.removeprefix("/ai"): operation
        for path, operation in schema["paths"].items()
    }
    return schema


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Fail if the export is stale.")
    args = parser.parse_args()
    content = json.dumps(build_contract(), ensure_ascii=True, indent=2, sort_keys=True) + "\n"
    if args.check:
        if not DESTINATION.is_file() or DESTINATION.read_text(encoding="utf-8") != content:
            parser.exit(1, "APIM contract is stale; run tools/export_ai_openapi.py.\n")
        return
    DESTINATION.parent.mkdir(parents=True, exist_ok=True)
    DESTINATION.write_text(content, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
