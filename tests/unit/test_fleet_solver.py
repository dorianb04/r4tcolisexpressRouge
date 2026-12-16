"""Fleet solver (processus 18.0): capacity, custody, barème priority, impact routes, repair."""

import random
import time
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from r4t_fleet import (
    FleetSolver,
    Geography,
    Parcel,
    Van,
    default_fleet,
    indemnity_if_late,
    load_policy,
    parse_impact_matrix,
)
from r4t_fleet.extraction import load_active_parcels

PARIS = ZoneInfo("Europe/Paris")
AS_OF = datetime(2026, 12, 17, 7, 30, tzinfo=PARIS)
LYON_AREA = ("69100|Villeurbanne", "69300|Caluire-et-Cuire", "69200|Venissieux", "69500|Bron",
             "69130|Ecully", "69800|Saint-Priest")


@pytest.fixture(scope="module")
def policy():
    return load_policy()


@pytest.fixture(scope="module")
def solver(policy):
    return FleetSolver(Geography.from_files(policy=policy), policy)


def parcel(pid, state, pickup, delivery, *, dims=(30, 30, 30), kg=5.0,
           deadline=date(2026, 12, 18), indemnity=9.0):
    return Parcel(pid, state, kg, dims, pickup, delivery, deadline, indemnity,
                  registered_at=datetime(2026, 12, 15, 9, tzinfo=PARIS))


def impact(corridors=(), vehicles=(), questions=()):
    return {"schema": "r4t.impact-matrix.v1", "incident_id": "INC-TEST",
            "received_at": "2026-12-17T06:00:00Z", "simulated": True,
            "corridors": list(corridors), "vehicles": list(vehicles),
            "route": "human_validates", "questions_for_humans": list(questions)}


SNOW = {"aucun": 0.0, "moins_30": 0.1, "30_120": 0.4, "plus_120": 0.5}


def replay_loads(mission, volumes, weights):
    m3 = kg = peak_m3 = peak_kg = 0.0
    for stop in mission["stops"]:
        m3 -= sum(volumes[p] for p in stop["parcels_out"])
        kg -= sum(weights[p] for p in stop["parcels_out"])
        m3 += sum(volumes[p] for p in stop["parcels_in"])
        kg += sum(weights[p] for p in stop["parcels_in"])
        peak_m3, peak_kg = max(peak_m3, m3), max(peak_kg, kg)
    return peak_m3, peak_kg, round(m3, 9)


def test_ac022_no_tour_exceeds_capacity_and_unfit_parcel_is_reported(solver):
    """AC-022: no tour above 1 040 kg / 3,65 m³, one tour per parcel, unfit parcel reported."""
    parcels = [parcel(f"L{i:02d}", "EnLivraison", "69001|Lyon", LYON_AREA[i % len(LYON_AREA)],
                      dims=(80, 60, 60), kg=60) for i in range(40)]
    parcels += [
        parcel("BIG-VOL", "EnLivraison", "69001|Lyon", "69100|Villeurbanne", dims=(200, 150, 130)),
        parcel("BIG-KG", "EnLivraison", "69001|Lyon", "69500|Bron", dims=(60, 60, 60), kg=1100),
        parcel("BIG-LONG", "EnLivraison", "69001|Lyon", "69500|Bron", dims=(320, 50, 50)),
    ]
    vans = [Van("LYO-01", "Lyon"), Van("LYO-02", "Lyon")]
    plan = solver.plan(parcels, vans, AS_OF, computed_at=AS_OF)
    volumes = {p.parcel_id: p.volume_m3 for p in parcels}
    weights = {p.parcel_id: p.weight_kg for p in parcels}
    carried = []
    for mission in plan["missions"]:
        peak_m3, peak_kg, final = replay_loads(mission, volumes, weights)
        assert peak_m3 <= 3.65 + 1e-9 and peak_kg <= 1040 + 1e-9
        assert mission["fill_max_m3"] <= 3.65 and final == 0
        carried += [p for stop in mission["stops"] for p in stop["parcels_out"]]
    assert len(carried) == len(set(carried))
    entries = {e["parcel_id"]: e for e in plan["parcels"]}
    for pid in ("BIG-VOL", "BIG-KG", "BIG-LONG"):
        assert entries[pid]["status"] == "flagged" and pid not in carried
        assert "superviseur" in entries[pid]["reason"]
    for pid, entry in entries.items():
        if entry["status"] == "planned":
            assert carried.count(pid) == 1 and len(entry["path"]) == 1
        elif entry["status"] == "deferred":
            assert pid not in carried and entry["reason"]
    assert plan["kpis"]["flagged_too_big"] == 3
    assert plan["kpis"]["parcels_deferred"] > 0  # 40 × 0,29 m³ cannot fit two vans


