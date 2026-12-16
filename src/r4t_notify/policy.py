"""Versioned notification policy (NFR-009): rules are data, changed without touching code.

``policy-v1.json`` holds the allowlist, thresholds, outcome table and fictitious relay
points; ``templates-v1.json`` holds the French texts. Loading is strict: an unknown key,
a missing value, a non-reserved e-mail domain or an inconsistent version raises.
"""

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from types import MappingProxyType

from .recipients import PhoneRules, check_email, email_domain
from .templates import TemplateError, Templates, check_text, fold, parse_templates

POLICY_FILE = Path(__file__).with_name("policy-v1.json")
TEMPLATES_FILE = Path(__file__).with_name("templates-v1.json")
OUTCOMES = (
    "livre", "absent", "refus", "acces_impossible", "adresse_incorrecte",
    "colis_endommage", "autre",
)
OPTION_KINDS = ("new_date", "relay_point")
HANDOFFS = ("support", "human", "return_process")
# RFC 2606 / RFC 6761: names that can never be delegated, so never reach a real mailbox.
RESERVED_TLDS = ("invalid", "test", "example")
_VERSION = re.compile(r"notifications-\d{4}-\d{2}-\d{2}\.v\d+")
_RELAY_ID = re.compile(r"RP-[A-Z]{3}-\d{2}")


class PolicyError(ValueError):
    """The versioned policy is invalid; nothing may be notified with it."""


@dataclass(frozen=True)
class RelayPoint:
    id: str
    city: str
    name: str
    address: str
    opening_hours: str
    contact_email: str = field(repr=False)

    def public(self) -> dict:
        return {
            "id": self.id, "city": self.city, "name": self.name,
            "address": self.address, "opening_hours": self.opening_hours, "fictitious": True,
        }


@dataclass(frozen=True)
class OutcomeRule:
    outcome: str
    failure: bool
    structured_labels: tuple[str, ...]
    legacy_prefixes: tuple[str, ...]
    offer: tuple[str, ...]
    request_access_instructions: bool
    handoff: str | None
    notify: tuple[str, ...]

    def to_dict(self) -> dict:
        return {
            "outcome": self.outcome, "failure": self.failure, "offer": list(self.offer),
            "request_access_instructions": self.request_access_instructions,
            "handoff": self.handoff, "notify": list(self.notify),
        }


@dataclass(frozen=True)
class Policy:
    policy_version: str
    templates_version: str
    status: str
    source: Mapping
    decider: str
    actor: str
    email_domains: tuple[str, ...]
    phone: PhoneRules
    forecast_notify: tuple[str, ...]
    forecast_offer: tuple[str, ...]
    notify_first_forecast: bool
    eta_notify: tuple[str, ...]
    eta_threshold_minutes: int
    notify_earlier_eta: bool
    proposed_dates: int
    relay_points_per_offer: int
    minimum_options: int
    offer_validity_hours: int
    choice_notify: tuple[str, ...]
    inform_relay_point: bool
    access_instructions_max_length: int
    outcomes: Mapping[str, OutcomeRule]
    forbidden_terms: tuple[str, ...]
    warehouse_aliases: Mapping[str, str]
    relay_points: Mapping[str, tuple[RelayPoint, ...]]
    templates: Templates = field(repr=False)

    def relay_point(self, relay_id: str) -> RelayPoint | None:
        for points in self.relay_points.values():
            for point in points:
                if point.id == relay_id:
                    return point
        return None

    def resolve_city(self, warehouse: str | None) -> str | None:
        """Map ``Lyon``, ``Entrepot Lyon``, ``Entrepot test Lyon`` or an alias to a city."""
        if not isinstance(warehouse, str) or not warehouse.strip():
            return None
        key = _city_key(warehouse)
        for alias, city in self.warehouse_aliases.items():
            if _city_key(alias) == key:
                return city
        for prefix in ("entrepot test ", "entrepot "):
            key = key.removeprefix(prefix)
        for city in self.relay_points:
            if _city_key(city) == key:
                return city
        return None

    def thresholds(self) -> dict:
        return {
            "eta_minutes": self.eta_threshold_minutes,
            "eta_comparison": "strictly_greater",
            "proposed_dates": self.proposed_dates,
            "minimum_options": self.minimum_options,
            "offer_validity_hours": self.offer_validity_hours,
        }

    def summary(self) -> dict:
        """Public, contact-free view of the policy (for the tracking page or the jury)."""
        return {
            "policy_version": self.policy_version,
            "templates_version": self.templates_version,
            "status": self.status,
            "decider": self.decider,
            "source": _plain(self.source),
            "allowlist": {"email_domains": list(self.email_domains),
                          "sms_enabled": self.phone.sms_enabled},
            "thresholds": self.thresholds(),
            "notify_earlier_eta": self.notify_earlier_eta,
            "outcomes": {code: rule.to_dict() for code, rule in self.outcomes.items()},
            "relay_points": {
                city: [point.public() for point in points]
                for city, points in self.relay_points.items()
            },
        }


