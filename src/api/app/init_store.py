"""Explicit migration entrypoint: run with an authorized deployment identity."""
import os

from .store import Store, metadata


def initialize_store():
    store = Store(os.environ["R4T_SIMULATION_DB_URL"],
                  client_id=os.environ.get("AZURE_CLIENT_ID"))
    try:
        metadata.create_all(store.engine)
        store.seed_energy_profiles()
        store.check()
    finally:
        store.engine.dispose()
    print("Simulation plans, reservations, budgets and vehicle energy profiles ready; "
          "business tables unchanged. Energy assumptions seeded only where missing.")


if __name__ == "__main__":
    initialize_store()
