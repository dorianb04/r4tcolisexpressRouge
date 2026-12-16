"""Bounded insertion into known proposals, not a claim of live fleet availability."""

from datetime import date
from time import monotonic

from .automatic_planner import NoLoadableCandidate, automatic_plan
from .emissions import calculate_emissions
from .packing import capacity_grams, grams
from .planning_models import ReturnDeclaration


def pickup_points(data: dict, declarations: list[dict]) -> list[dict]:
    automatic = data["result"].get("automatic")
    if not automatic:
        raise ValueError("Une proposition automatique geolocalisee est requise.")
    points = {p["stop"]: p for p in automatic["source_stops"]}
    for saved in declarations:
        body = ReturnDeclaration.model_validate(saved["declaration"])
        if body.pickup_point:
            point = body.pickup_point.model_dump()
            previous = points.get(point["stop"])
            if previous and any(previous[key] != point[key] for key in ("longitude", "latitude")):
                raise ValueError("Un identifiant d'arret ne peut pas deplacer une adresse existante.")
            points[point["stop"]] = point if previous is None else previous
        if body.stop not in points:
            raise ValueError("Coordonnees de collecte absentes : aucune adresse inventee.")
    return list(points.values())


def match_pickup(data, saved_return, declarations, catalog, matrix, profiles, max_detour_m):
    body = ReturnDeclaration.model_validate(saved_return["declaration"])
    needed = {item["id"] for item in data["result"]["automatic"]["returns"]} | {saved_return["id"]}
    points = pickup_points(data, [item for item in declarations if item["id"] in needed])
    declared = {item["id"]: item for item in declarations}
    trips = data["result"].get("fleet", {}).get("routes") or [{
        "request": data["request"], "result": data["result"], "truck_id": None}]
    candidates, reasons = [], []
    deadline = monotonic() + 5
    for trip in trips:
        if monotonic() >= deadline:
            reasons.append("Recherche bornee interrompue ; toutes les tournees ne sont pas evaluees.")
            break
        request, result = trip["request"], trip["result"]
        service_date = date.fromisoformat(request["service_date"])
        if not body.ready_date <= service_date <= body.latest_date:
            reasons.append("Date de tournee hors de la disponibilite declaree pour la collecte.")
            continue
        selected = {p["id"] for p in result["placements"]}
        automatic = result["automatic"]
        parcels = [{**p, "stop": automatic["source_stop_ids"][str(p["stop"])]}
                   for p in request["parcels"] if p["id"] in selected]
        required = {item["id"] for item in automatic["returns"]} | {saved_return["id"]}
        if not required <= declared.keys():
            reasons.append("Declaration d'une collecte archivee indisponible ; revision necessaire.")
            continue
        resources = catalog.model_copy(update={
            "robots": [r for r in catalog.robots if r.id == request["robot_id"]],
            "vehicles": [v for v in catalog.vehicles if v.id == request["vehicle_id"]],
        })
        if not resources.robots or not resources.vehicles:
            reasons.append("Profil de la tournee absent du referentiel courant.")
            continue
        source = {
            **request, "parcels": parcels, "route_stops": points,
            "lot_id": data["result"]["automatic"]["lot_id"],
            "data_source": "archived-proposal-and-explicit-pickup-point",
        }
        try:
            payload, proposed = automatic_plan(
                source, resources, matrix, [declared[i] for i in sorted(required)], profiles,
                request["mode"], deadline=min(deadline, monotonic() + 0.8),
                customer_snapshot=data["result"].get("customer_scores"),
                required_return_ids=required, route_by_distance=True)
        except NoLoadableCandidate:
            reasons.append("Aucune insertion chargeable trouvee dans la recherche bornee.")
            continue
        if {p["id"] for p in proposed["placements"]} != selected:
            reasons.append("Insertion non retenue : elle retirerait des livraisons deja prevues.")
            continue
        baseline_order = automatic["route"].get("source_order") or sorted({p["stop"] for p in parcels})
        baseline = matrix.tour(baseline_order)
        road = proposed["automatic"]["route"]
        delta = road["distance_m"] - baseline["distance_m"]
        detour = max(0, delta)
        if detour > max_detour_m:
            reasons.append(f"Detour mesure de {detour} m superieur au seuil demande de {max_detour_m} m.")
            continue
        carried = sum(grams(p["weight_kg"]) for p in proposed["placements"])
        operations = []
        for stop in road["source_order"]:
            deliveries = [p for p in proposed["placements"]
                          if proposed["automatic"]["source_stop_ids"][str(p["stop"])] == stop]
            collections = [item for item in proposed["automatic"]["returns"]
                           if item["source_stop"] == stop]
            before = carried
            carried -= sum(grams(p["weight_kg"]) for p in deliveries)
            carried += sum(grams(item["weight_kg"]) for item in collections)
            if not 0 <= carried <= capacity_grams(proposed["vehicle"]["payload_kg"]):
                raise ValueError("Charge intermediaire incoherente : insertion non confirmee.")
            operations.append({
                "source_stop": stop, "delivery_ids": [p["id"] for p in deliveries],
                "collection_ids": [item["id"] for item in collections],
                "load_before_kg": before / 1000, "load_after_kg": carried / 1000,
            })
        proposed["pickup_insertion"] = {
            "source_plan_id": data["id"], "source_plan_version": data["version"],
            "return_id": saved_return["id"], "truck_id": trip["truck_id"],
            "max_detour_m": max_detour_m, "detour_m": detour, "delta_distance_m": delta,
            "baseline_distance_m": baseline["distance_m"], "distance_m": road["distance_m"],
            "delta_driving_seconds": road["duration_seconds"] - baseline["duration_seconds"],
            "same_delivery_stop": body.stop in {p["stop"] for p in parcels},
            "operations": operations, "live_availability_confirmed": False,
            "limitations": [
                "Tournees du plan consulte uniquement ; pas de recherche de flotte GPS en temps reel.",
                "Date autorisee verifiee ; horaires client, pauses et disponibilite physique non confirmes.",
                "Nouvelle proposition limitee a cette tournee ; ancien plan et autres tournees inchanges.",
                "Reservation retour integrale et compartiment separe : controle conservateur de capacite.",
            ],
        }
        emissions = calculate_emissions(payload, proposed, profiles[payload["vehicle_id"]])
        candidates.append((detour, road["distance_m"], payload, proposed, emissions))
    if candidates:
        best = min(candidates, key=lambda value: value[:2])
        return {"status": "proposed", "payload": best[2], "result": best[3], "emissions": best[4]}
    next_date = data["request"].get("next_presentation_date")
    alternative = (
        {"date": next_date, "source": "archived-next-presentation-calendar",
         "availability_confirmation_required": True,
         "within_declared_window": body.ready_date <= date.fromisoformat(next_date) <= body.latest_date,
         "detail": "Prochain passage du calendrier connu, pas une disponibilite camion confirmee."}
        if next_date and date.fromisoformat(next_date) > date.fromisoformat(data["request"]["service_date"])
        else None)
    return {"status": "alternative-date-to-confirm" if alternative else "unavailable",
            "alternative": alternative, "reasons": reasons,
            "detail": "Aucune insertion retenue dans les tournees examinees ; aucun depart ni horaire promis."}
