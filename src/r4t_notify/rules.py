"""DEC-011: who is informed, when and how; every decision leaves a record (NFR-008).

| Event | Condition | Informed |
|---|---|---|
| Forecast date changes (validated replanning) | new date differs | recipient (+ options), sender |
| Estimated arrival recomputed | gap with the last time given > threshold | recipient |
| Attempt failed | versioned outcome table | recipient (options or information), sender |
| Choice recorded | valid choice | recipient, sender (minimal), chosen relay point only |

Messages only carry controlled values: no driver name, truck, tour or position (NFR-007).
Each message has an idempotency key per (parcel, triggering event, kind): replaying an event
never produces a second message (FR-005 spirit).
"""

from dataclasses import dataclass
from datetime import datetime

from .channel import Message
from .events import AttemptResult, EtaChange, ForecastChange
from .journal import DecisionRecord, fingerprint, new_record
from .options import (
    ChoiceResult,
    Offer,
    propose_after_forecast_change,
    propose_options,
    record_choice,
)
from .paristime import (
    format_date_fr,
    format_datetime_fr,
    format_time_fr,
    paris_date,
    require_aware,
)
from .policy import default_policy
from .recipients import Party, choose_channel, mask_identifier


@dataclass(frozen=True)
class NotificationPlan:
    parcel_id: str
    trigger: str
    trigger_event_id: str
    messages: tuple[Message, ...]
    records: tuple[DecisionRecord, ...]
    offer: Offer | None = None
    reference_eta: datetime | None = None
    handoff: str | None = None

    def to_dict(self, policy=None) -> dict:
        return {
            "simulated": True,
            "parcel_id": self.parcel_id,
            "trigger": self.trigger,
            "trigger_event_id": self.trigger_event_id,
            "messages": [message.to_dict() for message in self.messages],
            "records": [record.to_record() for record in self.records],
            "offer": self.offer.to_dict(policy) if self.offer else None,
            "reference_eta": self.reference_eta.isoformat() if self.reference_eta else None,
            "handoff": self.handoff,
        }


def idempotency_key(parcel_id: str, trigger_event_id: str, kind: str) -> str:
    return fingerprint({"parcel": parcel_id, "trigger": trigger_event_id, "kind": kind})


def reachable(party: Party | None, policy) -> bool:
    return party is not None and choose_channel(party, policy).channel is not None


def _party(party, role: str, *, optional=False) -> Party | None:
    if party is None and optional:
        return None
    if not isinstance(party, Party) or party.role != role:
        raise ValueError(f"A Party with role {role} is required")
    return party


class _Plan:
    def __init__(self, policy, now, parcel_id, trigger, trigger_event_id):
        self.policy, self.now = policy, now
        self.parcel_id, self.trigger, self.trigger_event_id = parcel_id, trigger, trigger_event_id
        self.messages: list[Message] = []
        self.records: list[DecisionRecord] = []

    def record(self, *, outcome, reasons, inputs, operation="notification",
               decision_id="DEC-011", **extra):
        self.records.append(new_record(
            self.policy, now=self.now, operation=operation, decision_id=decision_id,
            outcome=outcome, parcel_id=self.parcel_id,
            trigger={"kind": self.trigger, "event_id": self.trigger_event_id},
            inputs=inputs, reasons=reasons, **extra,
        ))

    def notify(self, kind, party, values, *, inputs, reason, threshold=None,
               human_validation=None, offer=None) -> Message | None:
        audience = party.role
        key = idempotency_key(self.parcel_id, self.trigger_event_id, kind)
        choice = choose_channel(party, self.policy)
        common = {"audience": audience, "threshold": threshold, "idempotency_key": key,
                  "human_validation": human_validation}
        for check in choice.blocked:
            self.record(outcome="blocked", reasons=(check.reason,), channel=None,
                        inputs={**inputs, "kind": kind, "contact": check.masked,
                                "contact_kind": check.kind}, **common)
        if choice.channel is None:
            self.record(outcome="not_notify", reasons=("no_allowlisted_contact",),
                        inputs={**inputs, "kind": kind}, **common)
            return None
        subject, body = self.policy.templates.render(kind, values)
        message_id = fingerprint({"key": key, "channel": choice.channel})[:32]
        options = ()
        if offer is not None:
            options = tuple(option.to_dict(self.policy, number)
                            for number, option in enumerate(offer.options, 1))
        message = Message(
            message_id=message_id, idempotency_key=key, parcel_id=self.parcel_id,
            trigger_event_id=self.trigger_event_id, kind=kind, audience=audience,
            channel=choice.channel, address_masked=choice.masked, subject=subject, body=body,
            created_at=self.now, policy_version=self.policy.policy_version,
            templates_version=self.policy.templates_version, options=options,
            offer_id=offer.offer_id if offer else None, address=choice.address,
        )
        self.messages.append(message)
        self.record(outcome="notify", reasons=(reason,), channel=choice.channel,
                    message_id=message_id,
                    inputs={**inputs, "kind": kind, "contact": choice.masked,
                            "contact_kind": "email" if choice.channel.startswith("email")
                            else "phone"},
                    output={"message_id": message_id, "offer_id": offer.offer_id if offer
                            else None}, **common)
        return message

    def build(self, **extra) -> NotificationPlan:
        return NotificationPlan(self.parcel_id, self.trigger, self.trigger_event_id,
                                tuple(self.messages), tuple(self.records), **extra)


