"""Deterministic fuel estimates for the existing loading simulation, not a GHG inventory."""

from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal
from itertools import pairwise
from math import asin, cos, radians, sin, sqrt
from typing import Annotated, Literal

from pydantic import Field

from .models import Identifier, Model

PositiveDecimal = Annotated[Decimal, Field(gt=0, allow_inf_nan=False, max_digits=12, decimal_places=4)]
CALCULATION_VERSION = "loading-fuel-v1"
ROAD_UPLIFT = Decimal("1.25")
FACTOR_SOURCE = "https://base-empreinte.ademe.fr/"


class VehicleEnergyProfile(Model):
    vehicle_id: Identifier
    version: Annotated[str, Field(min_length=1, max_length=64)]
    fuel: Literal["diesel-b7"]
    consumption_l_per_100km: Annotated[PositiveDecimal, Field(le=100)]
    factor_kgco2e_per_l: Annotated[PositiveDecimal, Field(le=10)]
    scope: Literal["fuel-upstream-and-combustion"]
    geography: Literal["France"]
    assumption_status: Literal["simulation-assumption"]
    consumption_source: Annotated[str, Field(min_length=1, max_length=400)]
    factor_source: Annotated[str, Field(min_length=1, max_length=400)]
    source_url: Literal["https://base-empreinte.ademe.fr/"]


class EmissionsRequest(Model):
    version: Annotated[int, Field(ge=0)]
    total_distance_km: Annotated[
        Decimal, Field(gt=0, le=10000, max_digits=9, decimal_places=3, allow_inf_nan=False)
    ] | None = None


def default_energy_profiles() -> list[VehicleEnergyProfile]:
    # These are explicit generic assumptions, not measurements or manufacturer data.
    return [
        VehicleEnergyProfile(
            vehicle_id=identifier, version="diesel-assumptions-2026-12-v1",
            fuel="diesel-b7", consumption_l_per_100km=consumption,
            factor_kgco2e_per_l=Decimal("3.10"),
            scope="fuel-upstream-and-combustion", geography="France",
            assumption_status="simulation-assumption",
            consumption_source=(
                f"Hypothese de simulation : {consumption} L/100 km en moyenne, "
                "non mesuree et non specifique a un constructeur."
            ),
            factor_source=(
                "Hypothese indicative gazole B7 : 3,10 kgCO2e/L, amont et combustion "
                "inclus. A confirmer avec un facteur Base Empreinte applicable "
                "avant tout usage reel ; pas un facteur certifie par cette application."
            ),
            source_url=FACTOR_SOURCE,
        )
        for identifier, consumption in (
            ("van-demo", Decimal(10)), ("compact-demo", Decimal(7)),
        )
    ]


def _rounded(value: Decimal, places: str = "0.001") -> str:
    return str(value.quantize(Decimal(places), rounding=ROUND_HALF_UP))


def _geographic_km(origin: dict, destination: dict) -> Decimal:
    lat1, lat2 = radians(origin["latitude"]), radians(destination["latitude"])
    delta_lat = lat2 - lat1
    delta_lon = radians(destination["longitude"] - origin["longitude"])
    haversine = sin(delta_lat / 2) ** 2 + cos(lat1) * cos(lat2) * sin(delta_lon / 2) ** 2
    return Decimal(str(6371.0088 * 2 * asin(sqrt(min(1, max(0, haversine))))))


