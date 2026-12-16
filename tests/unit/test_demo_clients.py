from copy import deepcopy
from datetime import date
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from app.demo_clients import client_context, enrich_demo_clients
from app.fixtures import simulation_lot
from app.models import PlanRequest
from app.planner import plan
from app.planning_decisions import business_score


def demo_source():
    source = simulation_lot(date(2026, 12, 24))
    source.pop("demo_clients")
    return source


def test_demo_links_are_stable_on_reordering_and_export_is_idempotent():
    source = demo_source()
    source["parcels"][0]["sla_refund_percent"] = 75
    source["parcels"][-1]["sla_refund_percent"] = None
    original = deepcopy(source)
    enriched = enrich_demo_clients(source)
    source["parcels"].reverse()
    reordered = enrich_demo_clients(source)
    assert enriched["demo_clients"] == reordered["demo_clients"]
    assert enriched["parcels"][0]["sla_refund_percent"] == 75
    assert enriched["parcels"][-1]["sla_refund_percent"] == 50
    assert enrich_demo_clients(enriched) == enriched
    assert original["parcels"] == list(reversed(source["parcels"]))
    source["parcels"][0]["id"] = "UNQUALIFIED"
    with pytest.raises(ValueError, match="Identifiants hors"):
        enrich_demo_clients(source)


def test_retention_cent_rounding_and_distribution_preserve_client_totals():
    source = enrich_demo_clients(demo_source())
    source["demo_clients"]["clients"][4]["annual_revenue_cents"] = 15_005
    context = client_context(source)
    client = context["clients"][4]
    assert client["retention_value_cents"] == 1_901
    assert sum(context["values_cents"][p] for p in client["parcel_ids"]) == client["score_cents"]
    assert sum(context["values_cents"].values()) == sum(c["score_cents"] for c in context["clients"])
    source["parcels"].reverse()
    assert client_context(source) == context


@pytest.mark.parametrize("missing", ["contract", "link", "risk"])
def test_incomplete_client_data_never_produces_a_zero_risk_score(missing):
    source = enrich_demo_clients(demo_source())
    if missing == "contract":
        source["parcels"][0]["sla_refund_percent"] = None
    elif missing == "link":
        source["demo_clients"]["parcel_clients"].pop(source["parcels"][0]["id"])
    else:
        source["demo_clients"]["clients"][0].pop("at_risk")
    with pytest.raises(ValueError):
        client_context(source)


def value_request():
    return PlanRequest(
        service_date="2026-12-24", next_presentation_date="2026-12-26",
        robot_id="atlas", vehicle_id="tiny", mode="normal",
        parcels=[
            {"id": identifier, "stop": 1, "length_cm": length, "width_cm": 30,
             "height_cm": 20, "weight_kg": 1, "due": "2026-12-30", "revenue_cents": revenue}
            for identifier, length, revenue in [("A", 50, 1), ("B", 25, 10_000), ("C", 25, 10_000)]
        ])


def test_value_can_choose_one_parcel_over_two_more_profitable_parcels():
    request = value_request()
    vehicle = {"id": "tiny", "length_cm": 50, "width_cm": 30, "height_cm": 20,
               "payload_kg": 12, "reference_cost_cents": 100}
    automatic = plan(request, vehicles=[vehicle], objective="automatic",
                     business_values={"A": 300, "B": 100, "C": 100})
    manual = plan(request, vehicles=[vehicle])
    assert [p["id"] for p in automatic["placements"]] == ["A"]
    assert {p["id"] for p in manual["placements"]} == {"B", "C"}


def test_value_precedes_distance_then_carbon_not_margin_or_duration():
    request = value_request()
    values = {"A": 300, "B": 100, "C": 100}
    high_value = business_score(request, {"A"}, -100, 0, 100, 100, values, 1_000)
    profitable_pair = business_score(request, {"B", "C"}, 20_000, 0, 1, 1, values, 1)
    shorter = business_score(request, {"A"}, -100, 0, 100, 100, values, 900)
    cleaner = business_score(request, {"A"}, -100, 0, 1, 100, values, 1_000)
    assert high_value > profitable_pair
    assert shorter > cleaner > high_value


def test_guarded_demo_export_needs_no_database_or_fleet_package(tmp_path):
    source = demo_source()
    source["route_stops"][0]["name"] = "Depot d'essai"
    raw = json.dumps(source, ensure_ascii=False)
    snapshot = tmp_path / "snapshot.json"
    snapshot.write_text(raw, encoding="utf-8")
    env = {**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[2] / "src" / "api")}
    env.pop("R4T_SIMULATION_DB_URL", None)
    exported = subprocess.run(
        [sys.executable, "-m", "app.init_store", "--export-demo-clients",
         "--lot-json", str(snapshot), "--lot-id", "EXPLICIT-DEMO"],
        cwd=tmp_path, env=env, capture_output=True, text=True, encoding="utf-8", check=True)
    sql = exported.stdout
    assert "UPDATE dbo.TransportSimulationLots" in sql
    assert "WHERE id = N'EXPLICIT-DEMO' AND payload = N'" + raw.replace("'", "''") + "'" in sql
    assert "IF @@ROWCOUNT <> 1 THROW" in sql
    assert "demo-customers-v1" in sql
    assert "GRANT " not in sql and "CREATE TABLE" not in sql
    assert snapshot.read_text(encoding="utf-8") == raw
