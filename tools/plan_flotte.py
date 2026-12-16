#!/usr/bin/env python3
"""Démo hors ligne du solveur de flotte (« Palantir des colis », processus 18.0).

Lit l'extraction SLA (fichier pipe, jamais commité), planifie la vague des 22 Renault Master
selon la valeur en jeu (pénalité contractuelle + rétention des comptes à risque), puis, avec une
matrice d'impact v1, re-planifie et calcule le « et si » (oui / non) :

    python tools/plan_flotte.py EXTRACTION.psv
    python tools/plan_flotte.py EXTRACTION.psv --impact IMPACT.json --demo-dir docs/demo/palantir
    python tools/plan_flotte.py EXTRACTION.psv --out C:\\hors-depot\\plan.json

``--out`` écrit le plan complet et doit être hors du dépôt (CON-003) ; ``--demo-dir`` n'écrit
que des agrégats (missions, KPI, colis à plus forte valeur perdue et colis des comptes à
risque). Bibliothèque standard uniquement.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from r4t_fleet import (  # noqa: E402
    FleetSolver,
    Geography,
    default_fleet,
    load_policy,
    parse_impact_matrix,
)
from r4t_fleet.extraction import load_active_parcels  # noqa: E402

ACCOUNTS = ROOT / "docs" / "demo" / "palantir" / "comptes-a-risque.json"
SPOTLIGHT = ("360", "1475")  # colis menacés d'annulation (ROI.md §4)
KIND_FR = {"livraison": "livraison", "enlevement": "enlèvement", "mixte": "tournée mixte",
           "navette": "navette", "relais": "relais", "reserve": "réserve",
           "repositionnement": "repositionnement"}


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
        f"Valeur perdue espérée : {_euros(k['expected_value_lost_eur'])} (pénalités "
        f"{_euros(k['expected_penalty_eur'])} + rétention {_euros(k['expected_retention_loss_eur'])})"
        f" | valeur des comptes protégée : {_euros(k['account_value_protected_eur'])}",
        f"{k['km']:.0f} km ({_euros(k['km_cost_eur'])}) | {k['co2_kg']:.0f} kg CO₂e | remplissage "
        f"max moyen {k['fill_rate_m3']:.0%} | {k['vans_active']} camions actifs, "
        f"{k['vans_reserve']} en réserve | retenus pour la réouverture : {k['held_for_reopening']} | "
        f"avis proactifs à la relation client : {k['proactive_notices']}",
    ]
    fifo = k.get("baseline_fifo")
    if fifo:
        lines.append(
            f"Référence « premier arrivé, premier servi » : valeur perdue "
            f"{_euros(fifo['expected_value_lost_eur'])}, comptes protégés "
            f"{_euros(fifo['account_value_protected_eur'])} → gain du solveur "
            f"{_euros(k['value_gained_vs_fifo_eur'])}")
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
    for account in plan.get("accounts_at_risk", []):
        fifo_account = account.get("fifo", {})
        lines.append(
            f"Compte à risque {account['name']} : {account['parcels_planned']} colis planifiés sur "
            f"{account['parcels_active']} actifs (FIFO : {fifo_account.get('parcels_planned', '—')})"
            f" ; valeur protégée {_euros(account['value_protected_eur'])} sur "
            f"{_euros(account['retention_value_eur'])} ; gain "
            f"{_euros(account.get('gain_vs_fifo_eur', 0.0))} ; retenus pour la réouverture : "
            f"{account.get('held_for_reopening', 0)}")
    by_id = {p["parcel_id"]: p for p in plan["parcels"]}
    for parcel_id in SPOTLIGHT:
        parcel = by_id.get(parcel_id)
        if parcel:
            route = " puis ".join(f"{leg['kind']} {leg['corridor']} le {leg['wave'][8:10]}/"
                                  f"{leg['wave'][5:7]}" for leg in parcel.get("legs", []))
            lines.append(
                f"  Colis {parcel_id} (compte {parcel['account_id']}) : {parcel['status']} via "
                f"{' → '.join(parcel['path']) or 'dépôt'} ; {route} ; valeur en jeu "
                f"{_euros(parcel['value_at_stake_eur'])} ; P(à l'heure) {parcel['p_on_time']}")
    top = sorted(plan["m3_value_by_corridor"].items(), key=lambda kv: (-kv[1], kv[0]))[:5]
    if top and top[0][1] > 0:
        lines.append("Valeur du m³ : " + " ; ".join(f"{c} {_euros(v)}" for c, v in top if v > 0))
    for change in plan["diff"][:8]:
        lines.append(f"  Δ {change['vehicle_id']} : {change['change']}")
    what_if = plan.get("what_if") or {}
    if what_if.get("variable"):
        lines.append(
            f"Question fermée ({what_if['to_role']}) : {what_if['question']} — si oui "
            f"{_euros(what_if['if_true']['expected_value_lost_eur'])}, si non "
            f"{_euros(what_if['if_false']['expected_value_lost_eur'])} ; enjeu "
            f"{_euros(what_if['stake_eur'])} ; demander : {'oui' if what_if['ask_human'] else 'non'}")
    return "\n".join(lines)


def aggregate(plan: dict, top: int) -> dict:
    """Keep every mission and KPI; keep the parcels with the highest expected value lost and
    every parcel of an at-risk account."""
    accounts = {a["account_id"] for a in plan.get("accounts_at_risk", [])}
    ranked = sorted(plan["parcels"], key=lambda p: (-p["expected_value_lost_eur"],
                                                    p["parcel_id"]))
    kept = {p["parcel_id"]: p for p in ranked[:top]}
    kept.update({p["parcel_id"]: p for p in plan["parcels"] if p["account_id"] in accounts})
    parcels = sorted(kept.values(), key=lambda p: p["parcel_id"])
    return {**plan, "parcels": parcels, "parcels_truncated": {
        "kept": len(parcels), "total": len(plan["parcels"]),
        "rule": f"{top} colis à la plus forte valeur perdue espérée + colis des comptes à risque"}}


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
    parser.add_argument("--accounts-at-risk", type=Path, default=ACCOUNTS)
    parser.add_argument("--what-if-variable", help="variable imposée (défaut : plus fort enjeu)")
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
    geo = Geography.from_files(policy=policy)
    parcels = load_active_parcels(args.extraction, geo)
    accounts = json.loads(args.accounts_at_risk.read_text(encoding="utf-8"))["accounts_at_risk"] \
        if args.accounts_at_risk else []
    vans = default_fleet(policy)
    solver = FleetSolver(geo, policy)
    as_of = datetime.fromisoformat(args.as_of)
    started = time.perf_counter()
    before = solver.plan(parcels, vans, as_of, computed_at=as_of, accounts_at_risk=accounts)
    print(summary("Plan avant incident", before))
    print(f"(calcul avec la référence FIFO : {time.perf_counter() - started:.2f} s pour "
          f"{len(parcels)} colis, {len(vans)} camions)")
    plans = {"plan-avant.json": before}
    if args.impact:
        impact = parse_impact_matrix(json.loads(args.impact.read_text(encoding="utf-8")))
        replan_at = datetime.fromisoformat(args.replan_at)
        started = time.perf_counter()
        after = solver.plan(parcels, vans, replan_at, impact=impact, previous=before,
                            computed_at=replan_at, what_if_variable=args.what_if_variable,
                            accounts_at_risk=accounts)
        print(summary(f"Re-planification après {impact.incident_id}", after))
        print(f"(calcul avec « et si » : {time.perf_counter() - started:.2f} s)")
        what_if = after["what_if"]
        if what_if and what_if.get("variable"):
            for name, value in (("plan-si-oui.json", 1.0), ("plan-si-non.json", 0.0)):
                forced = solver.plan(parcels, vans, replan_at,
                                     impact=impact.with_value(what_if["variable"], value),
                                     previous=before, computed_at=replan_at, what_if=False,
                                     accounts_at_risk=accounts)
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
