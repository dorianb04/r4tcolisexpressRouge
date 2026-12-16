import hashlib
import json
from datetime import timedelta
from decimal import ROUND_DOWN, Decimal

from r4t_network.models import (
    Comparison,
    Evaluation,
    Issue,
    ParcelResult,
    Scenario,
    Study,
    TripResult,
)

VERSION = "network-calculator-2"
ZERO = Decimal(0)


class NotComparable(ValueError):
    pass


def allocate(total: Decimal, masses: dict[str, Decimal]) -> dict[str, Decimal]:
    """Mass allocation is indicative, not marginal; retain the exact trip total."""
    if not masses:
        return {}
    weight = sum(masses.values(), ZERO)
    if weight <= 0 or any(mass <= 0 for mass in masses.values()) or total < 0:
        raise ValueError("Allocation : masses positives et total non négatif requis")
    remaining = total
    result = {}
    keys = sorted(masses)
    for key in keys[:-1]:
        value = (total * masses[key] / weight).quantize(Decimal("0.000001"), rounding=ROUND_DOWN)
        result[key] = value
        remaining -= value
    result[keys[-1]] = remaining
    return result


def evaluate(study: Study, scenario: Scenario) -> Evaluation:
    nodes = {item.id: item for item in study.nodes}
    vehicles = {item.id: item for item in study.vehicles}
    factors = {item.id: item for item in study.factors}
    distances = {(item.origin, item.destination): item for item in study.distances}
    parcels = {item.id: item for item in scenario.demand}
    issues: list[Issue] = []
    results: list[TripResult] = []

    def issue(code, message, level="hard", trip_id=None):
        issues.append(Issue(code=code, message=message, level=level, trip_id=trip_id))

    for parcel in scenario.demand:
        if parcel.origin not in nodes or parcel.destination not in nodes:
            issue("parcel_node", f"{parcel.id} : nœud de demande inconnu")
        if not (
            scenario.horizon.start <= parcel.available_at <= parcel.deadline <= scenario.horizon.end
        ):
            issue("demand_horizon", f"{parcel.id} : disponibilité/échéance hors horizon")

    for trip in scenario.trips:
        vehicle = vehicles.get(trip.vehicle_id)
        unknown = set(trip.parcel_ids) - parcels.keys()
        if unknown:
            issue("parcel_reference", f"{trip.id} : colis inconnus {', '.join(sorted(unknown))}",
                  trip_id=trip.id)
        load = [parcels[key] for key in trip.parcel_ids if key in parcels]
        mass = sum((item.mass_kg for item in load), ZERO)
        volume = sum((item.volume_m3 for item in load), ZERO)
        if not scenario.horizon.start <= trip.departure < trip.arrival <= scenario.horizon.end:
            issue("trip_horizon", f"{trip.id} : trajet hors horizon", trip_id=trip.id)
        for key, instant in ((trip.origin, trip.departure), (trip.destination, trip.arrival)):
            node = nodes.get(key)
            if node is None:
                issue("node_reference", f"{trip.id} : nœud {key} inconnu", trip_id=trip.id)
            elif not node.open_at <= instant <= node.close_at:
                issue("node_hours", f"{trip.id} : {node.label} fermé à cet horaire", trip_id=trip.id)
        factor = None
        normalized = None
        if vehicle is None:
            issue("vehicle_reference", f"{trip.id} : véhicule inconnu", trip_id=trip.id)
        else:
            if not vehicle.available_at <= trip.departure < trip.arrival <= vehicle.unavailable_at:
                issue("vehicle_availability", f"{trip.id} : véhicule indisponible", trip_id=trip.id)
            for value, capacity, unit in (
                (mass, vehicle.capacity_kg, "kg"), (volume, vehicle.capacity_m3, "m³"),
            ):
                if capacity is None:
                    issue("capacity_unknown", f"{trip.id} : capacité {unit} inconnue",
                          "unknown", trip.id)
                elif value > capacity:
                    issue("capacity", f"{trip.id} : charge {value} {unit} > {capacity} {unit}",
                          trip_id=trip.id)
            factor = factors.get(vehicle.factor_id)
        if factor is None or factor.scope != study.carbon_scope:
            issue("factor_missing", f"{trip.id} : facteur compatible absent ; émissions inconnues",
                  "unknown", trip.id)
        else:
            normalized = factor.value / (1000 if factor.unit == "gCO2e/vehicle-km" else 1)
        distance = distances.get((trip.origin, trip.destination))
        if distance is None:
            issue("distance_missing", f"{trip.id} : distance absente ; aucun repli implicite",
                  "unknown", trip.id)
        km = distance.km if distance else None
        emissions = km * normalized if km is not None and normalized is not None else None
        cost = km * vehicle.cost_per_km_eur if km is not None and vehicle else None
        allocations = (
            allocate(emissions, {item.id: item.mass_kg for item in load})
            if emissions is not None and not unknown else {}
        )
        results.append(TripResult(
            id=trip.id, vehicle_id=trip.vehicle_id, origin=trip.origin,
            destination=trip.destination, departure=trip.departure, arrival=trip.arrival,
            parcel_ids=trip.parcel_ids, mass_kg=mass, volume_m3=volume,
            empty=not trip.parcel_ids, km=km, distance_source=distance,
            factor=factor, normalized_factor_kg=normalized,
            emissions_kgco2e=emissions, cost_eur=cost,
            allocated_kgco2e=allocations,
            unallocated_kgco2e=emissions if not allocations else ZERO,
        ))

    for vehicle in study.vehicles:
        plan = sorted(
            (trip for trip in scenario.trips if trip.vehicle_id == vehicle.id),
            key=lambda trip: (trip.departure, trip.id),
        )
        location, available = vehicle.home, vehicle.available_at
        for trip in plan:
            if trip.origin != location:
                issue("vehicle_continuity", f"{trip.id} : repositionnement manquant depuis {location}",
                      trip_id=trip.id)
            if trip.departure < available:
                issue("vehicle_overlap", f"{trip.id} : chevauchement de ressource {vehicle.id}",
                      trip_id=trip.id)
            location, available = trip.destination, trip.arrival
        if plan and location != vehicle.home:
            issue("return_missing", f"{vehicle.id} : retour requis vers {vehicle.home} omis")

    for node in study.nodes:
        touched = {
            parcel_id for trip in scenario.trips
            if node.id in (trip.origin, trip.destination) for parcel_id in trip.parcel_ids
        }
        if touched and node.handling_capacity is None:
            for trip in scenario.trips:
                if trip.parcel_ids and node.id in (trip.origin, trip.destination):
                    issue("handling_unknown",
                          f"{node.id} : capacité de traitement par horizon inconnue",
                          "unknown", trip.id)
        elif node.handling_capacity is not None and len(touched) > node.handling_capacity:
            for trip in scenario.trips:
                if trip.parcel_ids and node.id in (trip.origin, trip.destination):
                    issue("handling_capacity",
                          f"{node.id} : capacité de traitement par horizon dépassée",
                          trip_id=trip.id)

    parcel_results = []
    transfers = 0
    for parcel in scenario.demand:
        plan = sorted(
            (trip for trip in scenario.trips if parcel.id in trip.parcel_ids),
            key=lambda trip: (trip.departure, trip.id),
        )
        location, available = parcel.origin, parcel.available_at
        reasons = [
            item.message for item in issues if item.code in ("parcel_node", "demand_horizon")
            and item.message.startswith(f"{parcel.id} :")
        ]
        prior_vehicle = None
        for trip in plan:
            if location != trip.origin or trip.departure < available:
                reasons.append(f"{trip.id} : continuité, disponibilité ou transfert non respecté")
            if prior_vehicle and prior_vehicle != trip.vehicle_id:
                transfers += 1
                node = nodes.get(trip.origin)
                if node and trip.departure < available + timedelta(minutes=node.transfer_minutes):
                    reasons.append(f"{trip.id} : temps de transfert insuffisant")
            reasons.extend(
                item.message for item in issues if item.level == "hard" and item.trip_id == trip.id
            )
            location, available = trip.destination, trip.arrival
            prior_vehicle = trip.vehicle_id
        if not plan or location != parcel.destination:
            reasons.append("Destination non desservie par un chemin complet")
        if reasons:
            status, delivered = "unserved", None
            issue("parcel_path", f"{parcel.id} : {' ; '.join(dict.fromkeys(reasons))}")
        elif any(
            item.level == "unknown" and item.code in ("capacity_unknown", "handling_unknown")
            and item.trip_id in {trip.id for trip in plan} for item in issues
        ):
            status, delivered = "unknown", None
            reasons.append("Service non évaluable : capacité véhicule ou nœud inconnue")
        elif available > parcel.deadline:
            status, delivered = "late", available
            reasons.append(f"Échéance initiale dépassée : {parcel.deadline.isoformat()}")
            issue("deadline", f"{parcel.id} : livraison après l'échéance initiale")
        else:
            status, delivered = "on_time", available
        parcel_results.append(ParcelResult(
            id=parcel.id, status=status, delivered_at=delivered,
            reasons=list(dict.fromkeys(reasons)),
        ))
    if scenario.handling_count < transfers:
        issue("handling_omitted", "Le coût omet des transferts de colis entre véhicules")
    active = {trip.vehicle_id for trip in scenario.trips}
    fixed_cost = sum(
        (vehicle.fixed_cost_eur for vehicle in study.vehicles if vehicle.id in active), ZERO,
    )
    handling_cost = scenario.handling_count * study.handling_cost_eur
    known_emissions = sum((item.emissions_kgco2e or ZERO for item in results), ZERO)
    emissions = (
        known_emissions if all(item.emissions_kgco2e is not None for item in results) else None
    )
    cost = (
        fixed_cost + handling_cost + sum((item.cost_eur or ZERO for item in results), ZERO)
        if all(item.cost_eur is not None for item in results) else None
    )
    km = (
        sum((item.km or ZERO for item in results), ZERO)
        if all(item.km is not None for item in results) else None
    )
    empty_km = (
        sum((item.km or ZERO for item in results if item.empty), ZERO)
        if all(item.km is not None for item in results if item.empty) else None
    )
    feasibility = (
        "infeasible" if any(item.level == "hard" for item in issues)
        else "conditional" if issues else "feasible"
    )
    on_time = sum(item.status == "on_time" for item in parcel_results)
    late = sum(item.status == "late" for item in parcel_results)
    served = on_time + late
    count = len(parcels)
    return Evaluation(
        id=scenario.id, label=scenario.label, description=scenario.description,
        feasibility=feasibility,
        decision_eligible=(
            feasibility == "feasible" and emissions is not None and cost is not None
            and on_time == count and count > 0
        ),
        issues=issues, parcels=parcel_results, trips=results,
        demand_count=count, served_count=served, on_time_count=on_time, late_count=late,
        unserved_count=sum(item.status == "unserved" for item in parcel_results),
        unknown_count=sum(item.status == "unknown" for item in parcel_results),
        service_percent=Decimal(on_time) * 100 / count if count else None,
        km=km, empty_km=empty_km, emissions_kgco2e=emissions,
        known_emissions_kgco2e=known_emissions,
        intensity_kgco2e_per_served=emissions / served if emissions is not None and served else None,
        cost_eur=cost, handling_count=scenario.handling_count,
        handling_cost_eur=handling_cost, fixed_cost_eur=fixed_cost,
    )


