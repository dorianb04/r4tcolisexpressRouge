"""Versioned French message templates: plain text, accessible, never a compensation promise.

Texts live in ``templates-v1.json`` (NFR-009). The code only fixes which placeholders each
template may use, and which ones it must keep (the new date, the new time, the options).
Values inserted come from controlled vocabularies, never from free text: no driver name,
no position and no incident description can reach a message (NFR-007).
"""

import re
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass
from string import Template
from types import MappingProxyType

MESSAGE_PLACEHOLDERS = {
    "forecast_change.recipient": {"parcel", "new_date", "previous_date", "reason", "choices"},
    "forecast_change.sender": {"parcel", "new_date", "previous_date", "reason"},
    "eta_change.recipient": {"parcel", "direction", "new_time", "new_day", "previous_time"},
    "attempt_options.recipient": {"parcel", "attempt_date", "attempt_time", "outcome", "choices"},
    "attempt_info.recipient": {"parcel", "attempt_date", "attempt_time", "outcome", "next_step"},
    "attempt_info.sender": {"parcel", "attempt_date", "outcome", "next_step"},
    "choice.recipient": {"parcel", "choice"},
    "choice.sender": {"parcel", "choice"},
    "choice.relay_point": {"parcel", "relay"},
}
REQUIRED_PLACEHOLDERS = {
    "forecast_change.recipient": {"parcel", "new_date", "choices"},
    "forecast_change.sender": {"parcel", "new_date"},
    "eta_change.recipient": {"parcel", "new_time"},
    "attempt_options.recipient": {"parcel", "choices"},
    "attempt_info.recipient": {"parcel", "next_step"},
    "attempt_info.sender": {"parcel", "next_step"},
    "choice.recipient": {"parcel", "choice"},
    "choice.sender": {"parcel", "choice"},
    "choice.relay_point": {"parcel", "relay"},
}
FRAGMENT_PLACEHOLDERS = {
    "choices_intro_attempt": {"expires_at"},
    "choices_intro_forecast": {"expires_at"},
    "option_new_date": {"number", "date"},
    "option_relay_point": {"number", "name", "address", "hours"},
    "how_to_choose": set(),
    "access_request": set(),
    "no_answer_attempt": set(),
    "no_answer_forecast": set(),
    "insufficient_options": set(),
    "direction_later": set(),
    "direction_earlier": set(),
    "unknown_previous_date": set(),
    "choice_new_date_recipient": {"date"},
    "choice_relay_point_recipient": {"name", "address"},
    "choice_new_date_sender": {"date"},
    "choice_relay_point_sender": set(),
    "label_new_date": {"date"},
    "label_relay_point": {"name", "address"},
    "response_recorded": {"choice"},
    "response_duplicate": {"choice"},
    "response_offer_unrecognised": set(),
    "response_offer_expired": {"expires_at"},
    "response_unknown_option": set(),
    "response_date_expired": set(),
    "response_relay_unavailable": set(),
    "response_already_chosen": set(),
    "response_invalid_instructions": {"max_length"},
    "response_instructions_not_applicable": set(),
}
REQUIRED_FRAGMENT_PLACEHOLDERS = {
    "option_new_date": {"number", "date"},
    "option_relay_point": {"number", "name", "address"},
    "choice_new_date_recipient": {"date"},
    "choice_relay_point_recipient": {"name", "address"},
    "label_new_date": {"date"},
    "label_relay_point": {"name", "address"},
    "response_recorded": {"choice"},
}
# Pictographs, emoji modifiers and arrows convey meaning visually only (WCAG 1.1.1, 1.4.1).
_PICTOGRAPHS = (
    (0x2190, 0x21FF), (0x2300, 0x23FF), (0x25A0, 0x27BF), (0x2900, 0x297F),
    (0x2B00, 0x2BFF), (0xFE00, 0xFE0F), (0x1F000, 0x1FAFF), (0x200D, 0x200D),
)
_BLANK_LINES = re.compile(r"\n{3,}")


class TemplateError(ValueError):
    """A template or a rendered text breaks the versioned content rules."""


def fold(text: str) -> str:
    """Case- and accent-insensitive form used for vocabulary matching and term checks."""
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c)).casefold()


def check_text(text: str, forbidden_terms, *, where: str) -> str:
    if not isinstance(text, str) or not text.strip():
        raise TemplateError(f"{where}: empty text")
    folded = fold(text)
    for term in forbidden_terms:
        if fold(term) in folded:
            raise TemplateError(f"{where}: forbidden compensation wording")
    for char in text:
        point = ord(char)
        if char != "\n" and unicodedata.category(char) in {"Cc", "Cf", "Co", "Cs"}:
            raise TemplateError(f"{where}: control or invisible character")
        if any(low <= point <= high for low, high in _PICTOGRAPHS):
            raise TemplateError(f"{where}: pictograph or emoji")
    return text


def _identifiers(text: str, where: str) -> set[str]:
    template = Template(text)
    if not template.is_valid():
        raise TemplateError(f"{where}: invalid placeholder syntax")
    return set(template.get_identifiers())


def _placeholders(text, allowed, where):
    found = _identifiers(text, where)
    if found - allowed:
        raise TemplateError(f"{where}: unsupported placeholder")
    return found


@dataclass(frozen=True)
class MessageTemplate:
    subject: str
    body: str


