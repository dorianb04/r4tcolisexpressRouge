from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

Amount = Annotated[Decimal, Field(ge=0, allow_inf_nan=False)]
Positive = Annotated[Decimal, Field(gt=0, allow_inf_nan=False)]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Horizon(Model):
    start: AwareDatetime
    end: AwareDatetime
    timezone: Literal["Europe/Paris"] = "Europe/Paris"

    @model_validator(mode="after")
    def ordered(self):
        if self.end <= self.start:
            raise ValueError("La fin de l'horizon doit suivre son début")
        return self


class Parcel(Model):
    id: str
    origin: str
    destination: str
    mass_kg: Positive
    volume_m3: Positive
    available_at: AwareDatetime
    deadline: AwareDatetime
    service: Literal["standard-fictif"] = "standard-fictif"

    @model_validator(mode="after")
    def ordered(self):
        if self.deadline < self.available_at:
            raise ValueError("L'échéance précède la disponibilité")
        return self


class Node(Model):
    id: str
    label: str
    kind: Literal["depot", "client"]
    open_at: AwareDatetime
    close_at: AwareDatetime
    handling_capacity: int | None = Field(default=None, ge=0)
    transfer_minutes: int = Field(default=30, ge=0)
    provenance: str = "Nœud fictif public, sans coordonnées réelles"


class Vehicle(Model):
    id: str
    home: str
    capacity_kg: Positive | None
    capacity_m3: Positive | None
    available_at: AwareDatetime
    unavailable_at: AwareDatetime
    factor_id: str
    cost_per_km_eur: Amount
    fixed_cost_eur: Amount


class Factor(Model):
    id: str
    value: Amount
    unit: Literal["kgCO2e/vehicle-km", "gCO2e/vehicle-km"]
    scope: Literal["transport-co2e", "transport-co2"] = "transport-co2e"
    activity: Literal["vehicle-km"] = "vehicle-km"
    source: str = "Hypothèse synthétique de recette, aucun véhicule réel"
    version: str
    geography: str = "Réseau fictif sans géographie routière réelle"
    period: str = "Exercice fictif du 16 au 18 décembre 2026"
    synthetic: Literal[True] = True


class Distance(Model):
    origin: str
    destination: str
    km: Amount
    method: Literal["synthetic-matrix"] = "synthetic-matrix"
    source: str = "Matrice fictive publique, pas une distance routière vérifiée"
    version: str = "matrix-1"


class Trip(Model):
    id: str
    vehicle_id: str
    origin: str
    destination: str
    departure: AwareDatetime
    arrival: AwareDatetime
    parcel_ids: list[str]

    @model_validator(mode="after")
    def valid(self):
        if self.arrival <= self.departure:
            raise ValueError("L'arrivée doit suivre le départ")
        if len(set(self.parcel_ids)) != len(self.parcel_ids):
            raise ValueError("Un colis ne peut être chargé deux fois sur un trajet")
        return self


class Scenario(Model):
    id: str
    label: str
    description: str
    horizon: Horizon
    demand: list[Parcel]
    trips: list[Trip]
    handling_count: int = Field(ge=0)


class Study(Model):
    id: str = "P23-public-synthetic"
    version: str = "network-1"
    question: str = "Mutualiser ou transiter par un hub, à demande constante ?"
    synthetic: Literal[True] = True
    carbon_scope: Literal["transport-co2e"] = "transport-co2e"
    cost_scope: str = "EUR HT fictifs : véhicules activés, km carburant inclus, transferts"
    handling_cost_eur: Amount = Decimal("0.25")
    nodes: list[Node]
    vehicles: list[Vehicle]
    factors: list[Factor]
    distances: list[Distance]
    scenarios: list[Scenario] = Field(min_length=3, max_length=3)
    exclusions: list[str] = [
        "Entrepôts et énergie des bâtiments exclus",
        "Fabrication des véhicules et emballages exclue",
        "Déplacements des destinataires exclus ; aucun relais proposé",
        "Facteur constant par véhicule-km, sans ajustement à la charge",
        "Placement 3D, arrimage et circulation réelle non modélisés",
        "Aucun bilan certifié, optimum ou gain réel ; aucune commande opérationnelle",
    ]

    @model_validator(mode="after")
    def unique_keys(self):
        for name in ("nodes", "vehicles", "factors", "scenarios"):
            ids = [item.id for item in getattr(self, name)]
            if len(ids) != len(set(ids)):
                raise ValueError(f"Identifiants dupliqués : {name}")
        pairs = [(item.origin, item.destination) for item in self.distances]
        if len(pairs) != len(set(pairs)):
            raise ValueError("Distances dupliquées")
        for scenario in self.scenarios:
            for name in ("demand", "trips"):
                ids = [item.id for item in getattr(scenario, name)]
                if len(ids) != len(set(ids)):
                    raise ValueError(f"Identifiants dupliqués : {scenario.id}/{name}")
        return self


class Parameters(Model):
    factor_value: Annotated[Decimal, Field(ge=0, le=5000, allow_inf_nan=False)] = Decimal("0.3")
    factor_unit: Literal["kgCO2e/vehicle-km", "gCO2e/vehicle-km"] = "kgCO2e/vehicle-km"
    capacity_kg: Annotated[Decimal, Field(gt=0, le=10000, allow_inf_nan=False)] = Decimal(1000)
    capacity_m3: Annotated[Decimal, Field(gt=0, le=100, allow_inf_nan=False)] = Decimal(8)
    consolidation_delay_hours: int = Field(default=0, ge=0, le=24, strict=True)


class Issue(Model):
    code: str
    message: str
    level: Literal["hard", "unknown"]
    trip_id: str | None = None


class ParcelResult(Model):
    id: str
    status: Literal["on_time", "late", "unserved", "unknown"]
    delivered_at: datetime | None
    reasons: list[str]


class TripResult(Model):
    id: str
    vehicle_id: str
    origin: str
    destination: str
    departure: datetime
    arrival: datetime
    parcel_ids: list[str]
    mass_kg: Decimal
    volume_m3: Decimal
    empty: bool
    km: Decimal | None
    distance_source: Distance | None
    factor: Factor | None
    normalized_factor_kg: Decimal | None
    emissions_kgco2e: Decimal | None
    cost_eur: Decimal | None
    allocated_kgco2e: dict[str, Decimal]
    unallocated_kgco2e: Decimal | None


class Evaluation(Model):
    id: str
    label: str
    description: str
    feasibility: Literal["feasible", "infeasible", "conditional"]
    decision_eligible: bool
    comparison_eligible: bool = False
    comparison_reason: str | None = None
    issues: list[Issue]
    parcels: list[ParcelResult]
    trips: list[TripResult]
    demand_count: int
    served_count: int
    on_time_count: int
    late_count: int
    unserved_count: int
    unknown_count: int
    service_percent: Decimal | None
    km: Decimal | None
    empty_km: Decimal | None
    emissions_kgco2e: Decimal | None
    known_emissions_kgco2e: Decimal
    intensity_kgco2e_per_served: Decimal | None
    cost_eur: Decimal | None
    handling_count: int
    handling_cost_eur: Decimal
    fixed_cost_eur: Decimal
    emissions_saving_kgco2e: Decimal | None = None
    emissions_saving_percent: Decimal | None = None
    intensity_saving_kgco2e: Decimal | None = None
    cost_saving_eur: Decimal | None = None


class Comparison(Model):
    revision: str
    input_hash: str
    calculator_version: str
    study: Study
    evaluations: list[Evaluation]
