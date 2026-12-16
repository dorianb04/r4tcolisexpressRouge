"""Bounded joint search over sourced resources, road order and safe 3D packing."""

from itertools import product
from time import monotonic

from ortools.constraint_solver import pywrapcp, routing_enums_pb2

from mobility.maps import RoadMatrix

from .emissions import VehicleEnergyProfile
from .models import PlanRequest
from .packing import capacity_grams, grams, loading_sequence, orientations, pack
from .planner import plan
from .planning_models import PlanningCatalog, ReturnDeclaration
from .planning_decisions import business_score, decision_records
from .demo_clients import client_context

PLANNING_VERSION = "circular-proposal-v1"


class NoLoadableCandidate(ValueError):
    pass


def solve_order(matrix: RoadMatrix, stops: list[int], *, by_distance: bool = False) -> list[int]:
    visits = [0, *sorted(stops)]
    if not stops or 0 in stops or len(set(visits)) != len(visits):
        raise ValueError("Arrets invalides pour le solveur.")
    source_index = {stop: index for index, stop in enumerate(matrix.stops)}
    if any(stop not in source_index for stop in visits):
        raise ValueError("Arret absent de la matrice routiere.")
    manager = pywrapcp.RoutingIndexManager(len(visits), 1, 0)
    routing = pywrapcp.RoutingModel(manager)

    def cost(origin, destination):
        i = source_index[visits[manager.IndexToNode(origin)]]
        j = source_index[visits[manager.IndexToNode(destination)]]
        return matrix.distance_m[i][j] if by_distance else matrix.duration_s[i][j]

    callback = routing.RegisterTransitCallback(cost)
    routing.SetArcCostEvaluatorOfAllVehicles(callback)
    parameters = pywrapcp.DefaultRoutingSearchParameters()
    parameters.first_solution_strategy = routing_enums_pb2.FirstSolutionStrategy.PATH_CHEAPEST_ARC
    parameters.local_search_metaheuristic = routing_enums_pb2.LocalSearchMetaheuristic.GREEDY_DESCENT
    parameters.time_limit.FromMilliseconds(250)
    solution = routing.SolveWithParameters(parameters)
    if solution is None:
        raise ValueError("Le solveur n'a pas trouve de circuit dans son budget de calcul.")
    index, result = routing.Start(0), []
    while not routing.IsEnd(index):
        node = visits[manager.IndexToNode(index)]
        if node:
            result.append(node)
        index = solution.Value(routing.NextVar(index))
    return result


def _request(source: dict, mode: str, robot_id: str,
             vehicle_id: str, order: list[int]) -> PlanRequest:
    ranks = {stop: index for index, stop in enumerate(order, 1)}
    return PlanRequest(
        depot_id=source.get("depot_id", "DEPOT-SIM"), robot_id=robot_id,
        vehicle_id=vehicle_id, mode=mode, service_date=source["service_date"],
        next_presentation_date=source["next_presentation_date"],
        planning_source=source["planning_source"],
        parcels=[{**parcel, "stop": ranks[parcel["stop"]]} for parcel in source["parcels"]],
        route_stops=[{**stop, "stop": 0 if stop["stop"] == 0 else ranks[stop["stop"]]}
                     for stop in source["route_stops"] if stop["stop"] == 0
                     or stop["stop"] in ranks],
    )


