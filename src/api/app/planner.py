from time import monotonic
from typing import Literal

from .models import PACKING_VERSION, POLICY_VERSION, ROBOTS, VEHICLES, Parcel, PlanRequest
from .packing import Box, capacity_grams, grams, loading_sequence, pack, unloading_sequence, volume
from .sla import exposure


def catalog_item(items: list[dict], identifier: str) -> dict:
    for item in items:
        if item["id"] == identifier:
            return item
    raise ValueError("Profil robot ou vehicule inconnu.")


def priority(parcel: Parcel, request: PlanRequest) -> int:
    next_date = request.next_presentation_date
    if parcel.due <= request.service_date or (next_date and parcel.due < next_date):
        return 1
    if parcel.occasion and (parcel.occasion <= request.service_date
                           or (next_date and parcel.occasion < next_date)):
        return 2
    return 3 if parcel.reports else 4


def priority_reason(parcel: Parcel, request: PlanRequest) -> str:
    level = priority(parcel, request)
    if level == 1:
        return ("Promesse deja echue ou a tenir a ce depart" if parcel.due <= request.service_date
                else f"Dernier depart utile : echeance {parcel.due}, prochaine presentation "
                     f"possible {request.next_presentation_date}")
    if level == 2:
        return f"Date utile declaree menacee : {parcel.occasion}"
    if level == 3:
        return f"Anti-oubli : {parcel.reports} report(s)"
    return "Flux courant : arbitrage selon la periode"


