"""Explicit migration entrypoint: run with an authorized deployment identity."""
import os

from .store import Store, metadata

if __name__ == "__main__":
    store = Store(os.environ["R4T_SIMULATION_DB_URL"],
                  client_id=os.environ.get("AZURE_CLIENT_ID"))
    metadata.create_all(store.engine)
    store.seed_energy_profiles()
    store.check()
    print("Simulation plans, reservations, budgets and vehicle energy profiles ready; "
          "business tables unchanged. Energy assumptions seeded only where missing.")
