"""Parcel belief engine: where is each parcel, who holds it, with what certainty.

Stdlib only, deterministic. Output contract ``r4t.belief.v1`` (see ``docs/croyance-colis.md``).
"""

from .adapters import legacy_events, parcel_core_events, position_eta, read_psv
from .events import KINDS, PLACE_KINDS, Event
from .model import SCHEMA, Belief, believe, deadline_instant, eta_cdf
from .questions import entropy_bits, expected_reduction
from .survival import Params, default_params, fit, load_params


def stake_from_exposure(exposure) -> float | None:
    """€ at stake from ``r4t_rules.estimate_exposure`` (``amount_cents``), if estimable."""
    cents = getattr(exposure, "amount_cents", None)
    return None if cents is None else cents / 100


__all__ = [
    "KINDS",
    "PLACE_KINDS",
    "SCHEMA",
    "Belief",
    "Event",
    "Params",
    "believe",
    "deadline_instant",
    "default_params",
    "entropy_bits",
    "eta_cdf",
    "expected_reduction",
    "fit",
    "legacy_events",
    "load_params",
    "parcel_core_events",
    "position_eta",
    "read_psv",
    "stake_from_exposure",
]
