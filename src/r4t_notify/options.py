"""DEC-010: options proposed to the recipient and recording of the recipient's choice.

The rule proposes, the recipient chooses: the system never picks an option on their behalf.
New dates come from the caller, as a list or as a callable ``(after, count) -> dates`` so a
working-day calendar (``r4t_rules``) can be plugged in later. Relay points come from the
versioned, fictitious list of the policy.
"""

import itertools
import unicodedata
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from .events import AttemptResult, ForecastChange, identifier
from .journal import DecisionRecord, fingerprint, new_record
from .paristime import format_date_fr, format_datetime_fr, paris_date, require_aware
from .policy import default_policy

CandidateDates = Iterable[date] | Callable[[date, int], Iterable[date]] | None
_MAX_CANDIDATES = 366


class OfferUnrecognised(ValueError):
    """The offer sent back does not match the one computed (altered or foreign)."""


@dataclass(frozen=True)
class Option:
    option_id: str
    kind: str
    day: date | None = None
    relay_point_id: str | None = None

    def to_dict(self, policy=None, number: int | None = None) -> dict:
        data = {
            "option_id": self.option_id,
            "kind": self.kind,
            "date": self.day.isoformat() if self.day else None,
            "relay_point_id": self.relay_point_id,
        }
        if number is not None:
            data["number"] = number
        if policy is not None:
            data["label"] = option_label(self, policy)
            point = policy.relay_point(self.relay_point_id) if self.relay_point_id else None
            data["relay_point"] = point.public() if point else None
        return data


@dataclass(frozen=True)
class Offer:
    offer_id: str
    parcel_id: str
    trigger: str
    trigger_event_id: str
    outcome: str | None
    options: tuple[Option, ...]
    created_at: datetime
    expires_at: datetime
    policy_version: str
    access_instructions_requested: bool

    def option(self, option_id) -> Option | None:
        return next((item for item in self.options if item.option_id == option_id), None)

    def to_dict(self, policy=None) -> dict:
        return {
            "offer_id": self.offer_id,
            "parcel_id": self.parcel_id,
            "trigger": self.trigger,
            "trigger_event_id": self.trigger_event_id,
            "outcome": self.outcome,
            "options": [
                option.to_dict(policy, number) for number, option in enumerate(self.options, 1)
            ],
            "created_at": self.created_at.isoformat(),
            "expires_at": self.expires_at.isoformat(),
            "policy_version": self.policy_version,
            "access_instructions_requested": self.access_instructions_requested,
        }


def _digest(parcel_id, trigger, trigger_event_id, outcome, options, created_at, expires_at,
            policy_version, access) -> str:
    return fingerprint({
        "parcel_id": parcel_id, "trigger": trigger, "trigger_event_id": trigger_event_id,
        "outcome": outcome, "options": [option.to_dict() for option in options],
        "created_at": created_at.isoformat(), "expires_at": expires_at.isoformat(),
        "policy_version": policy_version, "access": access,
    })[:32]


def make_offer(*, parcel_id, trigger, trigger_event_id, outcome, options, created_at,
               expires_at, policy_version, access_instructions_requested) -> Offer:
    offer_id = _digest(parcel_id, trigger, trigger_event_id, outcome, options, created_at,
                       expires_at, policy_version, access_instructions_requested)
    return Offer(offer_id, parcel_id, trigger, trigger_event_id, outcome, tuple(options),
                 created_at, expires_at, policy_version, access_instructions_requested)


