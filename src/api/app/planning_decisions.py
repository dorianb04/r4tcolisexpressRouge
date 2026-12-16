"""Observed business criteria and comparisons, never generated counterfactuals."""

from .models import PlanRequest
from .planner import priority, priority_reason


def protected_group(parcel, request):
    return ((priority(parcel, request), parcel.due, -parcel.reports)
            if request.mode == "sensitive" else (priority(parcel, request), -parcel.reports))


def score_labels(request: PlanRequest, business_values: dict | None = None) -> list[str]:
    groups = sorted({protected_group(p, request) for p in request.parcels
                     if priority(p, request) <= 3})
    labels = [f"Engagements P{group[0]} ({', '.join(map(str, group[1:]))})" for group in groups]
    if business_values:
        return [*labels, "Valeur en jeu simulee (centimes)", "Distance routiere inverse (m)",
                "Profil carbone renseigne", "CO2 inverse", "Duree routiere inverse",
                "Retours mutualises", "Colis servis", "Marge avant SLA (centimes)"]
    return [*labels, *(["Colis servis", "Marge avant SLA (centimes)"]
                      if request.mode == "sensitive" else
                      ["Marge avant SLA (centimes)", "Colis servis"]),
            "Retours mutualises", "Profil carbone renseigne", "CO2 inverse",
            "Duree routiere inverse"]


def business_score(request: PlanRequest, selected: set[str], margin: int,
                   returns: int, carbon: float | None, duration: float,
                   business_values: dict[str, int] | None = None, distance_m: float | None = None) -> tuple:
    groups = sorted({protected_group(p, request) for p in request.parcels
                     if priority(p, request) <= 3})
    protected = tuple(sum(p.id in selected and protected_group(p, request) == group
                          for p in request.parcels) for group in groups)
    if business_values:
        if distance_m is None:
            raise ValueError("Distance routiere requise pour l'objectif valeur.")
        return (*protected, sum(business_values[p.id] for p in request.parcels if p.id in selected),
                -distance_m, carbon is not None, -carbon if carbon is not None else 0,
                -duration, returns, len(selected), margin)
    economics = ((len(selected), margin) if request.mode == "sensitive" else (margin, len(selected)))
    return (*protected, *economics, returns, carbon is not None,
            -carbon if carbon is not None else 0, -duration)


def decision_records(request: PlanRequest, result: dict, evaluations: list[dict],
                     customer_context: dict | None = None) -> list[dict]:
    selected = {p["id"]: p for p in result["placements"]}
    excluded = {p["id"]: p for p in result["excluded"]}
    chosen = {e["round"]: e for e in evaluations if e["chosen"]}
    labels = score_labels(request, customer_context)
    truncated = result["automatic"]["solver"]["search_truncated"]
    records = []
    for parcel in request.parcels:
        client = next((c for c in customer_context["clients"] if parcel.id in c["parcel_ids"]),
                      None) if customer_context else None
        anchor = next((e for e in evaluations if e["chosen"]
                       and parcel.id in e["selected_ids"]), None)
        alternatives = [e for e in evaluations if not e["chosen"] and (
            e["round"] == anchor["round"] and parcel.id not in e["selected_ids"]
            if anchor else parcel.id in e["selected_ids"])]
        comparison = ("Aucune alternative calculee ne permet une comparaison directe pour ce "
                      "colis. Son exclusion ne prouve pas une impossibilite globale.")
        if alternatives:
            alternative = max(alternatives, key=lambda e: tuple(e["score"]))
            winner = chosen[alternative["round"]]
            different = next((i for i, (a, b) in enumerate(zip(
                winner["score"], alternative["score"], strict=True)) if a != b), None)
            if different is None:
                comparison = ("Alternative effectivement calculee a egalite sur les criteres "
                              "metier ; departage deterministe de la recherche bornee.")
            else:
                comparison = (
                    f"Comparaison effectivement calculee a l'etape {alternative['round'] + 1} : "
                    f"{labels[different]} = {winner['score'][different]} pour la proposition "
                    f"retenue, contre {alternative['score'][different]} pour l'alternative. "
                    "Comparaison de chargements complets, pas preuve d'un echange un-pour-un "
                    "ni d'un optimum global.")
        else:
            optimizers = ([t["result"]["optimizer"] for t in result["fleet"]["routes"]]
                          if "fleet" in result else [result.get("optimizer", {})])
            for optimizer in optimizers:
                options = optimizer.get("observed_selections", [])
                winner = next((o for o in options if o["chosen"]), None)
                alternative = next((o for o in options if winner and not o["chosen"]
                                    and (parcel.id in o["selected_ids"])
                                    != (parcel.id in winner["selected_ids"])), None)
                if alternative is None:
                    continue
                index = next((i for i, (a, b) in enumerate(zip(
                    winner["score"], alternative["score"], strict=True)) if a != b), None)
                comparison = ("Deux chargements 3D effectivement calcules etaient a egalite "
                              "sur les criteres : departage deterministe, pas optimum prouve.")
                if index is not None:
                    comparison = (
                        f"Deux chargements 3D effectivement calcules : "
                        f"{optimizer['score_labels'][index]} = {winner['score'][index]} "
                        f"pour le retenu, contre {alternative['score'][index]} pour l'autre. "
                        "Aucun echange individuel ni optimum global n'est prouve.")
                break
        transport = f"{parcel.revenue_cents / 100:.2f} EUR"
        rate = (None if parcel.sla_refund_percent is None else f"{parcel.sla_refund_percent} %")
        records.append({
            "id": parcel.id, "selected": parcel.id in selected,
            "priority": priority(parcel, request),
            **({"truck_id": selected[parcel.id]["truck_id"]}
               if parcel.id in selected and "truck_id" in selected[parcel.id] else {}),
            "facts": [
                {"label": "Priorite metier appliquee", "value": priority_reason(parcel, request)},
                {"label": "Echeance contractuelle fournie", "value": str(parcel.due)},
                {"label": "Date utile declaree", "value": str(parcel.occasion) if parcel.occasion else None},
                {"label": "Reports (anti-oubli)", "value": str(parcel.reports)},
                {"label": "Recette de transport (objectif de marge)", "value": transport},
                {"label": "Valeur en jeu (simulation declaree, pas risque predit)",
                 "value": (f"{customer_context['values_cents'][parcel.id] / 100:.2f} EUR"
                           if customer_context else None)},
                {"label": "Client fictif explicitement rattache",
                 "value": f"{client['id']} / {client['name']}" if client else None},
                {"label": "Taux SLA fourni (exposition conditionnelle, pas risque predit)", "value": rate},
                {"label": "Disponibilite / avarie", "value":
                    f"{'disponible' if parcel.available else 'indisponible'} / "
                    f"{'controle requis' if parcel.damage_hold else 'aucun blocage declare'}"},
                {"label": "Poids / gabarit (contraintes, pas valeur client)", "value":
                    f"{parcel.weight_kg} kg / {parcel.length_cm} x "
                    f"{parcel.width_cm} x {parcel.height_cm} cm"},
                {"label": "Churn / satisfaction predits", "value": None},
                {"label": "Meteo / perturbation politique qualifiees", "value": None},
                {"label": "Cout complet / probabilite d'echec qualifies", "value": None},
            ],
            "reason": (f"Affecte a {selected[parcel.id].get('truck_id', 'la tournee')}."
                       if parcel.id in selected else excluded[parcel.id]["reason"]),
            "comparison": comparison,
            "search_truncated": truncated,
        })
    return records