def test_relay_is_a_two_step_custody_transfer_and_every_load_is_unloaded(solver):
    parcels = [parcel(f"T{i}", "EnTransit", "37000|Tours", "69100|Villeurbanne") for i in range(6)]
    parcels += [parcel(f"Y{i}", "EnTransit", "69001|Lyon", "37300|Joue-les-Tours")
                for i in range(4)]
    vans = [Van("TOU-01", "Tours"), Van("LYO-01", "Lyon")]
    plan = solver.plan(parcels, vans, AS_OF, computed_at=AS_OF)
    meets = {m["vehicle_id"]: s for m in plan["missions"] for s in m["stops"]
             if s["kind"] == "relay_meet"}
    assert set(meets) == {"TOU-01", "LYO-01"} and plan["kpis"]["relays"] == 1
    assert meets["TOU-01"]["place"] == "18000|Bourges"
    assert meets["TOU-01"]["parcels_out"] == meets["LYO-01"]["parcels_in"]
    assert meets["LYO-01"]["parcels_out"] == meets["TOU-01"]["parcels_in"]
    assert meets["TOU-01"]["relay_with"] == "LYO-01"
    for mission in plan["missions"]:
        loaded = sorted(p for s in mission["stops"] for p in s["parcels_in"])
        unloaded = sorted(p for s in mission["stops"] for p in s["parcels_out"])
        assert loaded == unloaded  # nobody is left without a holder
    entries = {e["parcel_id"]: e for e in plan["parcels"]}
    assert entries["T0"]["path"] == ["TOU-01", "LYO-01"]


def test_same_region_pickup_goes_direct_without_depot(solver):
    parcels = [parcel("D1", "Enregistre", "69100|Villeurbanne", "69200|Venissieux"),
               parcel("D2", "Enregistre", "69500|Bron", "69500|Bron")]
    plan = solver.plan(parcels, [Van("LYO-01", "Lyon")], AS_OF, computed_at=AS_OF)
    mission = plan["missions"][0]

    def visits(pid):
        return [(s["kind"], s["place"]) for s in mission["stops"]
                if pid in s["parcels_in"] + s["parcels_out"]]

    assert visits("D1") == [("pickup", "69100|Villeurbanne"), ("delivery", "69200|Venissieux")]
    assert visits("D2") == [("pickup", "69500|Bron"), ("delivery", "69500|Bron")]
    assert plan["kpis"]["same_region_direct"] == 2


def test_lateness_cost_uses_the_bareme_key_account_before_c2c(solver):
    key, _ = indemnity_if_late(service_code="small_national_lt_200km", sender_kind="business",
                               recipient_kind="individual", key_account=True,
                               client_parcels_last_12_months=500)
    c2c, _ = indemnity_if_late(service_code="small_national_lt_200km", sender_kind="individual",
                               recipient_kind="individual", client_parcels_last_12_months=3)
    assert (key, c2c) == (6.0, 2.0)  # 75 % and 25 % of 8 €
    parcels = [
        parcel("C2C", "EnLivraison", "69001|Lyon", "69500|Bron", dims=(150, 110, 130),
               deadline=date(2026, 12, 17), indemnity=c2c),
        parcel("KEY", "EnLivraison", "69001|Lyon", "69500|Bron", dims=(150, 110, 130),
               deadline=date(2026, 12, 17), indemnity=key),
    ]
    plan = solver.plan(parcels, [Van("LYO-01", "Lyon")], AS_OF, computed_at=AS_OF)
    entries = {e["parcel_id"]: e for e in plan["parcels"]}
    assert entries["KEY"]["status"] == "planned" and entries["C2C"]["status"] == "deferred"
    assert entries["C2C"]["expected_penalty_eur"] > 0