def _return_bay(returns: list[dict], ranks: dict[int, int], vehicle: dict):
    if not returns:
        return vehicle, None, []
    remaining_g = capacity_grams(vehicle["payload_kg"]) - sum(
        grams(item["body"].weight_kg) for item in returns)
    if remaining_g <= 0:
        return None
    # Reverse delivery ranks make early pickups go deep, later pickups near the door.
    parcels = [item["body"].parcel(item["id"], len(ranks) + 1 - ranks[item["body"].stop])
               for item in sorted(returns, key=lambda item: (ranks[item["body"].stop], item["id"]))]
    widths = sorted({width for parcel in parcels for _, width, _ in orientations(parcel)})
    widths = sorted({*widths, *(
        sum(min(width for _, width, _ in orientations(parcel)) for parcel in parcels[:i])
        for i in range(1, len(parcels) + 1))})
    for width in widths:
        if width >= vehicle["width_cm"]:
            continue
        compartment = {**vehicle, "width_cm": width}
        boxes, excluded = pack(parcels, compartment, compact=True, stacking=False)
        sequence = loading_sequence(boxes)
        pickup_rank = {parcel.id: len(ranks) + 1 - parcel.stop for parcel in parcels}
        if (excluded or sequence is None
                or [pickup_rank[item] for item in sequence] != sorted(pickup_rank.values())):
            continue
        usable = {**vehicle, "width_cm": vehicle["width_cm"] - width,
                  "payload_kg": remaining_g / 1000}
        bay = {"x": 0, "y": usable["width_cm"], "z": 0,
               "length": vehicle["length_cm"], "width": width, "height": vehicle["height_cm"],
               "reserved_weight_kg": sum(grams(p.weight_kg) for p in parcels) / 1000,
               "method": "separate-side-bay/conservative-full-return-payload"}
        placements = [{**box.serialize(4), "y": box.y + bay["y"]} for box in boxes]
        return usable, bay, placements
    return None


