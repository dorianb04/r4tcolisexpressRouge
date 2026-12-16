"""Fleet optimisation at instant t with relays — « Palantir des colis », processus 18.0.

Standard library only, deterministic and explainable. The solver proposes a FleetPlan v1;
the supervisor validates it (DEC-003, DEC-005). Decision-model uncertainty arrives as an
ImpactMatrix v1 and is turned into delay distributions, never into individual judgments.
"""

from .geo import Geography, haversine_km
from .model import (
    IMPACT_SCHEMA,
    AccountAtRisk,
    ImpactMatrix,
    Parcel,
    Van,
    default_fleet,
    indemnity_if_late,
    load_policy,
    parse_accounts_at_risk,
    parse_impact_matrix,
)
from .solver import SCHEMA, FleetSolver, plan_fleet, too_big_reason

__all__ = [
    "AccountAtRisk",
    "IMPACT_SCHEMA",
    "SCHEMA",
    "FleetSolver",
    "Geography",
    "ImpactMatrix",
    "Parcel",
    "Van",
    "default_fleet",
    "haversine_km",
    "indemnity_if_late",
    "load_policy",
    "parse_accounts_at_risk",
    "parse_impact_matrix",
    "plan_fleet",
    "too_big_reason",
]