def compare(study: Study) -> Comparison:
    study = Study.model_validate(study.model_dump())
    reference = study.scenarios[0]
    demand = sorted((item.model_dump(mode="json") for item in reference.demand), key=lambda x: x["id"])
    for scenario in study.scenarios[1:]:
        other = sorted((item.model_dump(mode="json") for item in scenario.demand), key=lambda x: x["id"])
        if scenario.horizon != reference.horizon or other != demand:
            raise NotComparable("Demande et horizon doivent être identiques à la référence")
    serialized = json.dumps(study.model_dump(mode="json"), sort_keys=True, ensure_ascii=True)
    input_hash = hashlib.sha256(serialized.encode()).hexdigest()
    revision = hashlib.sha256(f"{VERSION}:{input_hash}".encode()).hexdigest()
    evaluations = [evaluate(study, scenario) for scenario in study.scenarios]
    baseline = evaluations[0]
    compared = []
    for result in evaluations:
        if not baseline.decision_eligible or not result.decision_eligible:
            compared.append(result.model_copy(update={
                "comparison_eligible": False,
                "comparison_reason": (
                    "Non comparable — référence non admissible"
                    if not baseline.decision_eligible
                    else "Non comparable — scénario non admissible"
                ),
                "intensity_kgco2e_per_served": None,
                "emissions_saving_kgco2e": None,
                "emissions_saving_percent": None,
                "intensity_saving_kgco2e": None,
                "cost_saving_eur": None,
            }))
            continue
        saving = (
            baseline.emissions_kgco2e - result.emissions_kgco2e
            if baseline.emissions_kgco2e is not None and result.emissions_kgco2e is not None else None
        )
        intensity_saving = (
            baseline.intensity_kgco2e_per_served - result.intensity_kgco2e_per_served
            if baseline.intensity_kgco2e_per_served is not None
            and result.intensity_kgco2e_per_served is not None else None
        )
        compared.append(result.model_copy(update={
            "comparison_eligible": True,
            "comparison_reason": None,
            "emissions_saving_kgco2e": saving,
            "emissions_saving_percent": (
                saving * 100 / baseline.emissions_kgco2e
                if saving is not None and baseline.emissions_kgco2e else None
            ),
            "intensity_saving_kgco2e": intensity_saving,
            "cost_saving_eur": (
                baseline.cost_eur - result.cost_eur
                if baseline.cost_eur is not None and result.cost_eur is not None else None
            ),
        }))
    return Comparison(
        revision=revision, input_hash=input_hash, calculator_version=VERSION,
        study=study, evaluations=compared,
    )