def _choices_block(policy, offer: Offer, *, intro: str, closing: str) -> str:
    fragments = policy.templates
    lines = [fragments.fragment(intro, expires_at=format_datetime_fr(offer.expires_at))]
    for number, option in enumerate(offer.options, 1):
        if option.kind == "new_date":
            lines.append(fragments.fragment("option_new_date", number=number,
                                            date=format_date_fr(option.day)))
        else:
            point = policy.relay_point(option.relay_point_id)
            lines.append(fragments.fragment(
                "option_relay_point", number=number, name=point.name, address=point.address,
                hours=point.opening_hours,
            ))
    lines.append(fragments.fragment("how_to_choose"))
    if offer.access_instructions_requested:
        lines.append(fragments.fragment("access_request"))
    lines.append(fragments.fragment(closing))
    return "\n".join(lines)


def plan_forecast_change(change: ForecastChange, *, recipient: Party, now: datetime,
                         sender: Party | None = None, policy=None, candidate_dates=None,
                         warehouse: str | None = None) -> NotificationPlan:
    """FR-016 / AC-009: a new forecast date goes to the recipient and the sender."""
    policy = policy or default_policy()
    now = require_aware(now, "now")
    recipient = _party(recipient, "recipient")
    sender = _party(sender, "sender", optional=True)
    templates = policy.templates
    if change.reason not in templates.reasons:
        raise ValueError("Unknown forecast change reason code")
    plan = _Plan(policy, now, change.parcel_id, "forecast_change", change.event_id)
    inputs = {"previous_date": change.previous_date, "new_date": change.new_date,
              "reason": change.reason, "incident_id": change.incident_id,
              "decision_ref": change.decision_ref}
    human = None
    if change.validated_by or change.decision_ref:
        human = {"approved": True, "validated_by": mask_identifier(change.validated_by),
                 "decision_ref": change.decision_ref, "incident_id": change.incident_id}
    if change.previous_date == change.new_date:
        plan.record(outcome="not_notify", reasons=("forecast_unchanged",), inputs=inputs,
                    human_validation=human)
        return plan.build()
    if change.previous_date is None and not policy.notify_first_forecast:
        plan.record(outcome="not_notify", reasons=("first_forecast_not_a_change",),
                    inputs=inputs, human_validation=human)
        return plan.build()
    offer, choices = None, ""
    informs_recipient = "recipient" in policy.forecast_notify
    if informs_recipient and policy.forecast_offer and reachable(recipient, policy):
        decision = propose_after_forecast_change(change, now=now, policy=policy,
                                                 candidate_dates=candidate_dates,
                                                 warehouse=warehouse)
        plan.records.append(decision.record)
        offer = decision.offer
        if offer is not None:
            choices = _choices_block(policy, offer, intro="choices_intro_forecast",
                                     closing="no_answer_forecast")
    values = {
        "parcel": change.parcel_id,
        "new_date": format_date_fr(change.new_date),
        "previous_date": (format_date_fr(change.previous_date) if change.previous_date
                          else templates.fragment("unknown_previous_date")),
        "reason": templates.reasons[change.reason],
    }
    if informs_recipient:
        plan.notify("forecast_change.recipient", recipient, {**values, "choices": choices},
                    inputs=inputs, reason="forecast_date_changed", human_validation=human,
                    offer=offer)
    if sender is not None and "sender" in policy.forecast_notify:
        plan.notify("forecast_change.sender", sender, values, inputs=inputs,
                    reason="forecast_date_changed", human_validation=human)
    return plan.build(offer=offer)