def plan(request: PlanRequest, *, robots: list[dict] | None = None,
         vehicles: list[dict] | None = None, deadline: float | None = None,
         objective: Literal["manual", "automatic"] = "manual",
         business_values: dict[str, int] | None = None) -> dict:
    robot = catalog_item(ROBOTS if robots is None else robots, request.robot_id)
    vehicle = catalog_item(VEHICLES if vehicles is None else vehicles, request.vehicle_id)

    def rank(p: Parcel):
        # A deterministic heuristic, not a proof of global optimality.
        if objective == "automatic" and business_values:
            service = (((priority(p, request), p.due, -p.reports)
                        if request.mode == "sensitive" else (priority(p, request), -p.reports))
                       if priority(p, request) <= 3 else (4,))
            return (*service, -business_values[p.id], -p.revenue_cents, p.stop, p.id)
        service = (priority(p, request), p.due, -p.reports)
        economics = (-p.revenue_cents, p.stop, p.id)
        return (*service, *economics) if request.mode == "sensitive" else (
            priority(p, request), -p.reports, *economics, p.due)

    eligible, excluded = [], []
    for parcel in sorted(request.parcels, key=rank):
        reason = None
        if not parcel.available:
            reason = "Colis non disponible physiquement"
        elif parcel.damage_hold:
            reason = "Controle d'avarie requis"
        elif parcel.weight_kg > robot["max_kg"]:
            reason = "Charge du robot depassee"
        elif max(parcel.length_cm, parcel.width_cm, parcel.height_cm) > robot["max_side_cm"]:
            reason = "Gabarit du robot depasse"
        elif parcel.fragile and not robot["fragile"]:
            reason = "Prehenseur non adapte aux fragiles"
        if reason:
            excluded.append({"id": parcel.id, "reason": reason,
                             "priority": priority(parcel, request),
                             "priority_reason": priority_reason(parcel, request),
                             "arbitration": parcel.reports >= 2})
        else:
            eligible.append(parcel)

    # Compare complete 3D alternatives, not only the first plausible packing.
    # Protected groups are lexicographic: volume cannot buy away a promise.
    def service_group(p: Parcel) -> tuple:
        return ((priority(p, request), p.due, -p.reports)
                if request.mode == "sensitive" else (priority(p, request), -p.reports))

    groups = sorted({service_group(p)
                     for p in eligible if priority(p, request) <= 3})

    def score(boxes: list[Box]) -> tuple:
        selected = [b.parcel for b in boxes]
        protected = tuple(sum(service_group(p) == group
                              for p in selected) for group in groups)
        count = len(selected)
        total_volume = sum(volume(p) for p in selected)
        revenue = sum(p.revenue_cents for p in selected)
        if objective == "automatic":
            economics = ((sum(business_values[p.id] for p in selected), count, revenue)
                         if business_values else (count, revenue) if request.mode == "sensitive"
                         else (revenue, count))
        else:
            economics = ((count, total_volume, revenue) if request.mode == "sensitive"
                         else (revenue, total_volume, count))
        return (*protected, *economics,
                -sum(b.length * b.width for b in boxes if b.z == 0))

    orders = [
        eligible,
        sorted(eligible, key=lambda p: (-volume(p), rank(p))),
        sorted(eligible, key=lambda p: (volume(p), rank(p))),
        sorted(eligible, key=lambda p: (-p.length_cm * p.width_cm, rank(p))),
    ]
    if objective == "automatic" and business_values:
        orders.append(sorted(eligible, key=lambda p: (-business_values[p.id] / volume(p), rank(p))))
    orders += [sorted(order, key=lambda p: -p.stop) for order in orders]
    baseline, unplaced = pack(eligible, vehicle, compact=False, stacking=False)
    observed = {}
    if (objective == "automatic" and loading_sequence(baseline) is not None
            and unloading_sequence(baseline) is not None):
        observed[tuple(sorted(b.parcel.id for b in baseline))] = score(baseline)
    chosen_boxes = baseline
    load_order = loading_sequence(chosen_boxes)
    evaluated = 0
    for order in orders:
        for compact in (True, False):
            for door_first in (False, True):
                if deadline is not None and monotonic() >= deadline:
                    continue
                boxes, remaining = pack(order, vehicle, compact=compact, door_first=door_first)
                evaluated += 1
                sequence = loading_sequence(boxes)
                unload = unloading_sequence(boxes) if sequence is not None else None
                if sequence is None or unload is None:
                    continue
                candidate_score = score(boxes)
                if objective == "automatic":
                    ids = tuple(sorted(b.parcel.id for b in boxes))
                    observed[ids] = max(candidate_score, observed.get(ids, candidate_score))
                if load_order is None or candidate_score > score(chosen_boxes):
                    chosen_boxes, unplaced, load_order = boxes, remaining, sequence

    total_weight_g = sum(grams(b.parcel.weight_kg) for b in chosen_boxes)
    for parcel in unplaced:
        reason = ("Charge utile du vehicule depassee"
                  if total_weight_g + grams(parcel.weight_kg) > capacity_grams(vehicle["payload_kg"])
                  else "Aucun placement 3D admissible trouve : dimensions, support, "
                       "charge d'empilage ou accessibilite aux arrets")
        excluded.append({"id": parcel.id, "reason": reason,
                         "priority": priority(parcel, request),
                         "priority_reason": priority_reason(parcel, request),
                         "arbitration": parcel.reports >= 2})
    chosen = [{**b.serialize(priority(b.parcel, request)),
               "priority_reason": priority_reason(b.parcel, request)} for b in chosen_boxes]
    selected_ids = {b["id"] for b in chosen}
    reference = vehicle["reference_cost_cents"]
    extra = request.additional_cost_cents
    ratio = extra * 100 / reference
    blockers = []
    if any(p["priority"] <= 2 or p["arbitration"] for p in excluded):
        blockers.append("Engagement menace ou reports repetes : arbitrage requis")
    if request.next_presentation_date is None:
        blockers.append("Prochaine presentation inconnue : planning de tournee requis avant validation")
    if not chosen:
        blockers.append("Aucun colis chargeable")
    if load_order is None:
        blockers.append("Sequence de chargement incompatible : arbitrage requis")
    unload_order = unloading_sequence(chosen_boxes)
    if unload_order is None:
        blockers.append("Dechargement inaccessible dans l'ordre des arrets")
    selected = [p for p in request.parcels if p.id in selected_ids]
    loaded_volume = sum(volume(p) for p in selected)
    vehicle_volume = vehicle["length_cm"] * vehicle["width_cm"] * vehicle["height_cm"]
    objective_description = ("Priorites > nombre de colis > volume > marge"
                             if request.mode == "sensitive"
                             else "Priorites > marge > volume > nombre")
    if objective == "automatic":
        objective_description = ("Engagements obligatoires > valeur en jeu simulee"
                                 if business_values else "Priorites > nombre de colis > marge"
                                 if request.mode == "sensitive"
                                 else "Priorites > marge > nombre")
    return {
        "policy_version": POLICY_VERSION, "packing_version": PACKING_VERSION, "simulation": True,
        "robot": robot, "vehicle": vehicle,
        "placements": chosen, "excluded": excluded, "load_order": load_order or [],
        "unload_order": unload_order or [],
        "rule_checks": [
            {
                "id": "promises", "title": "1. Proteger les promesses",
                "status": ("pending" if request.next_presentation_date is None else
                           "blocked" if any(p["priority"] <= 2 or p["arbitration"]
                                            for p in excluded) else "passed"),
                "detail": ("Prochaine presentation manquante dans le planning fourni."
                           if request.next_presentation_date is None else
                           f"Prochaine presentation du planning : {request.next_presentation_date}. "
                           "P1/P2 et deux reports non retenus bloquent la validation."),
                "parcel_ids": [p["id"] for p in chosen if p["priority"] <= 2],
            },
            {
                "id": "accessibility", "title": "2. Livrer dans l'ordre des arrets",
                "status": "passed" if unload_order is not None and chosen else "blocked",
                "detail": "Extraction droite par l'arriere ; colis superieurs retires avant "
                          "leurs supports. Aucun deplacement des colis d'un arret ulterieur.",
                "parcel_ids": unload_order or [],
            },
        ],
        "blockers": blockers,
        "sla": exposure(request, selected_ids, {p.id for p in eligible}),
        "optimizer": {
            "method": f"3D extreme points / {len(orders) * 4} alternatives + floor baseline / stop accessibility",
            "optimality_proven": False,
            "evaluated_alternatives": evaluated,
            "search_truncated": evaluated < len(orders) * 4,
            "objective": objective_description,
            **({"score_labels": [
                *[f"Engagements du groupe {group}" for group in groups],
                *(["Valeur en jeu simulee (centimes)", "Colis servis", "Recette de transport (centimes)"]
                  if business_values else ["Colis servis", "Recette de transport (centimes)"]
                  if request.mode == "sensitive"
                  else ["Recette de transport (centimes)",
                        "Colis servis"]),
                "Surface au sol inverse"],
                "observed_selections": [
                    {"selected_ids": list(ids), "score": list(value),
                     "chosen": set(ids) == selected_ids}
                    for ids, value in sorted(observed.items(), key=lambda item: item[1], reverse=True)[:8]],
                "distinct_observed_selections": len(observed)}
               if objective == "automatic" else {}),
        },
        "metrics": {
            "selected": len(chosen), "excluded": len(excluded),
            "weight_kg": total_weight_g / 1000,
            "floor_percent": round(sum(b["length"] * b["width"] for b in chosen if b["z"] == 0)
                                   / (vehicle["length_cm"] * vehicle["width_cm"]) * 100, 1),
            "volume_percent": round(loaded_volume / vehicle_volume * 100, 1),
            "loaded_volume_m3": loaded_volume / 1_000_000,
            "vehicle_volume_m3": vehicle_volume / 1_000_000,
            "stacked": sum(b["z"] > 0 for b in chosen),
            "max_height_cm": max((b["z"] + b["height"] for b in chosen), default=0),
            "floor_only_selected": len(baseline),
            "reference_cents": reference, "extra_cents": extra,
            "cost_cents": reference + extra,
            "margin_cents": sum(p.revenue_cents for p in selected)
                            - reference - extra,
            "revenue_cents": sum(p.revenue_cents for p in selected),
            "extra_percent": round(ratio, 2),
        },
        "limitations": [
            "Donnees, couts et arrets fictifs ; aucun ordre physique n'est envoye.",
            "Cout de reference forfaitaire fictif, incluant les arrets ; pas de devis routier.",
            "Placement 3D avec support integral et charge cumulee conservative ; aucune certification physique.",
            "Empilage interdit sans capacite declaree et sur les colis fragiles ; basculement sur autorisation.",
            "Heuristique multi-departs : volume optimise sous priorites, sans preuve d'optimum global.",
            "Pas de calcul routier, d'essieux, d'arrimage ou de trajectoire du bras.",
            "Accessibilite conservative selon les arrets fournis : extraction droite par "
            "l'arriere, sans certification de porte ni trajectoire robot.",
            "Reservations et budget depot/jour partages entre simulations ; aucune depense reelle.",
            "Prochaine presentation issue du planning fourni, non choisie par le robot ; "
            "la faisabilite routiere et les calendriers contractuels restent a verifier.",
            "SLA : exposition conditionnelle du lot, pas une indemnite due ni une perte attendue.",
            "SLA base sur les dates du planning ; date absente ou colis inadmissible : "
            "montant exact inconnu, plafond prudent distinct, sans report arbitraire J+2.",
            "Estimation sous reserve d'absence d'exclusion et de reclamation recevable ; taux manquant non chiffre.",
            "Marge affichee avant risque SLA ; la perte potentielle ne vaut pas un cout attendu dans l'objectif.",
            "Politique brouillon : seuils soumis a validation metier.",
        ],
    }