def test_at_risk_account_outranks_a_higher_penalty_and_beats_fifo(solver):
    """Value at stake = barème penalty + retention share of an at-risk account (HYP-F16/17)."""
    def job(pid, account, registered_day, indemnity):
        return Parcel(pid, "EnLivraison", 5.0, (150, 110, 130), "69001|Lyon", "69500|Bron",
                      date(2026, 12, 17), indemnity, account_id=account,
                      registered_at=datetime(2026, 12, registered_day, 9, tzinfo=PARIS))

    parcels = [job("OLD-KEY", "77", 10, 6.0), job("RISK", "25", 15, 2.0)]
    accounts = [{"account_id": "25", "name": "Vertbaudet", "annual_revenue_eur": 2556.39,
                 "kind": "business"}]
    plan = solver.plan(parcels, [Van("LYO-01", "Lyon")], AS_OF, computed_at=AS_OF,
                       accounts_at_risk=accounts)
    entries = {e["parcel_id"]: e for e in plan["parcels"]}
    retention = (2556.39 + 500) * 0.10
    assert entries["RISK"]["status"] == "planned" and entries["OLD-KEY"]["status"] == "deferred"
    assert entries["RISK"]["value_at_stake_eur"] == round(2.0 + retention, 2)
    assert entries["RISK"]["account_id"] == "25" and entries["OLD-KEY"]["retention_share_eur"] == 0
    kpis = plan["kpis"]
    assert kpis["account_value_protected_eur"] > 0
    assert kpis["baseline_fifo"]["account_value_protected_eur"] == 0  # FIFO takes the oldest
    assert kpis["value_gained_vs_fifo_eur"] > 0
    assert plan["accounts_at_risk"][0]["fifo"]["parcels_planned"] == 0


def test_plan_is_deterministic_and_versioned(solver):
    parcels = [parcel(f"P{i}", "EnTransit", "37000|Tours", "75011|PARIS") for i in range(20)]
    vans = default_fleet(solver.policy)
    one = solver.plan(parcels, vans, AS_OF, computed_at=AS_OF)
    two = solver.plan(list(reversed(parcels)), list(reversed(vans)), AS_OF, computed_at=AS_OF)
    assert one == two
    assert one["schema"] == "r4t.fleet-plan.v1" and len(one["inputs_sha256"]) == 64
    assert one["requires_human"] is True and one["decider"] == "optimizer"


def _lyon_jobs():
    return [parcel(f"J{i}", "EnLivraison", "69001|Lyon", LYON_AREA[i % 6],
                   deadline=date(2026, 12, 17)) for i in range(8)]


def test_confidence_routes_of_the_impact_matrix(solver):
    """≥ 0,85 applied; 0,60–0,85 applied and asked; < 0,60 never applied (a human decides)."""
    def jobs():
        return [parcel(f"T{i}", "EnTransit", "37000|Tours", "69100|Villeurbanne",
                       deadline=date(2026, 12, 18)) for i in range(6)]

    vans = [Van("TOU-01", "Tours"), Van("LYO-01", "Lyon"), Van("BOU-01", "Bourges")]
    base = solver.plan(jobs(), vans, AS_OF, computed_at=AS_OF)

    def with_route(route):
        corridor = {"corridor": "Tours>Lyon", "p_affected": 0.95, "delay_levels": SNOW,
                    "route": route}
        return solver.plan(jobs(), vans, AS_OF, impact=impact([corridor]), computed_at=AS_OF)

    automatic, validates, decides = (with_route(r) for r in (
        "automatic", "human_validates", "human_decides"))
    penalty = base["kpis"]["expected_penalty_eur"]
    assert automatic["kpis"]["expected_penalty_eur"] > penalty
    assert validates["kpis"]["expected_penalty_eur"] > penalty
    assert decides["kpis"]["expected_penalty_eur"] == penalty
    assert decides["missions"] == base["missions"]
    assert validates["what_if"]["variable"] == "corridors[Tours>Lyon].p_affected"
    assert automatic["what_if"]["variable"] is None and not automatic["what_if"]["ask_human"]


