#!/usr/bin/env python3
"""Démo hors ligne du solveur de flotte (« Palantir des colis », processus 18.0).

Lit l'extraction SLA (fichier pipe, jamais commité), planifie la vague des 22 Renault Master
puis, avec une matrice d'impact v1, re-planifie et calcule le « et si » (oui / non) :

    python tools/plan_flotte.py EXTRACTION.psv
    python tools/plan_flotte.py EXTRACTION.psv --impact docs/demo/palantir/impact-neige-lyon.fixture.json
    python tools/plan_flotte.py EXTRACTION.psv --impact IMPACT.json --demo-dir docs/demo/palantir
    python tools/plan_flotte.py EXTRACTION.psv --out C:\\hors-depot\\plan.json

``--out`` écrit le plan complet et doit être hors du dépôt (CON-003) ; ``--demo-dir`` n'écrit
que des agrégats (missions, KPI, colis les plus à risque tronqués). Bibliothèque standard.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from r4t_fleet import (  # noqa: E402
    FleetSolver,
    Geography,
    Parcel,
    default_fleet,
    indemnity_if_late,
    load_policy,
    parse_impact_matrix,
)
from r4t_fleet.extraction import load_active_parcels  # noqa: E402

PARIS = ZoneInfo("Europe/Paris")
LEA_ID = "DEMO-LEA-0001"
KIND_FR = {"livraison": "livraison", "enlevement": "enlèvement", "mixte": "tournée mixte",
           "navette": "navette", "relais": "relais", "reserve": "réserve",
           "repositionnement": "repositionnement"}


def lea_parcel() -> Parcel:
    """Léa : 50×40×30 cm, 9 kg, Tours → Lyon, C2C, prise en charge lundi 14/12 à 10 h."""
    indemnity, hypotheses = indemnity_if_late(
        service_code="big_national", sender_kind="individual", recipient_kind="individual",
        client_parcels_last_12_months=1,
    )
    return Parcel(
        parcel_id=LEA_ID, state="EnTransit", weight_kg=9.0, dims_cm=(50, 40, 30),
        pickup="37000|Tours", delivery="69001|Lyon", deadline=date(2027, 1, 6),
        indemnity_eur=indemnity, registered_at=datetime(2026, 12, 14, 10, tzinfo=PARIS),
        expected_by=date(2026, 12, 24), hypotheses=hypotheses,
    )


def _euros(value: float) -> str:
    return f"{value:,.2f} €".replace(",", " ").replace(".", ",")


def summary(title: str, plan: dict) -> str:
    k = plan["kpis"]
    lines = [
        f"\n=== {title} — vague du {plan['wave_start'][:16].replace('T', ' ')} "
        f"(entrées {plan['inputs_sha256'][:12]}) ===",
        f"Colis planifiés : {k['parcels_planned']} | différés : {k['parcels_deferred']} | "
        f"hors gabarit signalés : {k['flagged_too_big']} | même région en direct : "
        f"{k['same_region_direct']} | relais : {k['relays']}",
        f"Pénalité espérée : {_euros(k['expected_penalty_eur'])} | {k['km']:.0f} km "
        f"({_euros(k['km_cost_eur'])}) | {k['co2_kg']:.0f} kg CO₂e | remplissage max moyen "
        f"{k['fill_rate_m3']:.0%} | {k['vans_active']} camions actifs, {k['vans_reserve']} en "
        "réserve",
    ]
    for mission in plan["missions"]:
        moved = sum(len(stop["parcels_in"]) for stop in mission["stops"])
        relay = next((s["relay_with"] for s in mission["stops"] if s["relay_with"]), None)
        meet = next((s["place"].split("|")[1] for s in mission["stops"]
                     if s["kind"] == "relay_meet"), None)
        extra = f" ↔ {relay} à {meet}" if relay else ""
        flag = " *modifiée*" if mission["changed_from_previous"] else ""
        lines.append(
            f"  {mission['vehicle_id']:<10} {mission['depot']:<20} "
            f"{KIND_FR[mission['kind']]:<14} {len(mission['stops']):>3} arrêts {moved:>3} colis "
            f"{mission['km']:>6.0f} km  {mission['fill_max_m3']:.2f} m³{extra}{flag}")
    lea = next((p for p in plan["parcels"] if p["parcel_id"] == LEA_ID), None)
    if lea:
        route = " puis ".join(f"{leg['kind']} {leg['corridor']} le {leg['wave'][8:10]}/"
                              f"{leg['wave'][5:7]}" for leg in lea.get("legs", []))
        lines.append(
            f"Colis de Léa : {lea['status']} via {' → '.join(lea['path']) or 'dépôt'} ; {route} ; "
            f"arrivée estimée {(lea['eta'] or '—')[:10]} (attendu le {lea.get('expected_by')}, "
            f"date limite {lea['deadline']}) ; P(à l'heure) {lea['p_on_time']}")
        if lea["reason"]:
            lines.append(f"  motif : {lea['reason']}")
    top = sorted(plan["m3_value_by_corridor"].items(), key=lambda kv: (-kv[1], kv[0]))[:5]
    if top and top[0][1] > 0:
        lines.append("Valeur du m³ : " + " ; ".join(f"{c} {_euros(v)}" for c, v in top if v > 0))
    for change in plan["diff"][:8]:
        lines.append(f"  Δ {change['vehicle_id']} : {change['change']}")
    what_if = plan.get("what_if") or {}
    if what_if.get("variable"):
        lines.append(
            f"Question fermée ({what_if['to_role']}) : {what_if['question']} — si oui "
            f"{_euros(what_if['if_true']['expected_penalty_eur'])}, si non "
            f"{_euros(what_if['if_false']['expected_penalty_eur'])} ; enjeu "
            f"{_euros(what_if['stake_eur'])} ; demander : {'oui' if what_if['ask_human'] else 'non'}")
    return "\n".join(lines)


def aggregate(plan: dict, top: int) -> dict:
    """Keep every mission and KPI; keep only the most at-risk parcels (+ Léa) for the demo."""
    ranked = sorted(
        (p for p in plan["parcels"] if p["parcel_id"] != LEA_ID),
        key=lambda p: (-p["expected_penalty_eur"], p["p_on_time"] if p["p_on_time"] is not None
                       else 1, p["parcel_id"]),
    )
    kept = ranked[:top] + [p for p in plan["parcels"] if p["parcel_id"] == LEA_ID]
    return {**plan, "parcels": kept, "parcels_truncated": {
        "kept": len(kept), "total": len(plan["parcels"]),
        "rule": f"{top} colis à la pénalité espérée la plus forte + le colis de Léa"}}


def _inside_repo(path: Path) -> bool:
    try:
        path.resolve().relative_to(ROOT)
        return True
    except ValueError:
        return False


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("extraction", type=Path)
    parser.add_argument("--as-of", default="2026-12-17T07:30:00+01:00")
    parser.add_argument("--replan-at", default="2026-12-17T07:40:00+01:00")
    parser.add_argument("--impact", type=Path)
    parser.add_argument("--what-if-variable", default="corridors[Tours>Lyon].p_affected")
    parser.add_argument("--no-lea", action="store_true")
    parser.add_argument("--out", type=Path, help="plan complet (hors dépôt)")
    parser.add_argument("--demo-dir", type=Path, help="agrégats de démonstration")
    parser.add_argument("--top", type=int, default=200)
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if args.out and _inside_repo(args.out):
        parser.error("--out doit être hors du dépôt : le plan complet contient des données "
                     "réelles (CON-003).")
    policy = load_policy()
    geo = Geography.from_files(policy["depots"], detour_factor=policy["detour_factor"])
    parcels = load_active_parcels(args.extraction, geo)
    if not args.no_lea:
        parcels.append(lea_parcel())
    vans = default_fleet(policy)
    solver = FleetSolver(geo, policy)
    as_of = datetime.fromisoformat(args.as_of)
    started = time.perf_counter()
    before = solver.plan(parcels, vans, as_of, computed_at=as_of)
    print(summary("Plan avant incident", before))
    print(f"(calcul : {time.perf_counter() - started:.2f} s pour {len(parcels)} colis, "
          f"{len(vans)} camions)")
    plans = {"plan-avant.json": before}
    if args.impact:
        impact = parse_impact_matrix(json.loads(args.impact.read_text(encoding="utf-8")))
        replan_at = datetime.fromisoformat(args.replan_at)
        started = time.perf_counter()
        after = solver.plan(parcels, vans, replan_at, impact=impact, previous=before,
                            computed_at=replan_at, what_if_variable=args.what_if_variable)
        print(summary(f"Re-planification après {impact.incident_id}", after))
        print(f"(calcul avec « et si » : {time.perf_counter() - started:.2f} s)")
        what_if = after["what_if"]
        if what_if and what_if.get("variable"):
            for name, value in (("plan-si-oui.json", 1.0), ("plan-si-non.json", 0.0)):
                forced = solver.plan(parcels, vans, replan_at,
                                     impact=impact.with_value(what_if["variable"], value),
                                     previous=before, computed_at=replan_at, what_if=False)
                forced["what_if"] = {**what_if, "this_branch": "if_true" if value else "if_false"}
                plans[name] = forced
                print(summary(f"Si {'OUI' if value else 'NON'} : {what_if['variable']}", forced))
        before["what_if"] = {**before["what_if"], "next_incident": impact.incident_id}
    if args.out:
        args.out.write_text(json.dumps(plans, ensure_ascii=False, indent=1), encoding="utf-8")
    if args.demo_dir:
        args.demo_dir.mkdir(parents=True, exist_ok=True)
        for name, plan in plans.items():
            target = args.demo_dir / name
            target.write_text(json.dumps(aggregate(plan, args.top), ensure_ascii=False,
                                         separators=(",", ":")) + "\n", encoding="utf-8")
            print(f"écrit : {target} ({target.stat().st_size // 1024} Ko)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