def plan_eta_change(change: EtaChange, *, recipient: Party, now: datetime,
                    policy=None) -> NotificationPlan:
    """FR-027 / AC-030: a gap strictly above the threshold, later or earlier, is notified.

    The reference is the last time given to the recipient (or the reference slot), so small
    successive drifts add up instead of being lost; the plan returns the new reference.
    """
    policy = policy or default_policy()
    now = require_aware(now, "now")
    recipient = _party(recipient, "recipient")
    plan = _Plan(policy, now, change.parcel_id, "eta_change", change.event_id)
    threshold = {"eta_minutes": policy.eta_threshold_minutes,
                 "comparison": "strictly_greater",
                 "notify_earlier": policy.notify_earlier_eta}
    inputs = {"reference_eta": change.reference_eta, "new_eta": change.new_eta,
              "fresh": change.fresh}

    def skip(reason):
        plan.record(outcome="not_notify", reasons=(reason,), inputs=inputs,
                    threshold=threshold, audience="recipient")
        return plan.build(reference_eta=change.reference_eta)

    if not change.fresh:
        return skip("eta_not_fresh")
    if change.reference_eta is None:
        return skip("no_reference_eta")
    delta = (change.new_eta - change.reference_eta).total_seconds()
    inputs["delta_minutes"] = round(delta / 60, 2)
    if abs(delta) <= policy.eta_threshold_minutes * 60:
        return skip("within_threshold")
    if delta < 0 and not policy.notify_earlier_eta:
        return skip("earlier_not_notified")
    if "recipient" not in policy.eta_notify:
        return skip("eta_notifications_disabled")
    same_day = paris_date(change.new_eta) == paris_date(change.reference_eta)
    values = {
        "parcel": change.parcel_id,
        "direction": policy.templates.fragment(
            "direction_later" if delta > 0 else "direction_earlier"
        ),
        "new_time": format_time_fr(change.new_eta),
        "new_day": format_date_fr(paris_date(change.new_eta)),
        "previous_time": (format_time_fr(change.reference_eta) if same_day
                          else format_datetime_fr(change.reference_eta)),
    }
    message = plan.notify("eta_change.recipient", recipient, values, inputs=inputs,
                          reason="eta_gap_above_threshold", threshold=threshold)
    return plan.build(reference_eta=change.new_eta if message else change.reference_eta)


def plan_attempt(attempt: AttemptResult, *, recipient: Party, now: datetime,
                 sender: Party | None = None, policy=None, candidate_dates=None,
                 warehouse: str | None = None) -> NotificationPlan:
    """FR-009 / AC-023: after a failed attempt, the outcome table decides who gets what."""
    policy = policy or default_policy()
    now = require_aware(now, "now")
    recipient = _party(recipient, "recipient")
    sender = _party(sender, "sender", optional=True)
    code = attempt.outcome.value
    rule = policy.outcomes[code]
    templates = policy.templates
    plan = _Plan(policy, now, attempt.parcel_id, "attempt", attempt.event_id)
    inputs = {"outcome": code, "attempt_at": attempt.occurred_at}
    if not rule.failure:
        plan.record(outcome="not_notify", reasons=("not_a_failure",), inputs=inputs)
        return plan.build()
    offer, handoff = None, rule.handoff
    if rule.offer and reachable(recipient, policy):
        decision = propose_options(attempt, now=now, policy=policy,
                                   candidate_dates=candidate_dates,
                                   warehouse=warehouse or attempt.warehouse)
        plan.records.append(decision.record)
        offer, handoff = decision.offer, decision.handoff
    else:
        handoff = rule.handoff or "human"
        reason = "recipient_unreachable" if rule.offer else "no_automatic_proposal"
        plan.record(operation="options", decision_id="DEC-010", outcome="handoff",
                    reasons=(reason,), inputs=inputs, output={"handoff": handoff},
                    audience="recipient", requires_human=True)
    values = {
        "parcel": attempt.parcel_id,
        "attempt_date": format_date_fr(paris_date(attempt.occurred_at)),
        "attempt_time": format_time_fr(attempt.occurred_at),
        "outcome": templates.outcomes[code],
    }
    if "recipient" in rule.notify:
        if offer is not None:
            choices = _choices_block(policy, offer, intro="choices_intro_attempt",
                                     closing="no_answer_attempt")
            plan.notify("attempt_options.recipient", recipient, {**values, "choices": choices},
                        inputs=inputs, reason="attempt_failed", offer=offer)
        else:
            step = (templates.next_steps.get(code, {}).get("recipient")
                    or templates.fragment("insufficient_options"))
            plan.notify("attempt_info.recipient", recipient, {**values, "next_step": step},
                        inputs=inputs, reason="attempt_failed")
    if sender is not None and "sender" in rule.notify:
        plan.notify("attempt_info.sender", sender,
                    {**values, "next_step": templates.next_steps[code]["sender"]},
                    inputs=inputs, reason="attempt_failed")
    return plan.build(offer=offer, handoff=handoff)


