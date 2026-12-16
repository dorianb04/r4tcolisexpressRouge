"""Validated inputs: policy, vans, parcels and the ImpactMatrix v1 contract."""

from __future__ import annotations

import copy
import json
import math
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

from r4t_rules import DeadlineResult, estimate_exposure

IMPACT_SCHEMA = "r4t.impact-matrix.v1"
ROUTES = ("automatic", "human_validates", "human_decides")
STATES = ("Enregistre", "EnTransit", "EnLivraison")


def load_policy(path=None) -> dict:
    location = Path(path) if path else Path(__file__).with_name("policy-v1.json")
    with location.open(encoding="utf-8") as stream:
        policy = json.load(stream)
    for key in ("policy_version", "van", "depots", "relay_hubs", "shift", "hypotheses"):
        if key not in policy:
            raise ValueError(f"Politique flotte : clé {key} manquante.")
    if not set(policy["relay_hubs"]) <= set(policy["depots"]):
        raise ValueError("Politique flotte : un point de relais doit être un dépôt.")
    return policy


def _positive(value, name, *, allow_zero=False):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"{name} : nombre fini attendu.")
    if value < 0 or (value == 0 and not allow_zero):
        raise ValueError(f"{name} : valeur positive attendue.")
    return float(value)


def _probability(value, name):
    value = _positive(value, name, allow_zero=True)
    if value > 1:
        raise ValueError(f"{name} : probabilité dans [0, 1] attendue.")
    return value


@dataclass(frozen=True)
class Van:
    vehicle_id: str
    depot: str
    capacity_kg: float = 1040.0
    capacity_m3: float = 3.65
    available: bool = True

    def __post_init__(self):
        if not self.vehicle_id or not self.depot:
            raise ValueError("Véhicule : identifiant et dépôt requis.")
        _positive(self.capacity_kg, "capacity_kg")
        _positive(self.capacity_m3, "capacity_m3")


def default_fleet(policy: dict) -> list[Van]:
    """The 22 Renault Master of the real fleet, identified VAN-<dépôt>-<n> (e.g. VAN-TRS-01)."""
    van = policy["van"]
    codes = policy.get("depot_codes", {})
    return [
        Van(f"VAN-{codes.get(city, city[:3].upper())}-{index:02d}", city, van["capacity_kg"],
            van["capacity_m3"])
        for city, count in sorted(policy["fleet_by_depot"].items())
        for index in range(1, count + 1)
    ]


@dataclass(frozen=True)
class Parcel:
    """One active parcel; ``deadline`` accepts an r4t_rules DeadlineResult or a date."""

    parcel_id: str
    state: str
    weight_kg: float
    dims_cm: tuple[float, float, float]
    pickup: str | None
    delivery: str | None
    deadline: date | None = None
    indemnity_eur: float = 0.0
    registered_at: datetime | None = None
    international: bool = False
    expected_by: date | None = None
    account_id: str | None = None
    hypotheses: tuple[str, ...] = field(default=())

    def __post_init__(self):
        if not self.parcel_id:
            raise ValueError("Colis : identifiant requis.")
        if self.state not in STATES:
            raise ValueError(f"Colis {self.parcel_id} : état actif attendu {STATES}.")
        _positive(self.weight_kg, "weight_kg", allow_zero=True)
        dims = tuple(_positive(value, "dims_cm") for value in self.dims_cm)
        if len(dims) != 3:
            raise ValueError("dims_cm : trois dimensions attendues.")
        object.__setattr__(self, "dims_cm", dims)
        deadline = self.deadline
        if isinstance(deadline, DeadlineResult):
            deadline = deadline.deadline
        if isinstance(deadline, datetime):
            deadline = deadline.date()
        if deadline is not None and not isinstance(deadline, date):
            raise TypeError("deadline : DeadlineResult ou date attendu.")
        object.__setattr__(self, "deadline", deadline)
        _positive(self.indemnity_eur, "indemnity_eur", allow_zero=True)

    @property
    def volume_m3(self) -> float:
        length, width, height = self.dims_cm
        return length * width * height / 1_000_000


def indemnity_if_late(
    *, service_code, sender_kind=None, recipient_kind=None, key_account=False,
    client_parcels_last_12_months=None, fallback_price_cents=None, fallback_rate_percent=75,
) -> tuple[float, tuple[str, ...]]:
    """Indemnity in € due if the parcel is late (r4t_rules barème), or a flagged fallback."""
    exposure = estimate_exposure(
        service_code=service_code, sender_kind=sender_kind, recipient_kind=recipient_kind,
        key_account=key_account, client_parcels_last_12_months=client_parcels_last_12_months,
    )
    if exposure.amount_cents is not None:
        return exposure.amount_cents / 100, tuple(exposure.hypotheses)
    price = exposure.transport_price_cents or fallback_price_cents or 0
    return price * fallback_rate_percent / 10_000, (*exposure.hypotheses, "HYP-F12")


