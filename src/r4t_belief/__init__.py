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


ACQUISITION_COST_EUR = 500.0


def account_stake(penalty_eur: float | None, account: dict | None,
                  acquisition_cost_eur: float = ACQUISITION_COST_EUR) -> float | None:
    """€ at stake for question ranking (HYP-B15).

    Contractual penalty, plus the account's retention value (annual revenue + cost of
    acquiring a replacement client) when the account is flagged at risk.
    """
    stake = penalty_eur
    if account and account.get("at_risk"):
        retention = float(account.get("annual_revenue_eur") or 0.0) + acquisition_cost_eur
        stake = (stake or 0.0) + retention
    return None if stake is None else round(stake, 2)


__all__ = [
    "ACQUISITION_COST_EUR",
    "KINDS",
    "PLACE_KINDS",
    "SCHEMA",
    "Belief",
    "Event",
    "Params",
    "account_stake",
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