def offer_from_dict(data) -> Offer:
    """Rebuild an offer returned by a stateless client; any alteration is detected.

    The digest detects accidental or casual tampering only: the host service, which
    authenticates the recipient, must keep its own copy of the offers it issued.
    """
    try:
        options = []
        for raw in data["options"]:
            kind = raw["kind"]
            if kind == "new_date":
                option = Option(raw["option_id"], kind, day=date.fromisoformat(raw["date"]))
            elif kind == "relay_point":
                option = Option(raw["option_id"], kind, relay_point_id=raw["relay_point_id"])
            else:
                raise OfferUnrecognised("unsupported option kind")
            if option.option_id != _option_id(option):
                raise OfferUnrecognised("option identifier mismatch")
            options.append(option)
        offer = make_offer(
            parcel_id=identifier(data["parcel_id"], "parcel_id"),
            trigger=data["trigger"],
            trigger_event_id=identifier(data["trigger_event_id"], "trigger_event_id"),
            outcome=data["outcome"],
            options=tuple(options),
            created_at=require_aware(datetime.fromisoformat(data["created_at"])),
            expires_at=require_aware(datetime.fromisoformat(data["expires_at"])),
            policy_version=data["policy_version"],
            access_instructions_requested=data["access_instructions_requested"] is True,
        )
    except OfferUnrecognised:
        raise
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        raise OfferUnrecognised("malformed offer") from exc
    if offer.offer_id != data.get("offer_id"):
        raise OfferUnrecognised("offer digest mismatch")
    return offer


def _option_id(option: Option) -> str:
    if option.kind == "new_date":
        return f"date-{option.day.isoformat()}"
    return f"relay-{option.relay_point_id}"


def option_label(option: Option, policy) -> str:
    templates = policy.templates
    if option.kind == "new_date":
        return templates.fragment("label_new_date", date=format_date_fr(option.day))
    point = policy.relay_point(option.relay_point_id)
    if point is None:
        raise ValueError("Unknown relay point")
    return templates.fragment("label_relay_point", name=point.name, address=point.address)


def resolve_candidate_dates(source: CandidateDates, *, after: date, count: int) -> tuple[date, ...]:
    """Up to ``count`` distinct dates strictly after ``after``, in calendar order."""
    if source is None or count <= 0:
        return ()
    raw = source(after, count) if callable(source) else source
    if isinstance(raw, (str, bytes)) or not isinstance(raw, Iterable):
        raise TypeError("Candidate dates must be an iterable of dates")
    dates = set()
    for item in itertools.islice(raw, _MAX_CANDIDATES):
        if isinstance(item, datetime) or not isinstance(item, date):
            raise TypeError("Candidate dates must be calendar dates, not datetimes")
        dates.add(item)
    return tuple(sorted(item for item in dates if item > after))[:count]


def build_options(policy, *, kinds, after: date, candidate_dates: CandidateDates,
                  warehouse: str | None, exclude: date | None = None) -> tuple[Option, ...]:
    options = []
    if "new_date" in kinds:
        dates = resolve_candidate_dates(candidate_dates, after=after,
                                        count=policy.proposed_dates + 1)
        for item in [d for d in dates if d != exclude][:policy.proposed_dates]:
            options.append(Option(f"date-{item.isoformat()}", "new_date", day=item))
    if "relay_point" in kinds:
        city = policy.resolve_city(warehouse)
        points = policy.relay_points.get(city, ()) if city else ()
        for point in points[:policy.relay_points_per_offer]:
            options.append(Option(f"relay-{point.id}", "relay_point", relay_point_id=point.id))
    return tuple(options)


@dataclass(frozen=True)
class OptionsDecision:
    offer: Offer | None
    record: DecisionRecord
    handoff: str | None = None


