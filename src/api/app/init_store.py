"""Explicit migration entrypoint: run with an authorized deployment identity."""
import os
import argparse
import sys
import json
from pathlib import Path

from .store import Store, metadata
from .planning_models import default_planning_catalog
from .demo_clients import enrich_demo_clients


def initialize_store():
    store = Store(os.environ["R4T_SIMULATION_DB_URL"],
                  client_id=os.environ.get("AZURE_CLIENT_ID"))
    try:
        metadata.create_all(store.engine)
        store.seed_energy_profiles()
        store.seed_planning_catalog()
        store.check()
    finally:
        store.engine.dispose()
    print("Simulation storage, existing resource catalog and return declarations ready; "
          "business tables unchanged. References inserted only where missing; no return invented.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export-planning-catalog", action="store_true",
                        help="Print insert-only catalog SQL; do not connect or write to a database.")
    parser.add_argument("--export-demo-clients", action="store_true",
                        help="Export a guarded update of an explicitly supplied demo lot; no connection.")
    parser.add_argument("--lot-json", type=Path, help="Local UTF-8 snapshot of the existing demo lot JSON.")
    parser.add_argument("--lot-id", help="Exact existing simulation lot ID for the guarded update.")
    args = parser.parse_args()
    if args.export_demo_clients:
        if args.export_planning_catalog or not args.lot_json or not args.lot_id:
            parser.error("--export-demo-clients requires --lot-json and --lot-id, without other exports.")
        raw = args.lot_json.read_text(encoding="utf-8-sig")
        payload = json.dumps(enrich_demo_clients(json.loads(raw)), ensure_ascii=False)
        def quote(value):
            return value.replace("'", "''")
        sys.stdout.reconfigure(encoding="utf-8")
        print("SET NOCOUNT ON;\nSET XACT_ABORT ON;\n"
              "UPDATE dbo.TransportSimulationLots\n"
              f"SET payload = N'{quote(payload)}'\n"
              f"WHERE id = N'{quote(args.lot_id)}' AND payload = N'{quote(raw)}';\n"
              "IF @@ROWCOUNT <> 1 THROW 51000, 'Demo lot changed; reread before updating.', 1;")
    elif args.export_planning_catalog:
        sys.stdout.reconfigure(encoding="utf-8")
        payload = default_planning_catalog().model_dump_json().replace("'", "''")
        print("SET NOCOUNT ON;\nSET XACT_ABORT ON;\n"
              "IF NOT EXISTS (SELECT 1 FROM dbo.TransportSimulationPlanningCatalogs "
              "WHERE id = 'default')\n"
              "INSERT INTO dbo.TransportSimulationPlanningCatalogs (id, payload) "
              f"VALUES ('default', N'{payload}');")
    else:
        initialize_store()
