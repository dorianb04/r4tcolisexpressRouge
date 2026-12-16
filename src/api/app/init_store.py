"""Explicit migration entrypoint: run with an authorized deployment identity."""
import os
import argparse
import sys

from .store import Store, metadata
from .planning_models import default_planning_catalog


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
    args = parser.parse_args()
    if args.export_planning_catalog:
        sys.stdout.reconfigure(encoding="utf-8")
        payload = default_planning_catalog().model_dump_json().replace("'", "''")
        print("SET NOCOUNT ON;\nSET XACT_ABORT ON;\n"
              "IF NOT EXISTS (SELECT 1 FROM dbo.TransportSimulationPlanningCatalogs "
              "WHERE id = 'default')\n"
              "INSERT INTO dbo.TransportSimulationPlanningCatalogs (id, payload) "
              f"VALUES ('default', N'{payload}');")
    else:
        initialize_store()