def compare_plan(request: PlanRequest, *, robots: list[dict] | None = None,
                 vehicles: list[dict] | None = None) -> dict:
    """Persist the chosen plan and comparable counterfactuals for the SAME lot."""
    result = plan(request, robots=robots, vehicles=vehicles)
    other_mode = "normal" if request.mode == "sensitive" else "sensitive"
    other = plan(request.model_copy(update={"mode": other_mode}), robots=robots, vehicles=vehicles)
    alternatives = {request.mode: result, other_mode: other}
    selections = {mode: {p["id"] for p in value["placements"]}
                  for mode, value in alternatives.items()}
    comparison = {}
    for mode, value in alternatives.items():
        comparison[mode] = {
            "metrics": value["metrics"],
            "sla": {key: value["sla"][key] for key in
                    ("potential_loss_cents", "known_loss_cents", "unpriced", "at_risk",
                     "unknown_delivery", "scenario_ceiling_cents")},
            "blockers": value["blockers"],
            "exclusive_ids": sorted(selections[mode] - selections[
                "normal" if mode == "sensitive" else "sensitive"]),
        }
    comparison["shared_count"] = len(selections["normal"] & selections["sensitive"])
    comparison["same_selection"] = selections["normal"] == selections["sensitive"]
    result["comparison"] = comparison
    return result
