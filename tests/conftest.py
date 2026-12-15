import sys
from datetime import date, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src" / "api"))

from app.main import create_app  # noqa: E402
from app.models import DailyBudgetRequest, PlanRequest  # noqa: E402
from app.store import Store  # noqa: E402


@pytest.fixture
def payload():
    return {
        "robot_id": "atlas", "vehicle_id": "van-demo", "mode": "sensitive",
        "service_date": "2026-12-24",
        "depot_id": "DEPOT-SIM", "next_presentation_date": "2026-12-25",
        "additional_cost_cents": 0,
        "parcels": [{
            "id": "p1", "length_cm": 50, "width_cm": 40, "height_cm": 30,
            "weight_kg": 10, "revenue_cents": 2_000, "due": "2026-12-24",
            "reports": 0, "stop": 1,
        }],
    }


@pytest.fixture
def local(monkeypatch, tmp_path):
    monkeypatch.setenv("R4T_ENVIRONMENT", "local")
    monkeypatch.setenv("R4T_AUTH_MODE", "local")
    monkeypatch.delenv("CONTAINER_APP_NAME", raising=False)
    store = Store(f"sqlite:///{tmp_path / 'simulation.db'}", initialize=True)
    for day in {date(2026, 12, 24), date.today() + timedelta(days=1)}:
        store.open_budget("local-simulator", DailyBudgetRequest(
            depot_id="DEPOT-SIM", service_date=day, mode="sensitive",
            reference_cents=20_000, cap_cents=5_000))
    with TestClient(create_app(store)) as client:
        yield client, store
    store.engine.dispose()


@pytest.fixture
def request_model(payload):
    return PlanRequest.model_validate(payload)
