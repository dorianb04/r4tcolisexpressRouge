"""Deterministic contractual rules of R4T Colis Express (SLA v1.0, barème v1.1).

Pure functions over a versioned policy (``policy-v1.json``): no database, no network, no clock.
"""

from .calendar import (
    CalendarError,
    CalendarNotCovered,
    CalendarUnconfigured,
    WorkingCalendar,
)
from .deadline import (
    DeadlineRequest,
    DeadlineResult,
    Dimensions,
    Suspension,
    categorize,
    compute_deadline,
    sla_met,
    sla_status,
)
from .policy import (
    ContractPolicy,
    PolicyError,
    RegistryUnconfigured,
    SourceCheck,
    apply_registry,
    default_policy,
    load_policy,
    parse_policy,
    verify_sources,
)

__all__ = [
    "CalendarError",
    "CalendarNotCovered",
    "CalendarUnconfigured",
    "ContractPolicy",
    "DeadlineRequest",
    "DeadlineResult",
    "Dimensions",
    "PolicyError",
    "RegistryUnconfigured",
    "SourceCheck",
    "Suspension",
    "WorkingCalendar",
    "apply_registry",
    "categorize",
    "compute_deadline",
    "default_policy",
    "load_policy",
    "parse_policy",
    "sla_met",
    "sla_status",
    "verify_sources",
]