@dataclass(frozen=True)
class AccountAtRisk:
    """An account flagged at risk by the support analysis (indicator, not a probability)."""

    account_id: str
    name: str
    annual_revenue_eur: float
    kind: str = "business"
    acquisition_cost_eur: float | None = None
    signal: str = ""

    def __post_init__(self):
        if not self.account_id or not self.name:
            raise ValueError("Compte à risque : identifiant et nom requis.")
        if self.kind not in ("business", "individual"):
            raise ValueError("Compte à risque : kind « business » ou « individual » attendu.")
        _positive(self.annual_revenue_eur, "annual_revenue_eur", allow_zero=True)
        if self.acquisition_cost_eur is not None:
            _positive(self.acquisition_cost_eur, "acquisition_cost_eur", allow_zero=True)

    def retention_value_eur(self, policy: dict) -> float:
        """HYP-F16: (annual revenue + acquisition cost) × documented weight."""
        retention = policy["retention"]
        cac = self.acquisition_cost_eur
        if cac is None:
            cac = retention["acquisition_cost_eur"][self.kind]
        return (self.annual_revenue_eur + cac) * retention["weight"]


def parse_accounts_at_risk(items) -> dict[str, AccountAtRisk]:
    accounts = {}
    for item in items or ():
        account = item if isinstance(item, AccountAtRisk) else AccountAtRisk(
            str(item["account_id"]), item["name"], item["annual_revenue_eur"],
            item.get("kind", "business"), item.get("acquisition_cost_eur"),
            item.get("signal", ""),
        )
        if account.account_id in accounts:
            raise ValueError(f"Compte à risque {account.account_id} en double.")
        accounts[account.account_id] = account
    return accounts


@dataclass(frozen=True)
class ImpactEntry:
    key: str
    p_affected: float
    delay_levels: dict
    route: str
    p_unavailable: float = 0.0

    def delay_moments(self, minutes: dict) -> tuple[float, float]:
        """Mean and variance (min, min²) of the delay: affected w.p. p_affected, else 0."""
        mean_if = sum(p * minutes[level] for level, p in self.delay_levels.items())
        second_if = sum(p * minutes[level] ** 2 for level, p in self.delay_levels.items())
        mean = self.p_affected * mean_if
        return mean, max(0.0, self.p_affected * second_if - mean ** 2)


@dataclass(frozen=True)
class ImpactMatrix:
    incident_id: str
    received_at: str
    simulated: bool
    corridors: dict
    vehicles: dict
    route: str
    questions: tuple
    raw: dict = field(repr=False, compare=False)

    def with_value(self, variable: str, value: float) -> ImpactMatrix:
        """Copy with one variable forced (what-if), its route set to automatic."""
        raw = copy.deepcopy(self.raw)
        section, _, rest = variable.partition("[")
        name, _, attribute = rest.partition("].")
        id_key = "corridor" if section == "corridors" else "vehicle_id"
        for entry in raw.get(section, []):
            if entry.get(id_key) == name:
                entry[attribute] = value
                entry["route"] = "automatic"
        return parse_impact_matrix(raw)


def parse_impact_matrix(data: dict, *, delay_levels=None) -> ImpactMatrix:
    if not isinstance(data, dict) or data.get("schema") != IMPACT_SCHEMA:
        raise ValueError(f"Matrice d'impact : schéma {IMPACT_SCHEMA} attendu.")
    known = set(delay_levels or ("aucun", "moins_30", "30_120", "plus_120"))

    def entry(item, id_key):
        key = item.get(id_key)
        if not isinstance(key, str) or not key:
            raise ValueError(f"Matrice d'impact : {id_key} requis.")
        levels = item.get("delay_levels") or {"aucun": 1.0}
        if not isinstance(levels, dict) or not set(levels) <= known:
            raise ValueError(f"Matrice d'impact {key} : niveaux de retard inconnus.")
        levels = {level: _probability(p, f"{key}.delay_levels") for level, p in levels.items()}
        if not math.isclose(sum(levels.values()), 1.0, abs_tol=1e-3):
            raise ValueError(f"Matrice d'impact {key} : les niveaux doivent sommer à 1.")
        route = item.get("route", "human_decides")
        if route not in ROUTES:
            raise ValueError(f"Matrice d'impact {key} : route inconnue {route}.")
        return ImpactEntry(
            key, _probability(item.get("p_affected", 0.0), f"{key}.p_affected"), levels, route,
            _probability(item.get("p_unavailable", 0.0), f"{key}.p_unavailable"),
        )

    corridors = {}
    for item in data.get("corridors", []):
        parsed = entry(item, "corridor")
        if ">" not in parsed.key:
            raise ValueError("Corridor attendu sous la forme « Ville>Ville ».")
        corridors[parsed.key] = parsed
    vehicles = {item.get("vehicle_id"): entry(item, "vehicle_id")
                for item in data.get("vehicles", [])}
    route = data.get("route", "human_decides")
    if route not in ROUTES:
        raise ValueError("Matrice d'impact : route globale inconnue.")
    return ImpactMatrix(
        str(data.get("incident_id", "")), str(data.get("received_at", "")),
        bool(data.get("simulated", False)), corridors, vehicles, route,
        tuple(data.get("questions_for_humans", [])), copy.deepcopy(data),
    )