def calculate_emissions(
    request: dict, result: dict, profile: VehicleEnergyProfile | None,
    total_distance_km: Decimal | None = None,
) -> dict:
    selected = result["placements"]
    selected_count = len(selected)
    base = {
        "calculation_version": CALCULATION_VERSION,
        "calculated_at": datetime.now(UTC).isoformat(),
        "simulation": True,
        "vehicle_id": request["vehicle_id"],
        "profile": profile.model_dump(mode="json") if profile else None,
        "selected_count": selected_count,
        "demand_count": len(request["parcels"]),
        "excluded_count": len(request["parcels"]) - selected_count,
        "round_trip": True,
        "total_distance_km": None, "empty_return_km": None,
        "fuel_l": None, "emissions_kgco2e": None, "kgco2e_per_selected_parcel": None,
        "distance_method": None, "distance_uplift": None,
        "segments": [],
        "limitations": [
            "Estimation de CO2 equivalent, pas de consommation mesuree ni bilan certifie.",
            ("Carburant : amont et combustion inclus une seule fois ; fabrication du vehicule, "
             "entrepot, emballages et energie du robot exclus."),
            ("Consommation moyenne constante, y compris au retour vide ; aucun ajustement "
             "invente pour la charge, le conducteur, le trafic ou la meteo."),
            "Ralenti, refrigeration et detours imprevus non modelises.",
            ("Seulement les colis retenus ; les colis exclus restent visibles, "
             "leurs futurs trajets ne sont pas comptes. Aucun gain a service equivalent deduit."),
        ],
    }

    def incomplete(status: str, reason: str) -> dict:
        return {**base, "status": status, "reason": reason}

    if not selected_count:
        return incomplete("unavailable", "Aucun colis retenu : aucune tournee de livraison a estimer.")
    if profile is None:
        return incomplete(
            "missing_profile",
            "Profil energetique du vehicule absent. Faire renseigner la base par le responsable ; "
            "aucun facteur ou consommation de remplacement.",
        )
    if profile.vehicle_id != request["vehicle_id"]:
        raise ValueError("Le profil energetique ne correspond pas au vehicule du plan.")
    road = result.get("automatic", {}).get("route")
    if total_distance_km is None and road is not None:
        distance = Decimal(road["distance_m"]) / 1000
        method = "azure-maps-matrix"
        reason = ("Somme des distances routieres Azure Maps archivees avec le plan, "
                  "retour au depot inclus. Trafic historique, sans horaire promis. "
                  f"Matrice calculee le {road['fetched_at']}.")
        returns = result["automatic"]["returns"]
        remaining_count, collected = selected_count, 0
        segments = []
        for segment in road["segments"]:
            segments.append({
                "origin_stop": segment["origin_stop"],
                "destination_stop": segment["destination_stop"],
                "km": _rounded(Decimal(segment["distance_m"]) / 1000),
                "parcel_count": remaining_count, "return_count": collected,
                "empty": remaining_count + collected == 0,
            })
            remaining_count -= sum(p["stop"] == segment["destination_stop"] for p in selected)
            collected += sum(item["stop"] == segment["destination_stop"] for item in returns)
        empty_return = Decimal(segments[-1]["km"]) if not returns else Decimal(0)
    elif total_distance_km is not None:
        if not total_distance_km.is_finite() or not 0 < total_distance_km <= 10000:
            raise ValueError("Kilometrage aller-retour positif, limite a 10 000 km.")
        distance = total_distance_km
        method = "operator-round-trip"
        reason = "Kilometrage total saisi par l'operateur, tous arrets et retour au depot inclus."
        empty_return = None
        segments = []
    else:
        stops = {stop["stop"]: stop for stop in request.get("route_stops") or []}
        order = sorted({placement["stop"] for placement in selected})
        if 0 not in stops or any(stop not in stops for stop in order):
            return incomplete(
                "missing_distance",
                "Coordonnees de tournee incompletes. Saisir le kilometrage total "
                "aller-retour connu ; aucun trajet invente.",
            )
        visits = [stops[stop] for stop in [0, *order, 0]]
        segments = []
        distance = Decimal(0)
        remaining_count = selected_count
        for origin, destination in pairwise(visits):
            km = _geographic_km(origin, destination) * ROAD_UPLIFT
            distance += km
            segments.append({
                "origin_stop": origin["stop"], "destination_stop": destination["stop"],
                "km": _rounded(km), "parcel_count": remaining_count,
                "empty": remaining_count == 0,
            })
            remaining_count -= sum(p["stop"] == destination["stop"] for p in selected)
        if distance <= 0:
            return incomplete(
                "missing_distance",
                "Distance geographique nulle : saisir un kilometrage routier aller-retour positif.",
            )
        empty_return = Decimal(segments[-1]["km"])
        method = "geographic-road-uplift"
        reason = (
            "Distance indicative : somme geodesique des arrets retenus dans leur ordre, "
            "retour au depot inclus, majoree de 25 %. Pas un trajet routier Azure Maps. "
            "Le coefficient 1,25 est une hypothese de simulation, pas une garantie routiere."
        )
    fuel = distance * profile.consumption_l_per_100km / 100
    emissions = fuel * profile.factor_kgco2e_per_l
    return {
        **base, "status": "estimated", "reason": reason, "distance_method": method,
        "distance_uplift": str(ROAD_UPLIFT) if method == "geographic-road-uplift" else None,
        "total_distance_km": _rounded(distance),
        "empty_return_km": _rounded(empty_return) if empty_return is not None else None,
        "fuel_l": _rounded(fuel), "emissions_kgco2e": _rounded(emissions),
        "kgco2e_per_selected_parcel": _rounded(emissions / selected_count),
        "segments": segments,
    }