def _plain(value):
    if isinstance(value, Mapping):
        return {key: _plain(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return [_plain(item) for item in value]
    return value


def _city_key(value: str) -> str:
    return " ".join(fold(value).replace("-", " ").split())


def _keys(data, expected: set[str], where: str):
    if not isinstance(data, Mapping):
        raise PolicyError(f"{where}: object required")
    if set(data) != expected:
        raise PolicyError(f"{where}: unexpected or missing keys")


def _text(value, where: str, *, limit: int = 300) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise PolicyError(f"{where}: non-empty text required")
    return value


def _flag(value, where: str) -> bool:
    if not isinstance(value, bool):
        raise PolicyError(f"{where}: boolean required")
    return value


def _integer(value, where: str, low: int, high: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise PolicyError(f"{where}: integer between {low} and {high} required")
    return value


def _choices(value, allowed, where: str, *, unique=True) -> tuple[str, ...]:
    if not isinstance(value, list) or any(item not in allowed for item in value):
        raise PolicyError(f"{where}: unsupported value")
    if unique and len(set(value)) != len(value):
        raise PolicyError(f"{where}: duplicate value")
    return tuple(value)


def _texts(value, where: str) -> tuple[str, ...]:
    if not isinstance(value, list):
        raise PolicyError(f"{where}: list required")
    return tuple(_text(item, where, limit=80) for item in value)


def _reserved_domain(domain) -> str:
    if not isinstance(domain, str) or email_domain(f"x@{domain}") != domain:
        raise PolicyError("allowlist: lower-case, well-formed domains required")
    if domain.rsplit(".", 1)[-1] not in RESERVED_TLDS:
        raise PolicyError(
            "allowlist: only names reserved by RFC 2606/6761 (.invalid, .test, .example) "
            "are accepted, so that no real mailbox can ever be targeted"
        )
    return domain


def _phone_rules(data) -> PhoneRules:
    _keys(data, {"sms_enabled", "country_code", "national_digits", "fictitious_prefixes"},
          "allowlist.phone")
    code = data["country_code"]
    if not isinstance(code, str) or not re.fullmatch(r"\+[1-9]\d{0,2}", code):
        raise PolicyError("allowlist.phone.country_code: +<digits> required")
    digits = _integer(data["national_digits"], "allowlist.phone.national_digits", 6, 12)
    prefixes = data["fictitious_prefixes"]
    if not isinstance(prefixes, list) or any(
        not isinstance(p, str) or not re.fullmatch(r"\d{1,8}", p) or len(p) >= digits
        for p in prefixes
    ):
        raise PolicyError("allowlist.phone.fictitious_prefixes: digit prefixes required")
    return PhoneRules(_flag(data["sms_enabled"], "allowlist.phone.sms_enabled"), code, digits,
                      tuple(prefixes))


def _outcome(code: str, data) -> OutcomeRule:
    where = f"outcomes.{code}"
    _keys(data, {
        "failure", "structured_labels", "legacy_prefixes", "offer",
        "request_access_instructions", "handoff", "notify",
    }, where)
    failure = _flag(data["failure"], f"{where}.failure")
    offer = _choices(data["offer"], OPTION_KINDS, f"{where}.offer")
    handoff = data["handoff"]
    if handoff is not None and handoff not in HANDOFFS:
        raise PolicyError(f"{where}.handoff: unsupported value")
    notify = _choices(data["notify"], ("recipient", "sender"), f"{where}.notify")
    access = _flag(data["request_access_instructions"], f"{where}.request_access_instructions")
    if not failure and (offer or notify or handoff or access):
        raise PolicyError(f"{where}: a successful delivery triggers no proposal")
    if failure and not offer and handoff is None:
        raise PolicyError(f"{where}: a failure without proposal needs a human handoff")
    if offer and "recipient" not in notify:
        raise PolicyError(f"{where}: options are proposed to the recipient, who chooses")
    if access and "new_date" not in offer:
        raise PolicyError(f"{where}: access instructions go with a new date")
    return OutcomeRule(
        outcome=code, failure=failure,
        structured_labels=_texts(data["structured_labels"], f"{where}.structured_labels"),
        legacy_prefixes=_texts(data["legacy_prefixes"], f"{where}.legacy_prefixes"),
        offer=offer, request_access_instructions=access, handoff=handoff, notify=notify,
    )


def _relay_points(data, domains) -> dict[str, tuple[RelayPoint, ...]]:
    if not isinstance(data, Mapping) or not data:
        raise PolicyError("relay_points: object required")
    result, seen = {}, set()
    for city, points in data.items():
        _text(city, "relay_points city", limit=80)
        if not isinstance(points, list) or not points:
            raise PolicyError(f"relay_points.{city}: list required")
        parsed = []
        for raw in points:
            _keys(raw, {"id", "fictitious", "name", "address", "opening_hours", "contact_email"},
                  f"relay_points.{city}")
            if raw["fictitious"] is not True:
                raise PolicyError(f"relay_points.{city}: only fictitious relay points are allowed")
            relay_id = raw["id"]
            if not isinstance(relay_id, str) or not _RELAY_ID.fullmatch(relay_id):
                raise PolicyError(f"relay_points.{city}: identifier RP-XXX-00 required")
            if relay_id in seen:
                raise PolicyError(f"relay_points.{city}: duplicate identifier")
            seen.add(relay_id)
            name = _text(raw["name"], relay_id, limit=80)
            address = _text(raw["address"], relay_id, limit=160)
            if "fictif" not in fold(name) or "fictif" not in fold(address):
                raise PolicyError(f"relay_points.{city}: name and address must say fictif")
            if not check_email(raw["contact_email"], domains).allowed:
                raise PolicyError(f"relay_points.{city}: contact outside the allowlist")
            parsed.append(RelayPoint(
                id=relay_id, city=city, name=name, address=address,
                opening_hours=_text(raw["opening_hours"], relay_id, limit=120),
                contact_email=raw["contact_email"],
            ))
        result[city] = tuple(parsed)
    return result


def parse_policy(data, templates_data) -> "Policy":
    _keys(data, {
        "policy_version", "templates_version", "status", "source", "decider", "actor",
        "allowlist", "forecast_change", "eta_change", "options", "choice", "outcomes",
        "forbidden_terms", "warehouse_aliases", "relay_points",
    }, "policy")
    version = data["policy_version"]
    if not isinstance(version, str) or not _VERSION.fullmatch(version):
        raise PolicyError("policy_version: notifications-YYYY-MM-DD.vN required")
    if data["decider"] != "rule":
        raise PolicyError("decider: DEC-010 and DEC-011 are decided by a rule")
    actor = _text(data["actor"], "actor", limit=80)
    if not actor.startswith("service:"):
        raise PolicyError("actor: a service identity is required")
    source = data["source"]
    _keys(source, {"document", "parameters", "requirements", "decisions", "non_functional",
                   "acceptance"}, "source")
    _text(source["document"], "source.document")
    _text(source["parameters"], "source.parameters")
    for key in ("requirements", "decisions", "non_functional", "acceptance"):
        if not isinstance(source[key], list) or not all(
            isinstance(item, str) and re.fullmatch(r"(FR|DEC|NFR|AC)-\d{3}", item)
            for item in source[key]
        ):
            raise PolicyError(f"source.{key}: specification identifiers required")
    allowlist = data["allowlist"]
    _keys(allowlist, {"email_domains", "phone"}, "allowlist")
    domains = allowlist["email_domains"]
    if not isinstance(domains, list) or not domains:
        raise PolicyError("allowlist.email_domains: non-empty list of unique domains required")
    domains = tuple(_reserved_domain(domain) for domain in domains)
    if len(set(domains)) != len(domains):
        raise PolicyError("allowlist.email_domains: non-empty list of unique domains required")
    phone = _phone_rules(allowlist["phone"])
    forecast = data["forecast_change"]
    _keys(forecast, {"notify", "offer", "notify_first_forecast"}, "forecast_change")
    eta = data["eta_change"]
    _keys(eta, {"notify", "threshold_minutes", "notify_earlier"}, "eta_change")
    options = data["options"]
    _keys(options, {"proposed_dates", "relay_points_per_offer", "minimum_options",
                    "offer_validity_hours"}, "options")
    choice = data["choice"]
    _keys(choice, {"notify", "inform_relay_point", "access_instructions_max_length"}, "choice")
    outcomes_data = data["outcomes"]
    _keys(outcomes_data, set(OUTCOMES), "outcomes")
    outcomes = {code: _outcome(code, outcomes_data[code]) for code in OUTCOMES}
    labels = [(fold(label), code) for code, rule in outcomes.items()
              for label in rule.structured_labels]
    prefixes = [(fold(prefix), code) for code, rule in outcomes.items()
                for prefix in rule.legacy_prefixes]
    if len({label for label, _ in labels}) != len(labels):
        raise PolicyError("outcomes: a structured label maps to two outcomes")
    for prefix, code in prefixes:
        if any(other != code and (prefix.startswith(p) or p.startswith(prefix))
               for p, other in prefixes):
            raise PolicyError("outcomes: ambiguous legacy comment prefixes")
    terms = data["forbidden_terms"]
    if not isinstance(terms, list) or not terms:
        raise PolicyError("forbidden_terms: non-empty list required")
    forbidden = tuple(_text(term, "forbidden_terms", limit=40) for term in terms)
    relay_points = _relay_points(data["relay_points"], domains)
    aliases = data["warehouse_aliases"]
    if not isinstance(aliases, Mapping) or any(
        not isinstance(key, str) or not key.strip() or city not in relay_points
        for key, city in aliases.items()
    ):
        raise PolicyError("warehouse_aliases: each alias must name a relay point city")
    for points in relay_points.values():
        for point in points:
            for text in (point.name, point.address, point.opening_hours):
                try:
                    check_text(text, forbidden, where=point.id)
                except TemplateError as exc:
                    raise PolicyError(str(exc)) from exc
    try:
        templates = parse_templates(templates_data, forbidden_terms=forbidden, outcomes=OUTCOMES)
    except TemplateError as exc:
        raise PolicyError(f"templates: {exc}") from exc
    if templates.version != data["templates_version"]:
        raise PolicyError("templates_version: the policy and the templates file disagree")
    for code, rule in outcomes.items():
        for audience in rule.notify:
            if audience == "recipient" and rule.offer:
                continue
            if audience not in templates.next_steps.get(code, {}):
                raise PolicyError(f"outcomes.{code}: no next-step text for the {audience}")
    policy = Policy(
        policy_version=version,
        templates_version=data["templates_version"],
        status=_text(data["status"], "status"),
        source=MappingProxyType({key: tuple(value) if isinstance(value, list) else value
                                 for key, value in source.items()}),
        decider="rule",
        actor=actor,
        email_domains=domains,
        phone=phone,
        forecast_notify=_choices(forecast["notify"], ("recipient", "sender"),
                                 "forecast_change.notify"),
        forecast_offer=_choices(forecast["offer"], OPTION_KINDS, "forecast_change.offer"),
        notify_first_forecast=_flag(forecast["notify_first_forecast"],
                                    "forecast_change.notify_first_forecast"),
        eta_notify=_choices(eta["notify"], ("recipient",), "eta_change.notify"),
        eta_threshold_minutes=_integer(eta["threshold_minutes"], "eta_change.threshold_minutes",
                                       1, 240),
        notify_earlier_eta=_flag(eta["notify_earlier"], "eta_change.notify_earlier"),
        proposed_dates=_integer(options["proposed_dates"], "options.proposed_dates", 1, 10),
        relay_points_per_offer=_integer(options["relay_points_per_offer"],
                                        "options.relay_points_per_offer", 0, 10),
        minimum_options=_integer(options["minimum_options"], "options.minimum_options", 1, 10),
        offer_validity_hours=_integer(options["offer_validity_hours"],
                                      "options.offer_validity_hours", 1, 24 * 14),
        choice_notify=_choices(choice["notify"], ("recipient", "sender"), "choice.notify"),
        inform_relay_point=_flag(choice["inform_relay_point"], "choice.inform_relay_point"),
        access_instructions_max_length=_integer(
            choice["access_instructions_max_length"], "choice.access_instructions_max_length",
            20, 1000,
        ),
        outcomes=MappingProxyType(outcomes),
        forbidden_terms=forbidden,
        warehouse_aliases=MappingProxyType(dict(aliases)),
        relay_points=MappingProxyType(relay_points),
        templates=templates,
    )
    if "recipient" not in policy.choice_notify:
        raise PolicyError("choice.notify: the recipient always receives the confirmation")
    if policy.forecast_offer and "recipient" not in policy.forecast_notify:
        raise PolicyError("forecast_change.offer: options are proposed to the recipient")
    if policy.minimum_options > policy.proposed_dates + policy.relay_points_per_offer:
        raise PolicyError("options.minimum_options: unreachable with the configured counts")
    return policy


def load_policy(path=None, templates_path=None) -> Policy:
    """Load a versioned policy; an invalid or missing file raises (fail closed)."""
    policy_file = Path(path) if path is not None else POLICY_FILE
    templates_file = Path(templates_path) if templates_path is not None else TEMPLATES_FILE
    with policy_file.open(encoding="utf-8") as stream:
        data = json.load(stream)
    with templates_file.open(encoding="utf-8") as stream:
        templates_data = json.load(stream)
    return parse_policy(data, templates_data)


@lru_cache(maxsize=1)
def default_policy() -> Policy:
    return load_policy()