def test_what_if_asks_one_closed_question_with_its_stake(solver):
    parcels = [parcel(f"T{i}", "EnTransit", "37000|Tours", "69100|Villeurbanne",
                      deadline=date(2026, 12, 18), indemnity=15.0) for i in range(10)]
    corridors = [{"corridor": "Tours>Lyon", "p_affected": 0.7, "delay_levels": SNOW,
                  "route": "human_validates"},
                 {"corridor": "Lyon>Lyon", "p_affected": 0.55, "delay_levels": SNOW,
                  "route": "human_validates"}]
    question = {"variable": "corridors[Tours>Lyon].p_affected", "question": "Neige A71 ?",
                "to_role": "Tour de contrôle", "reason": "0,70"}
    plan = solver.plan(parcels, [Van("TOU-01", "Tours"), Van("LYO-01", "Lyon")], AS_OF,
                       impact=impact(corridors, questions=[question]), computed_at=AS_OF)
    what_if = plan["what_if"]
    assert what_if["variable"] == "corridors[Tours>Lyon].p_affected"  # asked by the matrix
    assert what_if["question"] == "Neige A71 ?" and what_if["to_role"] == "Tour de contrôle"
    true, false = what_if["if_true"], what_if["if_false"]
    assert true["expected_penalty_eur"] > false["expected_penalty_eur"]
    assert what_if["stake_eur"] >= true["expected_penalty_eur"] - false["expected_penalty_eur"]
    assert what_if["ask_human"] is True


def test_unavailable_vehicle_goes_to_reserve_with_a_diff(solver):
    vehicle = {"vehicle_id": "LYO-01", "p_affected": 1.0, "p_unavailable": 0.9,
               "delay_levels": SNOW, "route": "automatic"}
    plan = solver.plan(_lyon_jobs(), [Van("LYO-01", "Lyon"), Van("LYO-02", "Lyon")], AS_OF,
                       impact=impact(vehicles=[vehicle]), computed_at=AS_OF)
    missions = {m["vehicle_id"]: m for m in plan["missions"]}
    assert missions["LYO-01"]["kind"] == "reserve" and missions["LYO-02"]["kind"] != "reserve"
    assert any(d["vehicle_id"] == "LYO-01" for d in plan["diff"])


def test_replan_keeps_departed_vans_and_only_changes_what_is_needed(solver):
    parcels = [parcel(f"T{i}", "EnTransit", "37000|Tours", "75011|PARIS") for i in range(6)]
    parcels += _lyon_jobs()
    vans = [Van("TOU-01", "Tours"), Van("PAR-01", "Paris"), Van("LYO-01", "Lyon")]
    before = solver.plan(parcels, vans, AS_OF, computed_at=AS_OF)
    same = solver.plan(parcels, vans, AS_OF + timedelta(minutes=5), previous=before,
                       computed_at=AS_OF)
    assert not any(m["changed_from_previous"] for m in same["missions"])
    vehicle = {"vehicle_id": "LYO-01", "p_affected": 1.0, "p_unavailable": 0.9,
               "delay_levels": SNOW, "route": "automatic"}
    later = AS_OF + timedelta(hours=1)  # every van has left its depot
    after = solver.plan(parcels, vans, later, impact=impact(vehicles=[vehicle]),
                        previous=before, computed_at=AS_OF)
    old = {m["vehicle_id"]: m for m in before["missions"]}
    moving = [m for m in after["missions"] if m["kind"] != "reserve"]
    assert moving
    for mission in moving:
        assert mission.get("locked") is True
        assert mission["stops"] == old[mission["vehicle_id"]]["stops"]
    assert all("prochain arrêt" in d["change"] for d in after["diff"])
    assert any("indisponible" in d["change"] for d in after["diff"]
               if d["vehicle_id"] == "LYO-01")