def _propose(policy, *, now, parcel_id, trigger, trigger_event_id, outcome, kinds, access,
             after, exclude, candidate_dates, warehouse, handoff_when_short) -> OptionsDecision:
    options = build_options(policy, kinds=kinds, after=after, candidate_dates=candidate_dates,
                            warehouse=warehouse, exclude=exclude)
    trigger_info = {"kind": trigger, "event_id": trigger_event_id}
    city = policy.resolve_city(warehouse)
    inputs = {
        "outcome": outcome, "option_kinds": list(kinds), "after": after,
        "city": city, "candidate_dates": [o.day for o in options if o.day],
    }
    threshold = {"minimum_options": policy.minimum_options,
                 "proposed_dates": policy.proposed_dates,
                 "relay_points_per_offer": policy.relay_points_per_offer}
    if len(options) < policy.minimum_options:
        handoff = "human" if handoff_when_short else None
        record = new_record(
            policy, now=now, operation="options", decision_id="DEC-010",
            outcome="handoff" if handoff else "not_proposed", parcel_id=parcel_id,
            trigger=trigger_info, inputs=inputs, output={"options": len(options)},
            reasons=("insufficient_options",), threshold=threshold, audience="recipient",
            requires_human=handoff is not None,
        )
        return OptionsDecision(None, record, handoff)
    expires_at = now + timedelta(hours=policy.offer_validity_hours)
    offer = make_offer(
        parcel_id=parcel_id, trigger=trigger, trigger_event_id=trigger_event_id,
        outcome=outcome, options=options, created_at=now, expires_at=expires_at,
        policy_version=policy.policy_version, access_instructions_requested=access,
    )
    record = new_record(
        policy, now=now, operation="options", decision_id="DEC-010",
        outcome="options_proposed", parcel_id=parcel_id, trigger=trigger_info, inputs=inputs,
        output={"offer_id": offer.offer_id, "options": [o.option_id for o in options],
                "expires_at": expires_at, "access_instructions_requested": access},
        reasons=("recipient_chooses",), threshold=threshold, audience="recipient",
    )
    return OptionsDecision(offer, record)


def propose_options(attempt: AttemptResult, *, now: datetime, policy=None,
                    candidate_dates: CandidateDates = None,
                    warehouse: str | None = None) -> OptionsDecision:
    """Options after a failed attempt, per the versioned outcome table."""
    policy = policy or default_policy()
    now = require_aware(now, "now")
    rule = policy.outcomes[attempt.outcome.value]
    trigger_info = {"kind": "attempt", "event_id": attempt.event_id}
    if not rule.failure or not rule.offer:
        reason = "not_a_failure" if not rule.failure else "no_automatic_proposal"
        record = new_record(
            policy, now=now, operation="options", decision_id="DEC-010",
            outcome="handoff" if rule.handoff else "not_proposed", parcel_id=attempt.parcel_id,
            trigger=trigger_info, inputs={"outcome": attempt.outcome.value},
            output={"handoff": rule.handoff}, reasons=(reason,), audience="recipient",
            requires_human=rule.handoff is not None,
        )
        return OptionsDecision(None, record, rule.handoff)
    after = max(paris_date(attempt.occurred_at), paris_date(now))
    return _propose(
        policy, now=now, parcel_id=attempt.parcel_id, trigger="attempt",
        trigger_event_id=attempt.event_id, outcome=attempt.outcome.value, kinds=rule.offer,
        access=rule.request_access_instructions, after=after, exclude=None,
        candidate_dates=candidate_dates, warehouse=warehouse or attempt.warehouse,
        handoff_when_short=True,
    )


def propose_after_forecast_change(change: ForecastChange, *, now: datetime, policy=None,
                                  candidate_dates: CandidateDates = None,
                                  warehouse: str | None = None) -> OptionsDecision:
    """Alternatives to a new forecast date; without enough options the new date stands."""
    policy = policy or default_policy()
    now = require_aware(now, "now")
    return _propose(
        policy, now=now, parcel_id=change.parcel_id, trigger="forecast_change",
        trigger_event_id=change.event_id, outcome=None, kinds=policy.forecast_offer,
        access=False, after=paris_date(now), exclude=change.new_date,
        candidate_dates=candidate_dates, warehouse=warehouse, handoff_when_short=False,
    )