def automatic_plan(
    source: dict, catalog: PlanningCatalog, matrix: RoadMatrix,
    declarations: list[dict], profiles: dict[str, VehicleEnergyProfile | None],
    mode: str | None = None,
    *, deadline: float | None = None, refine: bool = True,
    customer_snapshot: dict | None = None,
    required_return_ids: set[str] | None = None,
    route_by_distance: bool = False,
) -> tuple[dict, dict]:
    mode = mode or catalog.default_mode
    customers = customer_snapshot if customer_snapshot is not None else client_context(source)
    business_values = customers["values_cents"] if customers else None
    required_return_ids = required_return_ids or set()
    source_stops = {parcel["stop"] for parcel in source["parcels"]}
    robots = [robot.model_dump() for robot in catalog.robots]
    deadline = deadline if deadline is not None else monotonic() + 5
    eligible_returns, invalid_returns = [], []
    service_date = PlanRequest(
        **{key: source[key] for key in ("service_date", "parcels", "next_presentation_date")},
        robot_id=robots[0]["id"], vehicle_id=catalog.vehicles[0].id, mode=mode,
    ).service_date
    for item in declarations:
        body = ReturnDeclaration.model_validate(item["declaration"])
        if body.lot_id != source["lot_id"]:
            raise ValueError("Retour rattache a un autre lot.")
        if not body.ready_date <= service_date <= body.latest_date:
            invalid_returns.append({"id": item["id"], "reference": body.reference,
                                    "reason": "Date de service hors periode autorisee."})
        else:
            eligible_returns.append({**item, "body": body})
    eligible_returns.sort(key=lambda item: (item["body"].latest_date, item["id"]))
    if len(eligible_returns) > 8:
        raise ValueError("Au plus huit retours eligibles par proposition ; scinder le lot.")
    required_returns = [item for item in eligible_returns if item["id"] in required_return_ids]
    if {item["id"] for item in required_returns} != required_return_ids:
        raise ValueError("Collecte demandee absente ou hors de sa periode autorisee.")
    source_stops.update(item["body"].stop for item in required_returns)
    initial_order = solve_order(matrix, sorted(source_stops),
                                by_distance=bool(business_values) or route_by_distance)
    candidates = []
    resource_pairs = list(product(robots, catalog.vehicles))
    per_candidate_seconds = min(0.9, 4 / len(resource_pairs),
                                max(0, deadline - monotonic()) * 0.8 / len(resource_pairs))

    def evaluate(robot: dict, vehicle: dict, order: list[int], returns: list[dict]):
        if monotonic() >= deadline:
            return None
        if any(item["body"].weight_kg > robot["max_kg"]
               or max(item["body"].length_cm, item["body"].width_cm,
                      item["body"].height_cm) > robot["max_side_cm"]
               or item["body"].fragile and not robot["fragile"] for item in returns):
            return None
        ranks = {stop: index for index, stop in enumerate(order, 1)}
        compartment = _return_bay(returns, ranks, vehicle)
        if compartment is None:
            return None
        usable, bay, return_placements = compartment
        request = _request(source, mode, robot["id"], vehicle["id"], order)
        result = plan(request, robots=robots, vehicles=[usable],
                      objective="automatic",
                      business_values=business_values,
                      deadline=min(deadline, monotonic() + per_candidate_seconds))
        included_ranks = {placement["stop"] for placement in result["placements"]}
        if (not included_ranks or not result["load_order"] or not result["unload_order"]
                or any(item["id"] not in required_return_ids
                       and ranks[item["body"].stop] not in included_ranks for item in returns)):
            return None
        return_stops = {item["body"].stop for item in returns}
        source_order = [stop for stop in order if ranks[stop] in included_ranks or stop in return_stops]
        road = matrix.tour(source_order)
        road["source_order"] = source_order
        for segment in road["segments"]:
            for key in ("origin_stop", "destination_stop"):
                segment[key] = ranks[segment[key]] if segment[key] else 0
        profile = profiles.get(vehicle["id"])
        carbon = (road["distance_m"] * float(profile.consumption_l_per_100km)
                  * float(profile.factor_kgco2e_per_l) / 100_000 if profile else None)
        selected_ids = {placement["id"] for placement in result["placements"]}
        metrics = result["metrics"]
        score = business_score(request, selected_ids, metrics["margin_cents"],
                               len(returns), carbon, road["duration_seconds"], business_values,
                               road["distance_m"])
        value = {"request": request, "result": result, "vehicle": vehicle,
                 "score": score, "returns": returns, "bay": bay,
                 "return_placements": return_placements, "road": road, "ranks": ranks,
                 "carbon": carbon}
        candidates.append(value)
        return value

    baselines = []
    evaluated_pairs = 0
    for robot, vehicle_model in resource_pairs:
        if monotonic() >= deadline:
            break
        evaluated_pairs += 1
        vehicle = vehicle_model.model_dump()
        current = evaluate(robot, vehicle, initial_order, required_returns)
        if current is not None:
            baselines.append(current)
    # Compare every profile before spending the remaining budget on refinements.
    for current in sorted(baselines, key=lambda value: value["score"], reverse=True) if refine else []:
        robot = current["result"]["robot"]
        vehicle = current["vehicle"]
        # One road-order refinement, then repack ALL orders; never reorder a loaded plan.
        retained = current["road"]["source_order"]
        refined = solve_order(matrix, retained, by_distance=bool(business_values) or route_by_distance)
        refined += [stop for stop in initial_order if stop not in refined]
        if refined != initial_order:
            alternative = evaluate(robot, vehicle, refined, current["returns"])
            if alternative and alternative["score"] > current["score"]:
                current = alternative
        accepted = current["returns"]
        for item in eligible_returns:
            body = item["body"]
            if (item["id"] in {value["id"] for value in accepted}
                    or body.stop not in current["road"]["source_order"] or body.weight_kg > robot["max_kg"]
                    or max(body.length_cm, body.width_cm, body.height_cm) > robot["max_side_cm"]
                    or body.fragile and not robot["fragile"]):
                continue
            order = sorted(current["ranks"], key=current["ranks"].get)
            alternative = evaluate(robot, vehicle, order, [*accepted, item])
            if alternative and alternative["score"] > current["score"]:
                current = alternative
                accepted = current["returns"]
    if not candidates:
        raise NoLoadableCandidate("Aucune combinaison chargeable trouvee dans le budget de calcul.")
    best = max(candidates, key=lambda item: item["score"])
    result, vehicle = best["result"], best["vehicle"]
    result["vehicle"] = vehicle
    metrics = result["metrics"]
    metrics["floor_percent"] = round(sum(
        placement["length"] * placement["width"] for placement in result["placements"]
        if placement["z"] == 0) / (vehicle["length_cm"] * vehicle["width_cm"]) * 100, 1)
    metrics["vehicle_volume_m3"] = (
        vehicle["length_cm"] * vehicle["width_cm"] * vehicle["height_cm"] / 1_000_000)
    metrics["volume_percent"] = round(
        metrics["loaded_volume_m3"] / metrics["vehicle_volume_m3"] * 100, 1)
    chosen_returns = {item["id"] for item in best["returns"]}
    excluded_returns = [*invalid_returns, *[
        {"id": item["id"], "reference": item["body"].reference,
         "reason": "Non retenu : date, arret livre, robot, compartiment, capacite ou priorites."}
        for item in eligible_returns if item["id"] not in chosen_returns
    ]]
    result["automatic"] = {
        "version": PLANNING_VERSION, "catalog_version": catalog.version,
        "lot_id": source["lot_id"], "data_source": source["data_source"],
        "source_stops": source["route_stops"],
        "source_stop_ids": {str(rank): stop for stop, rank in best["ranks"].items()},
        "route": best["road"], "return_bay": best["bay"],
        "return_placements": best["return_placements"],
        "returns": [
            {"id": item["id"], "reference": item["body"].reference,
             "stop": best["ranks"][item["body"].stop], "source_stop": item["body"].stop,
             "weight_kg": item["body"].weight_kg,
             "status": "proposed-shared-collection", "appointment_confirmed": False}
            for item in best["returns"]],
        "excluded_returns": excluded_returns,
        "objective": ("Promesses > colis livres > marge indicative > retours mutualises > CO2 > trajet"
                      if mode == "sensitive" else
                      "Promesses > marge indicative > colis livres > retours mutualises > CO2 > trajet"),
        "solver": {"name": "OR-Tools Routing", "optimality_proven": False,
                   "route_search_ms": 250, "packing_budget_seconds": 5,
                   "evaluated_candidates": len(candidates),
                   "evaluated_resource_pairs": evaluated_pairs,
                   "total_resource_pairs": len(resource_pairs),
                   "search_truncated": (monotonic() >= deadline
                                        or evaluated_pairs != len(resource_pairs)
                                        or any(item["result"]["optimizer"]["search_truncated"]
                                               for item in candidates)),
                   "scope": "one-trip/resource-profiles/bounded-route-and-3D-search"},
        "alternatives": [
            {"robot_id": item["request"].robot_id, "vehicle_id": item["vehicle"]["id"],
             "selected_ids": [p["id"] for p in item["result"]["placements"]],
             "score": list(item["score"]),
             "selected": item["result"]["metrics"]["selected"],
             "margin_cents": item["result"]["metrics"]["margin_cents"],
             "returns": len(item["returns"]), "distance_m": item["road"]["distance_m"]}
            for item in candidates],
        "data_readiness": {
            "fleet": "simulation-profiles-not-physical-availability",
            "operating_cost": "fixed-simulation-reference-not-full-cost",
            "weather": "not-connected", "political_disruptions": "not-connected",
            "customer_churn": "not-trained", "customer_satisfaction": "not-linked",
            "return_appointments": "no-hourly-slot-without-service-times-and-client-availability",
        },
    }
    result["limitations"] = [
        "Trajet camion generique : gabarits routiers exterieurs, essieux et arrimage non certifies."
        if limitation == "Pas de calcul routier, d'essieux, d'arrimage ou de trajectoire du bras."
        else limitation for limitation in result["limitations"]]
    result["limitations"] += [
        "Profils alternatifs pour une seule tournee, pas une affectation globale des 22 camions reels.",
        "Matrice routiere en trafic historique, sans prevision meteo ni blocage politique invente.",
        ("Collecte demandee integree a l'ordre routier et au compartiment separe reserve."
         if required_return_ids else
         "Retours optionnels proposes aux arrets deja livres, dans un compartiment separe reserve."),
        "Charge retour entiere reservee des le depart : conservateur, pas une preuve d'optimum.",
        "Aucun creneau horaire, gratuite contractuelle, collecte ou reduction de CO2 n'est garanti.",
        "Churn, satisfaction, cout complet et effets causaux inconnus restent non chiffres.",
    ]
    if customers:
        result["customer_scores"] = customers
        result["automatic"]["objective"] = (
            "Engagements obligatoires > valeur en jeu simulee > kilometres > CO2 > duree "
            "> retours > nombre > marge")
    result["automatic"]["objective_policy"] = "value-first-v1" if customers else "seasonal-v1"
    result["decisions"] = decision_records(best["request"], result, [
        {"round": 0, "chosen": item is best, "score": item["score"],
         "selected_ids": [p["id"] for p in item["result"]["placements"]]}
        for item in candidates
    ], customers)
    payload = best["request"].model_dump(mode="json")
    if customers and customer_snapshot is None:
        payload["demo_clients"] = source["demo_clients"]
    return payload, result
