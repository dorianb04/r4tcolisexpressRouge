"""Contact validation, masking and channel choice, deny by default (NFR-006, AC-019).

Only e-mail addresses whose domain is exactly on the versioned allowlist, and phone numbers
in versioned fictitious ranges, are usable. Nothing is normalised silently: whitespace,
non-ASCII characters, quoted local parts, a trailing dot or several "@" make an address
malformed, hence blocked. Clear contact points never appear in repr, records or files.
"""

import re
from dataclasses import dataclass, field

EMAIL_CHANNEL = "email-simulated"
SMS_CHANNEL = "sms-simulated"
ROLES = ("recipient", "sender", "relay_point")

_LOCAL_PART = re.compile(
    r"[A-Za-z0-9!#$%&'*+/=?^_`{|}~-]+(?:\.[A-Za-z0-9!#$%&'*+/=?^_`{|}~-]+)*"
)
_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
_PHONE_SEPARATORS = re.compile(r"[ .-]")


@dataclass(frozen=True)
class Party:
    """A party to inform. Contact points stay out of repr so they never reach logs."""

    role: str
    email: str | None = field(default=None, repr=False)
    phone: str | None = field(default=None, repr=False)
    reference: str | None = None

    def __post_init__(self):
        if self.role not in ROLES:
            raise ValueError("Unsupported party role")
        for name in ("email", "phone"):
            value = getattr(self, name)
            if value is not None and not isinstance(value, str):
                raise TypeError(f"Party {name} must be a string or None")


@dataclass(frozen=True)
class PhoneRules:
    sms_enabled: bool
    country_code: str
    national_digits: int
    fictitious_prefixes: tuple[str, ...]


@dataclass(frozen=True)
class ContactCheck:
    kind: str
    allowed: bool
    reason: str
    masked: str
    value: str | None = field(default=None, repr=False)

    def to_dict(self) -> dict:
        return {
            "kind": self.kind, "allowed": self.allowed,
            "reason": self.reason, "masked": self.masked,
        }


@dataclass(frozen=True)
class ChannelChoice:
    channel: str | None
    masked: str | None
    checks: tuple[ContactCheck, ...]
    address: str | None = field(default=None, repr=False)

    @property
    def blocked(self) -> tuple[ContactCheck, ...]:
        """Contact points that exist but were refused: each one is journaled."""
        return tuple(c for c in self.checks if not c.allowed and c.reason != "missing")


def email_domain(value) -> str | None:
    """Lower-case domain of a strictly well-formed ASCII address, otherwise None."""
    if not isinstance(value, str) or len(value) > 254 or not value.isascii():
        return None
    if value.count("@") != 1:
        return None
    local, _, domain = value.partition("@")
    if len(local) > 64 or not _LOCAL_PART.fullmatch(local):
        return None
    domain = domain.lower()
    labels = domain.split(".")
    if len(labels) < 2 or not all(_LABEL.fullmatch(label) for label in labels):
        return None
    return domain


def mask_email(value) -> str:
    """``jeanne@example.invalid`` becomes ``j***@example.invalid``; malformed gives ``***``."""
    domain = email_domain(value)
    if domain is None:
        return "***"
    first = value[0]
    return f"{first if first.isalnum() else '*'}***@{domain}"


def check_email(value, allowed_domains) -> ContactCheck:
    if value is None or value == "":
        return ContactCheck("email", False, "missing", "")
    domain = email_domain(value)
    if domain is None:
        return ContactCheck("email", False, "malformed", "***")
    if domain not in allowed_domains:
        return ContactCheck("email", False, "domain_not_allowlisted", mask_email(value))
    return ContactCheck("email", True, "allowlisted", mask_email(value), value)


def national_number(value, rules: PhoneRules) -> str | None:
    """National significant number of a French-format phone, otherwise None."""
    if not isinstance(value, str) or len(value) > 32 or not value.isascii():
        return None
    compact = _PHONE_SEPARATORS.sub("", value)
    international = "00" + rules.country_code.removeprefix("+")
    if compact.startswith(rules.country_code):
        rest = compact[len(rules.country_code):]
    elif compact.startswith(international):
        rest = compact[len(international):]
    elif compact.startswith("0") and len(compact) == rules.national_digits + 1:
        rest = compact[1:]
    else:
        return None
    if len(rest) != rules.national_digits or not rest.isdigit():
        return None
    return rest


def mask_phone(value, rules: PhoneRules) -> str:
    number = national_number(value, rules)
    if number is None:
        return "***"
    return f"{rules.country_code}{'*' * (len(number) - 2)}{number[-2:]}"


def check_phone(value, rules: PhoneRules) -> ContactCheck:
    if value is None or value == "":
        return ContactCheck("phone", False, "missing", "")
    number = national_number(value, rules)
    if number is None:
        return ContactCheck("phone", False, "malformed", "***")
    masked = mask_phone(value, rules)
    if not rules.sms_enabled:
        return ContactCheck("phone", False, "sms_disabled", masked)
    if not number.startswith(rules.fictitious_prefixes):
        return ContactCheck("phone", False, "number_not_fictitious", masked)
    return ContactCheck("phone", True, "allowlisted", masked, rules.country_code + number)


def choose_channel(party: Party, policy) -> ChannelChoice:
    """Simulated e-mail first; simulated SMS only when no usable e-mail and a fictitious number.

    One channel per party and event, so a single event never produces two messages.
    """
    email = check_email(party.email, policy.email_domains)
    if email.allowed:
        return ChannelChoice(EMAIL_CHANNEL, email.masked, (email,), email.value)
    phone = check_phone(party.phone, policy.phone)
    checks = (email, phone)
    if phone.allowed:
        return ChannelChoice(SMS_CHANNEL, phone.masked, checks, phone.value)
    return ChannelChoice(None, None, checks)


def mask_identifier(value: str | None) -> str | None:
    """Internal identities are kept for NFR-008, but an e-mail-like identity is masked."""
    if value is None:
        return None
    return mask_email(value) if "@" in value else value
