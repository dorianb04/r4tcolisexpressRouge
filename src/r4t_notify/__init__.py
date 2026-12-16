"""Simulated notifications and recipient choice (FR-009, FR-016, FR-027; DEC-010, DEC-011).

Pure Python and standard library only; ``r4t_notify.api`` alone imports FastAPI. Nothing in
this package sends a message: ``SimulatedChannel`` records them, and every contact point is
checked against a deny-by-default allowlist of fictitious domains (NFR-006).
"""

from .adapters import (
    attempt_from_history_row,
    attempt_from_parcel_event,
    eta_change_from_tracking,
    forecast_changes_from_route_approved,
    parties_from_legacy,
    route_outbox_item,
    working_day_candidates,
)
from .channel import AddressNotAllowed, Delivery, Message, SimulatedChannel
from .events import (
    AttemptResult,
    EtaChange,
    ForecastChange,
    Outcome,
    UnknownOutcome,
    outcome_from_legacy_comment,
    parse_outcome,
)
from .journal import DecisionRecord, append_jsonl, evidence_entries
from .options import ChoiceResult, Offer, Option, propose_options, record_choice
from .policy import Policy, PolicyError, default_policy, load_policy
from .recipients import Party, check_email, check_phone, choose_channel, mask_email, mask_phone
from .rules import (
    NotificationPlan,
    handle_choice,
    idempotency_key,
    plan_attempt,
    plan_choice,
    plan_eta_change,
    plan_forecast_change,
)

__all__ = [
    "AddressNotAllowed", "AttemptResult", "ChoiceResult", "DecisionRecord", "Delivery",
    "EtaChange", "ForecastChange", "Message", "NotificationPlan", "Offer", "Option", "Outcome",
    "Party", "Policy", "PolicyError", "SimulatedChannel", "UnknownOutcome", "append_jsonl",
    "attempt_from_history_row", "attempt_from_parcel_event", "check_email", "check_phone",
    "choose_channel", "default_policy", "eta_change_from_tracking", "evidence_entries",
    "forecast_changes_from_route_approved", "handle_choice", "idempotency_key", "load_policy",
    "mask_email", "mask_phone", "outcome_from_legacy_comment", "parse_outcome",
    "parties_from_legacy", "plan_attempt", "plan_choice", "plan_eta_change",
    "plan_forecast_change", "propose_options", "record_choice", "route_outbox_item",
    "working_day_candidates",
]