@dataclass(frozen=True)
class Templates:
    version: str
    language: str
    footer: str
    messages: Mapping[str, MessageTemplate]
    fragments: Mapping[str, str]
    reasons: Mapping[str, str]
    outcomes: Mapping[str, str]
    next_steps: Mapping[str, Mapping[str, str]]
    forbidden_terms: tuple[str, ...]

    def fragment(self, fragment_name: str, /, **values) -> str:
        return _substitute(self.fragments[fragment_name], values, f"fragment {fragment_name}")

    def render(self, kind: str, values: Mapping[str, str]) -> tuple[str, str]:
        """Return ``(subject, body)``; the result is re-checked before any use."""
        template = self.messages[kind]
        subject = _substitute(template.subject, values, f"{kind} subject")
        body = _substitute(template.body, values, f"{kind} body")
        lines = "\n".join(line.rstrip() for line in body.strip().splitlines())
        body = _BLANK_LINES.sub("\n\n", lines) + "\n\n" + self.footer
        check_text(subject, self.forbidden_terms, where=f"{kind} subject")
        check_text(body, self.forbidden_terms, where=f"{kind} body")
        if "\n" in subject:
            raise TemplateError(f"{kind}: multi-line subject")
        return subject, body


def _substitute(text: str, values, where: str) -> str:
    try:
        return Template(text).substitute(values)
    except (KeyError, ValueError) as exc:
        raise TemplateError(f"{where}: missing value") from exc


def _keys(data, expected: set[str], where: str):
    if not isinstance(data, Mapping) or set(data) != expected:
        raise TemplateError(f"{where}: unexpected or missing keys")


def _text(value, where: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise TemplateError(f"{where}: non-empty text required")
    return value


def parse_templates(data, *, forbidden_terms, outcomes) -> Templates:
    """Strict validation of the templates file; any deviation raises ``TemplateError``."""
    _keys(data, {
        "templates_version", "language", "status", "footer", "messages", "fragments",
        "reasons", "outcomes", "next_steps",
    }, "templates")
    version = _text(data["templates_version"], "templates_version")
    if data["language"] != "fr-FR":
        raise TemplateError("templates: French (fr-FR) texts are required")
    _text(data["status"], "status")
    footer = check_text(_text(data["footer"], "footer"), forbidden_terms, where="footer")
    _keys(data["messages"], set(MESSAGE_PLACEHOLDERS), "messages")
    messages = {}
    for kind, raw in data["messages"].items():
        _keys(raw, {"subject", "body"}, kind)
        subject = check_text(_text(raw["subject"], kind), forbidden_terms, where=kind)
        body = check_text(_text(raw["body"], kind), forbidden_terms, where=kind)
        if "\n" in subject:
            raise TemplateError(f"{kind}: a subject fits on one line")
        found = _placeholders(subject, MESSAGE_PLACEHOLDERS[kind], kind)
        found |= _placeholders(body, MESSAGE_PLACEHOLDERS[kind], kind)
        if REQUIRED_PLACEHOLDERS[kind] - found:
            raise TemplateError(f"{kind}: an essential placeholder was removed")
        messages[kind] = MessageTemplate(subject, body)
    _keys(data["fragments"], set(FRAGMENT_PLACEHOLDERS), "fragments")
    fragments = {}
    for name, raw in data["fragments"].items():
        text = check_text(_text(raw, name), forbidden_terms, where=name)
        found = _placeholders(text, FRAGMENT_PLACEHOLDERS[name], name)
        if REQUIRED_FRAGMENT_PLACEHOLDERS.get(name, set()) - found:
            raise TemplateError(f"{name}: an essential placeholder was removed")
        fragments[name] = text
    reasons = data["reasons"]
    if not isinstance(reasons, Mapping) or "replanification" not in reasons:
        raise TemplateError("reasons: the default 'replanification' label is required")
    for code, label in reasons.items():
        if not re.fullmatch(r"[a-z_]{1,40}", code):
            raise TemplateError("reasons: invalid code")
        check_text(_text(label, code), forbidden_terms, where=f"reason {code}")
        _placeholders(label, set(), f"reason {code}")
    _keys(data["outcomes"], set(outcomes), "outcomes")
    for code, label in data["outcomes"].items():
        check_text(_text(label, code), forbidden_terms, where=f"outcome {code}")
        _placeholders(label, set(), f"outcome {code}")
    next_steps = data["next_steps"]
    if not isinstance(next_steps, Mapping) or set(next_steps) - set(outcomes):
        raise TemplateError("next_steps: unknown outcome")
    frozen_steps = {}
    for code, by_audience in next_steps.items():
        if not isinstance(by_audience, Mapping) or not by_audience:
            raise TemplateError(f"next_steps {code}: audiences required")
        if set(by_audience) - {"recipient", "sender"}:
            raise TemplateError(f"next_steps {code}: unknown audience")
        for audience, text in by_audience.items():
            check_text(_text(text, code), forbidden_terms, where=f"next step {code}")
            _placeholders(text, set(), f"next step {code}/{audience}")
        frozen_steps[code] = MappingProxyType(dict(by_audience))
    return Templates(
        version=version,
        language=data["language"],
        footer=footer,
        messages=MappingProxyType(messages),
        fragments=MappingProxyType(fragments),
        reasons=MappingProxyType(dict(reasons)),
        outcomes=MappingProxyType(dict(data["outcomes"])),
        next_steps=MappingProxyType(frozen_steps),
        forbidden_terms=tuple(forbidden_terms),
    )