def test_impact_matrix_contract_is_validated():
    with pytest.raises(ValueError):
        parse_impact_matrix({"schema": "other"})
    with pytest.raises(ValueError):
        parse_impact_matrix(impact([{"corridor": "Lyon>Lyon", "p_affected": 0.5,
                                     "delay_levels": {"aucun": 0.5}, "route": "automatic"}]))
    with pytest.raises(ValueError):
        parse_impact_matrix(impact([{"corridor": "Lyon>Lyon", "p_affected": 1.5,
                                     "route": "automatic"}]))


def test_full_fleet_is_planned_within_the_time_bound(solver):
    rng = random.Random(18)
    places = sorted(solver.geo.coords)
    states = ("EnTransit", "Enregistre", "EnLivraison")
    parcels = [parcel(f"S{i:04d}", states[i % 3], rng.choice(places), rng.choice(places),
                      dims=(rng.randint(10, 90), rng.randint(10, 60), rng.randint(5, 50)),
                      kg=rng.uniform(0.2, 30), deadline=date(2026, 12, 17 + rng.randint(0, 4)),
                      indemnity=rng.choice((2.0, 3.0, 6.0, 9.0)))
               for i in range(1390)]
    corridors = [{"corridor": "Tours>Lyon", "p_affected": 0.72, "delay_levels": SNOW,
                  "route": "human_validates"}]
    started = time.perf_counter()
    plan = solver.plan(parcels, default_fleet(solver.policy), AS_OF,
                       impact=impact(corridors), computed_at=AS_OF)
    assert time.perf_counter() - started < 5
    kpis = plan["kpis"]
    assert kpis["parcels_planned"] + kpis["parcels_deferred"] + kpis["flagged_too_big"] == 1390
    assert all(value >= 0 for value in plan["m3_value_by_corridor"].values())


def test_extraction_reader_uses_rules_for_deadline_and_indemnity(tmp_path, solver):
    header = ("colis_id|expediteur_id|typologie_client|colis_annuels_estimes|longueur_cm|"
              "largeur_cm|hauteur_cm|poids_kg|cp_enlevement|ville_enlevement|pays_enlevement|"
              "cp_livraison|ville_livraison|pays_livraison|etat_courant|enregistre_le|"
              "pris_en_charge_le|premiere_presentation_le|livre_le|a_eu_absence|"
              "a_eu_acces_impossible|a_eu_refus|cout_bareme_vue_ht")
    rows = [
        "1|1|grand compte|500|20|20|20|1|37000|Tours|France|69001|Lyon|France|EnTransit|"
        "2026-12-14T08:00:00|2026-12-14T10:00:00|NULL|NULL|0|0|0|12",
        "2|2|particulier|3|20|20|20|1|69100|Villeurbanne|France|69200|Venissieux|France|"
        "Enregistre|2026-12-16T08:00:00|NULL|NULL|NULL|0|0|0|8",
        "3|3|particulier|3|20|20|20|1|69100|Villeurbanne|France|69200|Venissieux|France|"
        "Livre|2026-12-10T08:00:00|NULL|NULL|NULL|0|0|0|8",
    ]
    path = tmp_path / "extraction.psv"
    path.write_text("\n".join([header, "-" * 20, *rows]) + "\n", encoding="utf-8")
    parcels = {p.parcel_id: p for p in load_active_parcels(path, solver.geo)}
    assert set(parcels) == {"1", "2"}
    assert parcels["1"].deadline == date(2026, 12, 17) and parcels["1"].indemnity_eur == 9.0
    assert parcels["2"].indemnity_eur == 2.0 and "HYP-F11" in parcels["2"].hypotheses
