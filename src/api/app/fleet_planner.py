"""Identified simulation units, disjoint trips and bounded marginal fleet allocation."""

from copy import deepcopy
from decimal import Decimal
from time import monotonic

from .automatic_planner import NoLoadableCandidate, automatic_plan
from .demo_clients import client_context
from .emissions import calculate_emissions
from .models import PlanRequest
from .planner import priority, priority_reason
from .planning_decisions import business_score, decision_records
from .planning_models import DeclaredTruck, PlanningCatalog
from .sla import exposure


def fleet_plan(source: dict, catalog: PlanningCatalog, matrix, declarations: list[dict],
               profiles: dict, trucks: list[DeclaredTruck], mode: str | None = None):
    mode = mode or catalog.default_mode
    customers = client_context(source)
    business_values = customers["values_cents"] if customers else None
    unknown = {t.vehicle_profile_id for t in trucks} - {v.id for v in catalog.vehicles}
    if unknown:
        raise ValueError("Profil de camion inconnu : " + ", ".join(sorted(unknown)))
    request = PlanRequest(
        **{key: source[key] for key in ("service_date", "parcels", "next_presentation_date",
                                      "planning_source", "route_stops")},
        depot_id=source.get("depot_id", "DEPOT-SIM"), mode=mode,
        robot_id=catalog.robots[0].id, vehicle_id=trucks[0].vehicle_profile_id)
    remaining = {p["id"] for p in source["parcels"]}
    pending = list(trucks)
    routes, evaluations, attempts, searches = [], [], [], []
    chosen_returns = set()
    started = monotonic()
    deadline = started + 8
    truncated = False
    while remaining and pending and monotonic() < deadline:
        candidates = []
        # Equivalent declared units reuse a profile computation, not a fictional asset.
        for profile_id in dict.fromkeys(t.vehicle_profile_id for t in pending):
            if monotonic() >= deadline:
                truncated = True
                break
            subset = {**source, "parcels": [p for p in source["parcels"] if p["id"] in remaining]}
            trial_catalog = catalog.model_copy(update={
                "vehicles": [v for v in catalog.vehicles if v.id == profile_id]})
            needed_stops = {p["stop"] for p in subset["parcels"]}
            trial_returns = [r for r in declarations if r["id"] not in chosen_returns
                             and r["declaration"]["stop"] in needed_stops]
            trial_deadline = min(deadline, monotonic() + 0.6)
            try:
                payload, result = automatic_plan(
                    subset, trial_catalog, matrix, trial_returns, profiles, mode,
                    deadline=trial_deadline, refine=True,
                    customer_snapshot=customers)
            except NoLoadableCandidate as exc:
                truncated = truncated or monotonic() >= trial_deadline
                attempts.append({"round": len(routes), "vehicle_profile_id": profile_id,
                                 "status": "no-candidate", "reason": str(exc)})
                continue
            searches.append({"round": len(routes), "vehicle_profile_id": profile_id,
                             **result["automatic"]["solver"]})
            ids = {p["id"] for p in result["placements"]}
            emissions = calculate_emissions(payload, result, profiles[profile_id])
            carbon = (float(emissions["emissions_kgco2e"])
                      if emissions["status"] == "estimated" else None)
            score = business_score(request, ids, result["metrics"]["margin_cents"],
                                   len(result["automatic"]["returns"]), carbon,
                                   result["automatic"]["route"]["duration_seconds"], business_values,
                                   result["automatic"]["route"]["distance_m"])
            candidates.append({"request": payload, "result": result, "emissions": emissions,
                               "score": score, "profile_id": profile_id, "selected_ids": ids})
        if not candidates:
            break
        winner = max(candidates, key=lambda c: c["score"])
        protects = any(p.id in winner["selected_ids"] and priority(p, request) <= 3
                       for p in request.parcels)
        should_idle = (sum(business_values[p] for p in winner["selected_ids"]) == 0
                       if business_values else
                       mode == "normal" and winner["result"]["metrics"]["margin_cents"] < 0)
        if not protects and should_idle:
            attempts.append({"round": len(routes), "status": "idle-preferred",
                             "reason": ("Aucun engagement protege ; valeur additionnelle declaree nulle."
                                        if business_values else
                                        "Aucun engagement protege ; marge marginale negative.")})
            break
        truck = next(t for t in pending if t.vehicle_profile_id == winner["profile_id"])
        for candidate in candidates:
            evaluations.append({
                "round": len(routes), "chosen": candidate is winner,
                "vehicle_profile_id": candidate["profile_id"],
                "score": list(candidate["score"]), "selected_ids": sorted(candidate["selected_ids"]),
            })
        winner["truck_id"] = truck.id
        winner["score"] = list(winner["score"])
        winner["selected_ids"] = sorted(winner["selected_ids"])
        routes.append(winner)
        remaining.difference_update(winner["selected_ids"])
        pending.remove(truck)
        chosen_returns.update(r["id"] for r in winner["result"]["automatic"]["returns"])
    if not routes:
        raise ValueError("Aucune tournee retenue pour les camions declares ; "
                         "consulter disponibilite, compatibilite, valeur et cout marginal.")
    truncated = truncated or bool(remaining and pending and monotonic() >= deadline)
    base = deepcopy(routes[0]["result"])
    base["placements"] = [
        {**p, "stop": trip["result"]["automatic"]["source_stop_ids"][str(p["stop"])],
         "truck_id": trip["truck_id"]}
        for trip in routes for p in trip["result"]["placements"]]
    base["load_order"] = [p for trip in routes for p in trip["result"]["load_order"]]
    base["unload_order"] = [p for trip in routes for p in trip["result"]["unload_order"]]
    base["excluded"] = [
        {"id": p.id, "priority": priority(p, request), "priority_reason": priority_reason(p, request),
         "arbitration": p.reports >= 2,
         "reason": ("Colis non disponible physiquement" if not p.available else
                    "Controle d'avarie requis" if p.damage_hold else
                    "Aucune affectation retenue dans la recherche de flotte bornee ; "
                    "compatibilite, priorites et cout des tournees examines.")}
        for p in request.parcels if p.id in remaining]
    selected_ids = {p["id"] for p in base["placements"]}
    if len(selected_ids) != len(base["placements"]) or len(set(base["load_order"])) != len(selected_ids):
        raise ValueError("Affectation de flotte incoherente : colis duplique.")
    protected_missing = any(p["priority"] <= 2 or p["arbitration"] for p in base["excluded"])
    base["blockers"] = (["Engagement menace ou reports repetes : arbitrage requis"]
                        if protected_missing else [])
    if request.next_presentation_date is None:
        base["blockers"].append("Prochaine presentation inconnue : planning requis.")
    base["rule_checks"] = [
        {"id": "promises", "title": "1. Proteger les promesses", "status":
         "blocked" if base["blockers"] else "passed",
         "detail": "Controle sur l'ensemble des tournees, pas camion par camion.",
         "parcel_ids": [p["id"] for p in base["excluded"]]},
        {"id": "accessibility", "title": "2. Chargements distincts et colis uniques",
         "status": "passed", "detail": "Chaque tournee a son propre chargement 3D verifie.",
         "parcel_ids": sorted(selected_ids)},
    ]
    base["sla"] = exposure(request, selected_ids, {
        p.id for p in request.parcels if p.available and not p.damage_hold and any(
            p.weight_kg <= r.max_kg and max(p.length_cm, p.width_cm, p.height_cm) <= r.max_side_cm
            and (not p.fragile or r.fragile) for r in catalog.robots)})
    metrics = base["metrics"]
    for key in ("selected", "weight_kg", "reference_cents", "extra_cents", "cost_cents",
                "margin_cents", "revenue_cents", "loaded_volume_m3", "vehicle_volume_m3", "stacked"):
        metrics[key] = sum(t["result"]["metrics"][key] for t in routes)
    metrics["excluded"] = len(remaining)
    metrics["volume_percent"] = round(
        100 * metrics["loaded_volume_m3"] / metrics["vehicle_volume_m3"], 1)
    base["fleet"] = {
        "version": "declared-fleet-v1", "source": "operator-declared-simulation-units",
        "trucks": [t.model_dump() for t in trucks], "routes": routes,
        "unused_truck_ids": [t.id for t in pending], "evaluations": evaluations, "attempts": attempts,
        "searches": searches, "elapsed_seconds": round(monotonic() - started, 3),
        "method": "bounded-greedy-marginal-trips-with-profile-reuse-and-3D-checks",
        "optimality_proven": False, "search_truncated": truncated,
        "limitations": [
            "Unites declarees de simulation : identite, disponibilite et gabarit reels non verifies.",
            "Affectation gloutonne bornee, pas un optimum conjoint de flotte.",
            "Un robot peut preparer plusieurs camions successivement ; horaires non ordonnances.",
            "Une tournee par unite dans cette proposition ; aucune reservation de camion physique.",
        ],
    }
    auto = base["automatic"]
    auto["source_stops"] = source["route_stops"]
    auto["source_stop_ids"] = {str(s["stop"]): s["stop"] for s in source["route_stops"]}
    auto["returns"] = [{**r, "truck_id": t["truck_id"]} for t in routes
                       for r in t["result"]["automatic"]["returns"]]
    auto["return_bay"] = None
    auto["return_placements"] = []
    auto["alternatives"] = []
    auto["excluded_returns"] = [
        {"id": r["id"], "reference": r["declaration"]["reference"],
         "reason": "Non retenu dans les tournees calculees, sans preuve d'impossibilite globale."}
        for r in declarations if r["id"] not in chosen_returns]
    auto["solver"] = {
        "name": "OR-Tools Routing / bounded marginal fleet allocation",
        "scope": "declared-fleet/disjoint-trips/bounded-greedy", "optimality_proven": False,
        "packing_budget_seconds": 8, "budget_scope": "fleet-search-not-request-timeout",
        **{key: sum(s[key] for s in searches) for key in
           ("evaluated_candidates", "evaluated_resource_pairs", "total_resource_pairs")},
        "search_truncated": truncated or any(s["search_truncated"] for s in searches),
    }
    base["optimizer"] = {
        "method": "Independent 3D packing per retained truck; no global 3D loading",
        "scope": "retained-trips-only", "optimality_proven": False,
        "evaluated_alternatives": sum(t["result"]["optimizer"]["evaluated_alternatives"]
                                      for t in routes),
        "search_truncated": any(t["result"]["optimizer"]["search_truncated"] for t in routes),
        "score_labels": [], "observed_selections": [], "distinct_observed_selections": 0,
    }
    base["limitations"] = [*base["fleet"]["limitations"],
                          "Churn, satisfaction, meteo et cout complet restent non qualifies.",
                          "Les expositions SLA conditionnelles ne sont pas des pertes attendues."]
    if customers:
        base["customer_scores"] = customers
    base["decisions"] = decision_records(request, base, evaluations, customers)
    total = deepcopy(routes[0]["emissions"])
    for key in ("total_distance_km", "fuel_l", "emissions_kgco2e"):
        total[key] = (str(sum((Decimal(t["emissions"][key]) for t in routes), Decimal(0)))
                      if all(t["emissions"][key] is not None for t in routes) else None)
    total.update(vehicle_id="declared-fleet", profile=None, selected_count=len(selected_ids),
                 demand_count=len(request.parcels), excluded_count=len(remaining),
                 kgco2e_per_selected_parcel=None,
                 segments=[{**s, "truck_id": t["truck_id"]}
                           for t in routes for s in t["emissions"]["segments"]])
    total["status"] = "estimated" if total["emissions_kgco2e"] is not None else "missing_profile"
    total["reason"] = "Somme des estimations par camion ; inconnues conservees, aucun profil moyen invente."
    auto["route"] = {
        "scope": "separate-truck-trips-not-one-circuit", "source_order": [],
        "distance_m": sum(t["result"]["automatic"]["route"]["distance_m"] for t in routes),
        "duration_seconds": sum(t["result"]["automatic"]["route"]["duration_seconds"] for t in routes),
        "segments": [
            {**segment, "truck_id": t["truck_id"],
             **{key: (t["result"]["automatic"]["source_stop_ids"][str(segment[key])]
                      if segment[key] else 0) for key in ("origin_stop", "destination_stop")}}
            for t in routes for segment in t["result"]["automatic"]["route"]["segments"]],
    }
    payload = {**request.model_dump(mode="json"), "trucks": [t.model_dump() for t in trucks]}
    if customers:
        payload["demo_clients"] = source["demo_clients"]
    return payload, base, total
