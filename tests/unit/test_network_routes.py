import builtins

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from portal.main import factory, mount_portal


@pytest.fixture(autouse=True)
def local_environment(monkeypatch):
    monkeypatch.setenv("R4T_ENVIRONMENT", "local")


def test_public_synthetic_portal_routes_need_neither_database_nor_authentication(monkeypatch):
    monkeypatch.delenv("R4T_DATABASE_URL", raising=False)
    with TestClient(factory()) as client:
        page = client.get("/network")
        assert page.status_code == 200 and '<html lang="fr">' in page.text
        assert "aucune donnée client" in page.text
        for asset in ("network.js", "network.css"):
            assert client.get(f"/static/{asset}").status_code == 200
        response = client.get("/network-demo/comparison")
        assert response.status_code == 200
        assert response.headers["x-r4t-synthetic"] == "true"
        result = response.json()
        assert result["study"]["synthetic"] is True
        assert len(result["evaluations"]) == 3
        assert len(result["study"]["scenarios"][0]["demand"]) == 24
        assert result["evaluations"][0]["emissions_kgco2e"] == "120.0"
        assert client.get("/healthz").json() == {"status": "alive"}
        assert client.get("/").status_code == 200


def test_only_bounded_fixture_parameters_are_accepted_and_no_decision_write_exists():
    with TestClient(factory()) as client:
        for body in [
            {"demand": [{"id": "REAL-CUSTOMER"}]},
            {"database_url": "sqlite:///forbidden"},
            {"factor_value": "-1"},
            {"factor_value": "NaN"},
            {"capacity_kg": "0"},
            {"factor_unit": "kgCO2/t-km"},
            {"consolidation_delay_hours": 25},
            {"consolidation_delay_hours": 1.5},
        ]:
            assert client.post("/network-demo/comparison", json=body).status_code == 422
        response = client.post(
            "/network-demo/comparison",
            json={"factor_value": "300", "factor_unit": "gCO2e/vehicle-km", "capacity_kg": "900"},
        )
        assert response.status_code == 200
        result = response.json()
        assert result["evaluations"][0]["emissions_kgco2e"] == "120.0"
        assert result["evaluations"][1]["feasibility"] == "infeasible"
        assert not result["evaluations"][1]["decision_eligible"]
        assert not result["evaluations"][1]["comparison_eligible"]
        assert result["evaluations"][1]["comparison_reason"] == (
            "Non comparable — scénario non admissible"
        )
        for field in (
            "intensity_kgco2e_per_served", "emissions_saving_kgco2e",
            "emissions_saving_percent", "intensity_saving_kgco2e", "cost_saving_eur",
        ):
            assert result["evaluations"][1][field] is None
        assert result["evaluations"][1]["emissions_kgco2e"] == "84.0"
        assert result["evaluations"][1]["cost_eur"] == "277.00"
        assert client.post("/network-demo/decisions", json={}).status_code == 404


def test_mount_portal_also_composes_the_network_in_the_existing_local_launcher():
    app = FastAPI()
    mount_portal(app)
    with TestClient(app) as client:
        assert client.get("/network").status_code == 200
        assert client.get("/network-demo/comparison").status_code == 200
        first = client.post("/network-demo/comparison", json={}).json()
        second = client.post("/network-demo/comparison", json={"factor_value": "0.5"}).json()
        assert first["revision"] != second["revision"]
        assert client.get("/network-demo/comparison").json() == first


def test_nonlocal_portal_does_not_import_or_mount_the_unpackaged_local_demo(monkeypatch):
    monkeypatch.setenv("R4T_ENVIRONMENT", "dev")
    original_import = builtins.__import__

    def without_network(name, *args, **kwargs):
        if name.startswith("r4t_network"):
            raise ImportError("Network package is not copied into existing cloud images")
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", without_network)
    with TestClient(factory()) as client:
        assert client.get("/").status_code == 200
        assert client.get("/healthz").status_code == 200
        assert client.get("/network").status_code == 404
        assert client.get("/network-demo/comparison").status_code == 404
