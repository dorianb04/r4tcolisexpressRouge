"""Versioned planning inputs; unavailable business facts are never defaulted to zero."""

from datetime import date
from typing import Annotated, Literal

from pydantic import Field, model_validator

from .models import ROBOTS, VEHICLES, Identifier, Model, Parcel, Positive, RouteStop


class RobotProfile(Model):
    id: Identifier
    name: Annotated[str, Field(min_length=1, max_length=100)]
    max_kg: Annotated[float, Field(gt=0, le=500)]
    max_side_cm: Positive
    fragile: bool


class VehicleProfile(Model):
    id: Identifier
    name: Annotated[str, Field(min_length=1, max_length=100)]
    length_cm: Positive
    width_cm: Positive
    height_cm: Positive
    payload_kg: Annotated[float, Field(gt=0, le=100_000)]
    reference_cost_cents: Annotated[int, Field(gt=0, le=100_000_000)]
    vehicle_type: Identifier = "diesel-van"
    travel_mode: Literal["truck"] = "truck"


class VehicleType(Model):
    id: Identifier
    name: Annotated[str, Field(min_length=1, max_length=100)]
    energy: Literal["diesel", "electric", "human", "electric-assist"]
    status: Literal["reference-only"] = "reference-only"


class PlanningCatalog(Model):
    version: Annotated[str, Field(min_length=1, max_length=64)]
    simulation: Literal[True]
    source: Annotated[str, Field(min_length=1, max_length=400)]
    default_mode: Literal["normal", "sensitive"] = "sensitive"
    robots: Annotated[list[RobotProfile], Field(min_length=1, max_length=4)]
    vehicles: Annotated[list[VehicleProfile], Field(min_length=1, max_length=4)]
    vehicle_types: Annotated[list[VehicleType], Field(min_length=1, max_length=20)]

    @model_validator(mode="after")
    def consistent_resources(self):
        for resources in (self.robots, self.vehicles, self.vehicle_types):
            if len({resource.id for resource in resources}) != len(resources):
                raise ValueError("Identifiants de ressources dupliques.")
        types = {item.id for item in self.vehicle_types}
        if any(vehicle.vehicle_type not in types for vehicle in self.vehicles):
            raise ValueError("Type de vehicule absent du referentiel.")
        if len(self.robots) * len(self.vehicles) > 8:
            raise ValueError("Au plus huit combinaisons par calcul borne.")
        return self


def default_planning_catalog() -> PlanningCatalog:
    return PlanningCatalog(
        version="existing-simulation-resources-v1", simulation=True,
        source=("Migration des deux profils robot et vehicule deja utilises par "
                "l'atelier. Specifications de simulation, pas une flotte reelle disponible."),
        robots=[RobotProfile(**item) for item in ROBOTS],
        vehicles=[VehicleProfile(**item) for item in VEHICLES],
        vehicle_types=[
            VehicleType(id="diesel-van", name="Utilitaire diesel", energy="diesel"),
            VehicleType(id="electric-van", name="Utilitaire electrique", energy="electric"),
            VehicleType(id="cargo-bike", name="Velo cargo", energy="human"),
            VehicleType(id="electric-cargo-bike", name="Velo cargo assiste",
                        energy="electric-assist"),
            VehicleType(id="electric-truck", name="Camion electrique", energy="electric"),
        ],
    )


class DeclaredTruck(Model):
    id: Identifier
    vehicle_profile_id: Identifier


class AutomaticPlanRequest(Model):
    depot_id: Identifier = "DEPOT-SIM"
    mode: Literal["normal", "sensitive"] | None = None
    trucks: Annotated[list[DeclaredTruck], Field(min_length=1, max_length=22)] | None = None
    objective_policy: Literal["value-first-v1"] | None = None

    @model_validator(mode="after")
    def unique_trucks(self):
        if self.trucks and len({truck.id for truck in self.trucks}) != len(self.trucks):
            raise ValueError("Chaque camion declare doit avoir un identifiant distinct.")
        return self


class ReturnDeclaration(Model):
    lot_id: Identifier
    reference: Identifier
    stop: Annotated[int, Field(ge=1, le=100)]
    length_cm: Positive
    width_cm: Positive
    height_cm: Positive
    weight_kg: Annotated[float, Field(gt=0, le=500)]
    ready_date: date
    latest_date: date
    fragile: bool
    transport_authorized: Literal[True]
    can_rotate: bool = False
    pickup_point: RouteStop | None = None
    client_name: Annotated[str, Field(max_length=100)] | None = None

    @model_validator(mode="after")
    def valid_dates(self):
        if self.latest_date < self.ready_date:
            raise ValueError("La date limite du retour precede sa disponibilite.")
        if self.pickup_point is not None and self.pickup_point.stop != self.stop:
            raise ValueError("Identifiant du point de collecte incoherent.")
        return self

    def parcel(self, identifier: str, rank: int) -> Parcel:
        # Zero is only an internal packing value, never a claimed return price.
        return Parcel(
            id=f"RET-{identifier}", stop=rank,
            length_cm=self.length_cm, width_cm=self.width_cm, height_cm=self.height_cm,
            weight_kg=self.weight_kg, fragile=self.fragile, can_rotate=self.can_rotate,
            revenue_cents=0, due=self.latest_date,
        )


class PickupProposalRequest(Model):
    version: Annotated[int, Field(ge=0)]
    return_id: Identifier
    max_detour_m: Annotated[int, Field(ge=0, le=2_000_000)]


PREDICTIVE_MODELS = [
    {"id": "demand", "family": "time-series/statistical-baseline",
     "status": "not-trained", "reason": "Historique temporel exploitable a qualifier."},
    {"id": "churn", "family": "classification/survival",
     "status": "insufficient-data",
     "reason": "Definition du churn et observations labellisees non disponibles."},
    {"id": "delivery-failure", "family": "calibrated-classification",
     "status": "insufficient-data", "reason": "Historique des tentatives a constituer."},
    {"id": "consumption", "family": "regression",
     "status": "not-trained", "reason": "Profils indicatifs, pas de mesures de consommation."},
    {"id": "retention-uplift", "family": "causal/uplift",
     "status": "not-trained", "reason": "Effets observes des actions non disponibles."},
]
