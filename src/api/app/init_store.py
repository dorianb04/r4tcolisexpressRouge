"""Explicit migration entrypoint: run with an authorized deployment identity."""
import os

from .store import Store, metadata

if __name__ == "__main__":
    store = Store(os.environ["R4T_SIMULATION_DB_URL"],
                  client_id=os.environ.get("AZURE_CLIENT_ID"))
    metadata.create_all(store.engine)
    store.check()
    print("Simulation plans, parcel reservations and daily budgets ready; business tables unchanged.")
