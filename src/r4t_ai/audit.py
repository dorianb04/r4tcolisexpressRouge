"""Minimal append-only application journal without message bodies or parcel identifiers."""

import hashlib
import json
import uuid
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlparse

from azure.storage.blob import BlobServiceClient, ContentSettings

from .transport import default_credential


def fingerprint(value) -> str:
    return hashlib.sha256(
        json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False).encode()
    ).hexdigest()


class AuditJournal:
    def __init__(self, path: Path, *, actor: str = "service:r4t-ai"):
        self.path = path
        self.actor = actor

    def record(
        self, operation: str, inputs, result, *, policy_version: str,
        deployment: str, summary: dict | None = None, metadata: dict | None = None,
        human_validation: bool | None = None, reviewed_event_id: str | None = None,
    ) -> str:
        validation = None
        if human_validation is not None or reviewed_event_id is not None:
            if (
                not isinstance(human_validation, bool) or not reviewed_event_id
                or not self.actor.startswith("entra:")
            ):
                raise ValueError("A human review requires an authenticated actor and prior event ID.")
            uuid.UUID(reviewed_event_id)
            validation = {
                "approved": human_validation,
                "reviewed_event_id": reviewed_event_id,
            }
        allowed_metadata = {
            "question_version", "decision_model_version", "prompt_version", "registry",
            "decision_id", "route", "answers", "risks", "thresholds", "grounding",
        }
        if set(metadata or {}) - allowed_metadata:
            raise ValueError("Unapproved audit metadata field.")
        safe_summary = {}
        for key, value in (summary or {}).items():
            if key not in {
                "requires_human", "approved", "blocked", "confidence",
                "automatic_threshold", "proposal_threshold", "risk_threshold",
            } or not isinstance(value, (bool, int, float)):
                raise ValueError(f"Unapproved audit summary field: {key}")
            safe_summary[key] = value
        event_id = str(uuid.uuid4())
        event = {
            "event_id": event_id,
            "recorded_at": datetime.now(UTC).isoformat(),
            "actor": self.actor,
            "operation": operation,
            "input_sha256": fingerprint(inputs),
            "output_sha256": fingerprint(result),
            "policy_version": policy_version,
            "deployment": deployment,
            "metadata": metadata or {},
            "summary": safe_summary,
            "human_validation": validation,
        }
        self._persist(event)
        return event_id

    def _persist(self, event: dict):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(event, ensure_ascii=False, allow_nan=False) + "\n")


class BlobAuditJournal(AuditJournal):
    """One new private blob per event; storage failures prevent a successful result."""

    def __init__(
        self, account_url: str, container: str, *, actor: str = "service:r4t-ai",
        credential=None, container_client=None,
    ):
        parsed = urlparse(account_url)
        if (
            parsed.scheme != "https" or not parsed.hostname
            or not parsed.hostname.endswith(".blob.core.windows.net")
            or parsed.username or parsed.password or parsed.port not in (None, 443)
            or parsed.path not in ("", "/") or parsed.query or parsed.fragment
        ):
            raise ValueError("An Azure Blob account HTTPS endpoint is required.")
        if not container:
            raise ValueError("A dedicated private audit container is required.")
        self.actor = actor
        self.container_client = container_client or BlobServiceClient(
            account_url, credential=credential or default_credential(),
        ).get_container_client(container)

    def _persist(self, event: dict):
        day = event["recorded_at"][:10].replace("-", "/")
        self.container_client.upload_blob(
            name=f"{day}/{event['event_id']}.json",
            data=json.dumps(event, ensure_ascii=False, allow_nan=False).encode(),
            overwrite=False,
            content_settings=ContentSettings(content_type="application/json; charset=utf-8"),
        )
