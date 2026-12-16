"""FleetPlan v1 contract consumed by the control tower, and the committed Palantir demo files."""

import json
from pathlib import Path

import pytest

DEMO = Path(__file__).resolve().parents[2] / "docs" / "demo" / "palantir"
MISSION_KINDS = {"enlevement", "livraison", "mixte", "navette", "relais", "reserve",
                 "repositionnement"}
STOP_KINDS = {"pickup", "delivery", "relay_meet", "depot"}
TOP = {"schema", "computed_at", "as_of", "inputs_sha256", "hypotheses", "missions", "parcels",
       "kpis", "m3_value_by_corridor", "diff", "what_if"}
KPIS = {"parcels_planned", "parcels_deferred", "flagged_too_big", "same_region_direct",
        "relays", "expected_penalty_eur", "km", "co2_kg", "fill_rate_m3",
        "account_value_protected_eur", "baseline_fifo", "value_gained_vs_fifo_eur"}


def check_fleet_plan(plan):
    assert plan["schema"] == "r4t.fleet-plan.v1" and TOP <= set(plan)
    assert plan["requires_human"] is True and len(plan["inputs_sha256"]) == 64
    assert KPIS <= set(plan["kpis"])
    for mission in plan["missions"]:
        assert mission["kind"] in MISSION_KINDS
        assert {"vehicle_id", "depot", "stops", "km", "co2_kg", "fill_max_m3", "fill_max_kg",
                "changed_from_previous"} <= set(mission)
        assert mission["fill_max_m3"] <= 3.65 and mission["fill_max_kg"] <= 1040
        for seq, stop in enumerate(mission["stops"], 1):
            assert stop["seq"] == seq and stop["kind"] in STOP_KINDS
            assert {"place", "eta", "parcels_in", "parcels_out", "relay_with"} <= set(stop)
            assert (stop["relay_with"] is not None) == (stop["kind"] == "relay_meet")
    for parcel in plan["parcels"]:
        assert parcel["status"] in {"planned", "deferred", "flagged"}
        assert {"parcel_id", "account_id", "path", "eta", "deadline", "p_on_time",
                "expected_penalty_eur", "value_at_stake_eur", "reason"} <= set(parcel)
        assert parcel["status"] == "planned" or parcel["reason"]
    what_if = plan["what_if"]
    assert {"variable", "if_true", "if_false", "stake_eur", "ask_human"} <= set(what_if)


@pytest.mark.parametrize("name", ["plan-avant.json", "plan-si-oui.json", "plan-si-non.json"])
def test_demo_fleet_plans_follow_the_contract(name):
    path = DEMO / name
    assert path.stat().st_size < 500_000
    plan = json.loads(path.read_text(encoding="utf-8"))
    check_fleet_plan(plan)
    assert len(plan["missions"]) == 22
    parcels = {p["parcel_id"]: p for p in plan["parcels"]}
    assert "DEMO-LEA-0001" not in parcels
    for parcel_id, account in (("360", "10"), ("1475", "25")):  # ROI.md §4
        parcel = parcels[parcel_id]
        assert parcel["account_id"] == account and parcel["status"] == "planned"
        assert parcel["value_at_stake_eur"] > parcel["retention_share_eur"] > 0
    assert parcels["1475"]["path"][0].startswith(("VAN-PAR", "VAN-ISY"))
    kpis = plan["kpis"]
    assert kpis["account_value_protected_eur"] > kpis["baseline_fifo"]["account_value_protected_eur"]
    assert kpis["value_gained_vs_fifo_eur"] > 0
    assert {a["name"] for a in plan["accounts_at_risk"]} == {"Zara", "Vertbaudet"}
    if name != "plan-avant.json":
        assert plan["what_if"]["variable"].startswith(("corridors[", "vehicles["))
        assert plan["what_if"]["ask_human"] is True


def test_demo_relay_meets_are_symmetric_custody_transfers():
    plan = json.loads((DEMO / "plan-avant.json").read_text(encoding="utf-8"))
    meets = {m["vehicle_id"]: s for m in plan["missions"] for s in m["stops"]
             if s["kind"] == "relay_meet"}
    assert meets
    for vehicle, stop in meets.items():
        other = meets[stop["relay_with"]]
        assert other["relay_with"] == vehicle and other["place"] == stop["place"]
        assert other["parcels_in"] == stop["parcels_out"]