def plan_choice(result: ChoiceResult, *, recipient: Party, now: datetime,
                sender: Party | None = None, policy=None) -> NotificationPlan:
    """Confirmation to the recipient, minimal information to the sender, and only the chosen
    relay point hears about the parcel (NFR-005)."""
    policy = policy or default_policy()
    now = require_aware(now, "now")
    recipient = _party(recipient, "recipient")
    sender = _party(sender, "sender", optional=True)
    offer = result.offer
    parcel_id = offer.parcel_id if offer else result.record.parcel_id
    trigger_id = result.record.trigger["event_id"]
    plan = _Plan(policy, now, parcel_id, "choice", trigger_id)
    plan.records.append(result.record)
    inputs = {"offer_id": offer.offer_id if offer else None,
              "option_id": result.option.option_id if result.option else None,
              "code": result.code}
    if not result.accepted or result.code == "duplicate":
        reason = "duplicate_choice" if result.accepted else "choice_refused"
        plan.record(outcome="not_notify", reasons=(reason,), inputs=inputs)
        return plan.build(offer=offer)
    option, templates = result.option, policy.templates
    point = None
    if option.kind == "new_date":
        day = format_date_fr(option.day)
        recipient_text = templates.fragment("choice_new_date_recipient", date=day)
        sender_text = templates.fragment("choice_new_date_sender", date=day)
    else:
        point = policy.relay_point(option.relay_point_id)
        recipient_text = templates.fragment("choice_relay_point_recipient", name=point.name,
                                            address=point.address)
        sender_text = templates.fragment("choice_relay_point_sender")
    plan.notify("choice.recipient", recipient,
                {"parcel": parcel_id, "choice": recipient_text}, inputs=inputs,
                reason="choice_recorded")
    if sender is not None and "sender" in policy.choice_notify:
        plan.notify("choice.sender", sender, {"parcel": parcel_id, "choice": sender_text},
                    inputs=inputs, reason="choice_recorded")
    if point is not None and policy.inform_relay_point:
        relay = Party("relay_point", email=point.contact_email, reference=point.id)
        plan.notify("choice.relay_point", relay, {"parcel": parcel_id, "relay": point.name},
                    inputs={**inputs, "relay_point_id": point.id},
                    reason="parcel_entrusted_to_relay_point")
    return plan.build(offer=offer)


def handle_choice(offer, option_id: str, *, recipient: Party, now: datetime,
                  sender: Party | None = None, policy=None,
                  access_instructions: str | None = None,
                  already_chosen: str | None = None) -> tuple[ChoiceResult, NotificationPlan]:
    """Record the recipient's choice (DEC-010) and plan its confirmations (DEC-011)."""
    policy = policy or default_policy()
    result = record_choice(offer, option_id, now=now, policy=policy,
                           access_instructions=access_instructions,
                           already_chosen=already_chosen)
    return result, plan_choice(result, recipient=recipient, sender=sender, now=now,
                               policy=policy)
