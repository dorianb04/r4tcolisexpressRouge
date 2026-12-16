from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr, model_validator

Identifier = Annotated[str, Field(pattern=r"^[a-zA-Z0-9_-]{1,64}$")]
Positive = Annotated[int, Field(gt=0, le=100_000)]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Parcel(Model):
    id: Identifier
    length_cm: Positive
    width_cm: Positive
    height_cm: Positive
    weight_kg: Annotated[float, Field(gt=0, le=500)]
    revenue_cents: Annotated[int, Field(ge=0, le=1_000_000)]
    sla_refund_percent: Literal[25, 50, 75, 100] | None = None
    due: date
    occasion: date | None = None
    reports: Annotated[int, Field(ge=0, le=100)] = 0
    available: bool = True
    damage_hold: bool = False
    fragile: bool = False
    can_rotate: bool = True
    can_tilt: bool = False
    stackable: bool = False
    max_supported_load_kg: Annotated[float, Field(ge=0, le=500)] = 0
    stop: Annotated[int, Field(ge=1, le=100)]

    @model_validator(mode="after")
    def safe_stacking(self):
        if self.stackable and (self.fragile or self.max_supported_load_kg <= 0):
            raise ValueError("Empilage : colis non fragile et charge supportee positive requis.")
        if not self.stackable and self.max_supported_load_kg != 0:
            raise ValueError("Un colis non empilable ne peut pas porter de charge.")
        if self.can_tilt and not self.can_rotate:
            raise ValueError("Un basculement exige l'autorisation de rotation.")
        return self


class RouteStop(Model):
    stop: Annotated[int, Field(ge=0, le=100)]
    name: Annotated[str, Field(min_length=1, max_length=80)]
    longitude: Annotated[float, Field(ge=-180, le=180)]
    latitude: Annotated[float, Field(ge=-90, le=90)]


class PlanRequest(Model):
    depot_id: Identifier = "DEPOT-SIM"
    robot_id: Identifier
    vehicle_id: Identifier
    mode: Literal["normal", "sensitive"]
    service_date: date
    parcels: Annotated[list[Parcel], Field(min_length=1, max_length=100)]
    additional_cost_cents: Annotated[int, Field(ge=0, le=1_000_000)] = 0
    next_presentation_date: date | None = None
    planning_source: Literal["provided", "fictitious-calendar"] = "provided"
    route_stops: Annotated[list[RouteStop], Field(min_length=1, max_length=101)] | None = None

    @model_validator(mode="after")
    def unique_ids(self):
        if len({p.id for p in self.parcels}) != len(self.parcels):
            raise ValueError("Identifiants colis dupliques.")
        if self.route_stops and len({s.stop for s in self.route_stops}) != len(self.route_stops):
            raise ValueError("Identifiants d'arrets dupliques.")
        if self.next_presentation_date and self.next_presentation_date <= self.service_date:
            raise ValueError("La prochaine presentation possible doit etre apres le depart.")
        return self


class DailyBudgetRequest(Model):
    depot_id: Identifier
    service_date: date
    mode: Literal["normal", "sensitive"]
    reference_cents: Annotated[int, Field(gt=0, le=100_000_000)]
    cap_cents: Annotated[int, Field(ge=0, le=100_000_000)]


class LoadRequest(Model):
    parcel_id: Identifier
    version: Annotated[int, Field(ge=0)]


class Approval(Model):
    version: Annotated[int, Field(ge=0)]


class PasswordLogin(Model):
    username: Annotated[str, Field(min_length=1, max_length=64)]
    password: Annotated[SecretStr, Field(min_length=1, max_length=256)]


# Centimetres, kilograms and integer cents are explicit throughout the simulation.
# Catalogs are server-owned: a browser cannot increase a robot or vehicle limit.
ROBOTS = [
    {"id": "atlas", "name": "Atlas • polyvalent", "max_kg": 25,
     "max_side_cm": 100, "fragile": True},
    {"id": "swift", "name": "Swift • petits colis", "max_kg": 10,
     "max_side_cm": 60, "fragile": False},
]
VEHICLES = [
    {"id": "van-demo", "name": "Fourgon • simulation", "length_cm": 300,
     "width_cm": 160, "height_cm": 180, "payload_kg": 800,
     "reference_cost_cents": 20_000},
    {"id": "compact-demo", "name": "Compact • simulation", "length_cm": 180,
     "width_cm": 120, "height_cm": 140, "payload_kg": 400,
     "reference_cost_cents": 12_000},
]
POLICY_VERSION = "seasonal-draft-0.3"
PACKING_VERSION = "3d-v1"
