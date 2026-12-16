"""Simulated channel: it records messages and never sends anything (NFR-006).

No SMTP, SMS gateway, HTTP call or socket exists in this package. ``SimulatedChannel``
keeps messages in memory and, only when the caller gives a path, appends them as JSONL.
Every message is marked ``"simulated": true`` and stored with a masked address plus a
mailbox fingerprint, never the clear address. The allowlist is checked again here, as a
defence in depth, even though the rules already filtered the parties.
"""

import json
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from .journal import append_jsonl, fingerprint
from .policy import default_policy
from .recipients import EMAIL_CHANNEL, SMS_CHANNEL, check_email, check_phone


class AddressNotAllowed(PermissionError):
    """A message reached the channel with a contact outside the allowlist: refused."""


@dataclass(frozen=True)
class Message:
    message_id: str
    idempotency_key: str
    parcel_id: str
    trigger_event_id: str
    kind: str
    audience: str
    channel: str
    address_masked: str
    subject: str
    body: str
    created_at: datetime
    policy_version: str
    templates_version: str
    options: tuple = ()
    offer_id: str | None = None
    address: str = field(default="", repr=False)
    simulated: bool = True

    def to_dict(self) -> dict:
        """Serialisable view without the clear address (masked + mailbox fingerprint)."""
        return {
            "simulated": True,
            "message_id": self.message_id,
            "idempotency_key": self.idempotency_key,
            "parcel_id": self.parcel_id,
            "trigger_event_id": self.trigger_event_id,
            "kind": self.kind,
            "audience": self.audience,
            "channel": self.channel,
            "address_masked": self.address_masked,
            "mailbox_sha256": mailbox_fingerprint(self.address),
            "subject": self.subject,
            "body": self.body,
            "options": [dict(option) for option in self.options],
            "offer_id": self.offer_id,
            "created_at": self.created_at.isoformat(),
            "policy_version": self.policy_version,
            "templates_version": self.templates_version,
        }


@dataclass(frozen=True)
class Delivery:
    message_id: str
    idempotency_key: str
    duplicate: bool
    simulated: bool = True


def mailbox_fingerprint(address: str) -> str:
    """Stable key to find a simulated inbox without storing the address (pseudonymous)."""
    local, _, domain = address.partition("@")
    return fingerprint({"mailbox": f"{local}@{domain.lower()}" if domain else address})


class SimulatedChannel:
    """In-memory simulated outbox, optionally mirrored to a caller-provided JSONL file."""

    def __init__(self, policy=None, *, path=None):
        self.policy = policy or default_policy()
        self.path = Path(path) if path is not None else None
        self._messages: list[dict] = []
        self._keys: set[str] = set()
        if self.path is not None and self.path.exists():
            with self.path.open(encoding="utf-8") as stream:
                for number, line in enumerate(stream, start=1):
                    if not line.strip():
                        continue
                    try:
                        row = json.loads(line)
                        key = row["idempotency_key"]
                    except (ValueError, KeyError, TypeError) as exc:
                        raise ValueError(f"Corrupt simulated outbox line {number}") from exc
                    if row.get("simulated") is not True:
                        raise ValueError(f"Outbox line {number} is not marked simulated")
                    self._messages.append(row)
                    self._keys.add(key)

    def _allowed(self, message: Message) -> bool:
        if message.channel == EMAIL_CHANNEL:
            return check_email(message.address, self.policy.email_domains).allowed
        if message.channel == SMS_CHANNEL:
            return check_phone(message.address, self.policy.phone).allowed
        return False

    def deliver(self, message: Message) -> Delivery:
        """Record one message; an idempotency key already seen is never recorded twice."""
        if not isinstance(message, Message) or message.simulated is not True:
            raise TypeError("Only simulated r4t_notify messages are accepted")
        if not self._allowed(message):
            raise AddressNotAllowed("Adresse hors liste blanche : message refusé, rien envoyé")
        if message.idempotency_key in self._keys:
            return Delivery(message.message_id, message.idempotency_key, True)
        row = message.to_dict()
        if self.path is not None:
            append_jsonl(self.path, [row])
        self._messages.append(row)
        self._keys.add(message.idempotency_key)
        return Delivery(message.message_id, message.idempotency_key, False)

    def deliver_plan(self, plan) -> tuple[Delivery, ...]:
        return tuple(self.deliver(message) for message in plan.messages)

    @property
    def messages(self) -> tuple[dict, ...]:
        return tuple(dict(row) for row in self._messages)

    def inbox(self, address: str) -> tuple[dict, ...]:
        """Simulated inbox of one fictitious address, e.g. for the demonstration screen."""
        key = mailbox_fingerprint(address)
        return tuple(dict(row) for row in self._messages if row["mailbox_sha256"] == key)