@dataclass(frozen=True)
class ChoiceResult:
    accepted: bool
    code: str
    message: str
    offer: Offer | None
    option: Option | None
    record: DecisionRecord
    access_instructions: str | None = field(default=None, repr=False)

    def to_dict(self, policy=None) -> dict:
        return {
            "accepted": self.accepted,
            "code": self.code,
            "message": self.message,
            "offer_id": self.offer.offer_id if self.offer else None,
            "option": self.option.to_dict(policy) if self.option else None,
            "access_instructions": self.access_instructions,
            "record": self.record.to_record(),
        }


def _clean_instructions(value, limit: int) -> str | None:
    text = value.strip() if isinstance(value, str) else None
    if not text or len(text) > limit:
        return None
    if any(c != "\n" and unicodedata.category(c) in {"Cc", "Cf", "Co", "Cs"} for c in text):
        return None
    return text


def record_choice(offer, option_id: str, *, now: datetime, policy=None,
                  access_instructions: str | None = None,
                  already_chosen: str | None = None) -> ChoiceResult:
    """Validate and trace the recipient's choice; a refusal is traced too, with its reason.

    ``offer`` is an ``Offer`` or the dictionary returned earlier by ``Offer.to_dict``.
    ``already_chosen`` is the option already recorded for this offer, if any: the same
    option again is an idempotent duplicate, another one is refused.
    """
    policy = policy or default_policy()
    now = require_aware(now, "now")
    fragments = policy.templates

    def done(code, *, accepted=False, chosen=None, offer_obj=None, instructions=None,
             **values):
        message = fragments.fragment(f"response_{code}", **values)
        parcel_id = offer_obj.parcel_id if offer_obj else "inconnu"
        inputs = {
            "offer_id": offer_obj.offer_id if offer_obj else None,
            "option_id": option_id if isinstance(option_id, str) else None,
            "access_instructions_provided": access_instructions is not None,
        }
        if instructions:
            inputs["access_instructions_sha256"] = fingerprint(instructions)
        output = {"accepted": accepted, "code": code}
        if chosen is not None:
            output.update(chosen.to_dict())
        record = new_record(
            policy, now=now, operation="choice", decision_id="DEC-010",
            outcome="choice_recorded" if accepted else "choice_refused",
            parcel_id=parcel_id,
            trigger={"kind": "choice", "event_id": f"choice-{inputs['offer_id']}"},
            inputs=inputs, output=output, reasons=(code,), audience="recipient",
        )
        return ChoiceResult(accepted, code, message, offer_obj, chosen, record,
                            instructions if accepted else None)

    try:
        offer = offer if isinstance(offer, Offer) else offer_from_dict(offer)
    except OfferUnrecognised:
        return done("offer_unrecognised")
    if not isinstance(option_id, str):
        return done("unknown_option", offer_obj=offer)
    chosen = offer.option(option_id)
    if already_chosen is not None:
        if already_chosen == option_id and chosen is not None:
            return done("duplicate", accepted=True, chosen=chosen, offer_obj=offer,
                        choice=option_label(chosen, policy))
        return done("already_chosen", offer_obj=offer)
    if now >= offer.expires_at:
        return done("offer_expired", offer_obj=offer,
                    expires_at=format_datetime_fr(offer.expires_at))
    if chosen is None:
        return done("unknown_option", offer_obj=offer)
    if chosen.kind == "new_date" and chosen.day <= paris_date(now):
        return done("date_expired", offer_obj=offer)
    if chosen.kind == "relay_point" and policy.relay_point(chosen.relay_point_id) is None:
        return done("relay_unavailable", offer_obj=offer)
    instructions = None
    if access_instructions is not None:
        if chosen.kind != "new_date":
            return done("instructions_not_applicable", offer_obj=offer)
        instructions = _clean_instructions(access_instructions,
                                           policy.access_instructions_max_length)
        if instructions is None:
            return done("invalid_instructions", offer_obj=offer,
                        max_length=policy.access_instructions_max_length)
    return done("recorded", accepted=True, chosen=chosen, offer_obj=offer,
                instructions=instructions, choice=option_label(chosen, policy))

