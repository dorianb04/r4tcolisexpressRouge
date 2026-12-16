"""Delegated Fabric policy reads: verified user -> OBO -> isolated official Rayfin SDK."""

import hashlib
import hmac
import json
import os
import re
import subprocess
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol
from urllib.parse import urlparse
from uuid import UUID

import msal
from azure.identity import ManagedIdentityCredential
from pydantic import BaseModel, ConfigDict, Field, model_validator

from .audit import AuditJournal

FABRIC_SCOPE = "https://analysis.windows.net/powerbi/api/Item.Execute.All"
EXCHANGE_SCOPE = "api://AzureADTokenExchange/.default"


class FabricPolicyUnavailable(Exception):
    """No authoritative active policy is available for this delegated actor."""


class DelegatedActor(Protocol):
    tenant_id: str
    object_id: str
    user_assertion: str | None
    scopes: frozenset[str]


def _uuid(value: str) -> str:
    if str(UUID(value)) != value:
        raise ValueError("An exact canonical UUID is required.")
    return value


@dataclass(frozen=True)
class OboSettings:
    tenant_id: str
    client_id: str
    managed_identity_client_id: str

    def __post_init__(self):
        for value in (self.tenant_id, self.client_id, self.managed_identity_client_id):
            _uuid(value)

    @classmethod
    def from_env(cls) -> "OboSettings":
        settings = cls(
            os.environ["R4T_API_TENANT_ID"], os.environ["R4T_OBO_CLIENT_ID"],
            os.environ["R4T_OBO_MANAGED_IDENTITY_CLIENT_ID"],
        )
        if os.environ.get("R4T_API_AUDIENCE", "").removeprefix("api://") != settings.client_id:
            raise ValueError("The OBO client must be the API access token's audience.")
        return settings


class DelegatedFabricToken:
    """Short-lived value; no repr containing credentials and no persistence."""

    def __init__(self, value: str):
        self.value = value

    def __repr__(self):
        return "DelegatedFabricToken(<redacted>)"


class ManagedIdentityObo:
    def __init__(
        self, settings: OboSettings, *, credential=None,
        application_factory: Callable[..., Any] = msal.ConfidentialClientApplication,
    ):
        self.settings = settings
        self.credential = credential or ManagedIdentityCredential(
            client_id=settings.managed_identity_client_id,
        )
        self.application_factory = application_factory

    def exchange(self, actor: DelegatedActor) -> DelegatedFabricToken:
        if (
            actor.tenant_id != self.settings.tenant_id
            or not actor.user_assertion
            or not actor.scopes
        ):
            raise FabricPolicyUnavailable("A verified delegated API token is required.")
        try:
            # A new MSAL application/cache per request prevents cross-user session reuse.
            application = self.application_factory(
                self.settings.client_id,
                authority=f"https://login.microsoftonline.com/{self.settings.tenant_id}",
                client_credential={"client_assertion": lambda: self.credential.get_token(
                    EXCHANGE_SCOPE,
                ).token},
                token_cache=msal.TokenCache(), enable_pii_log=False,
                exclude_scopes=["offline_access"], timeout=15,
            )
            response = application.acquire_token_on_behalf_of(
                user_assertion=actor.user_assertion, scopes=[FABRIC_SCOPE],
            )
            token = response.get("access_token")
            scopes = response.get("scope", "")
            if (
                not isinstance(token, str) or not token
                or response.get("token_type", "").lower() != "bearer"
                or not isinstance(scopes, str) or "Item.Execute.All" not in scopes.split()
            ):
                raise FabricPolicyUnavailable()
            return DelegatedFabricToken(token)
        except Exception:  # noqa: BLE001 -- every credential-provider failure must be sanitized
            # Never include MSAL descriptions, claims challenges, tokens or exception bodies.
            raise FabricPolicyUnavailable("Delegated Fabric authorization unavailable.") from None


@dataclass(frozen=True)
class FabricSettings:
    tenant_id: str
    backend_url: str
    publishable_key: str = field(repr=False)

    def __post_init__(self):
        _uuid(self.tenant_id)
        url = urlparse(self.backend_url)
        match = re.fullmatch(
            r"/v1/tenants/([0-9a-f-]{36})/workspaces/([0-9a-f-]{36})/"
            r"appbackends/([0-9a-f-]{36})/BaaSService/", url.path,
        )
        if (
            url.scheme != "https"
            or not re.fullmatch(r"[a-z0-9-]+\.pbidedicated\.windows\.net", url.hostname or "")
            or url.username or url.password or url.port not in (None, 443)
            or url.query or url.fragment or not match or match[1] != self.tenant_id
            or not self.publishable_key or len(self.publishable_key) > 4096
        ):
            raise ValueError("A trusted tenant-specific Fabric AppBackend URL/key is required.")
        _uuid(match[2])
        _uuid(match[3])

    @classmethod
    def from_env(cls) -> "FabricSettings":
        return cls(
            os.environ["R4T_API_TENANT_ID"], os.environ["R4T_FABRIC_BACKEND_URL"],
            os.environ["R4T_FABRIC_PUBLISHABLE_KEY"],
        )


class RayfinSdkReader:
    """One memory-only Node SDK session per read; no token arguments, env or files."""

    def __init__(self, settings: FabricSettings):
        self.settings = settings

    def read(self, token: DelegatedFabricToken) -> dict:
        runner = Path(__file__).parent.parent / "api" / "fabric-client" / "read-policy.mjs"
        request = {
            "baseUrl": self.settings.backend_url,
            "publishableKey": self.settings.publishable_key,
            "entraToken": token.value,
        }
        try:
            # NODE_OPTIONS/NODE_PATH cannot inject code into the isolated SDK process.
            environment = {key: os.environ[key] for key in ("PATH", "SystemRoot") if key in os.environ}
            result = subprocess.run(
                ["node", str(runner)], input=json.dumps(request), encoding="utf-8",
                capture_output=True, timeout=40, check=False, env=environment,
            )
            if result.returncode or len(result.stdout) > 20000:
                raise FabricPolicyUnavailable()
            response = json.loads(result.stdout)
            if not isinstance(response, dict) or set(response) != {
                "revision", "policyId", "policyJson", "sha256",
            }:
                raise FabricPolicyUnavailable()
            return response
        except (OSError, ValueError, subprocess.SubprocessError, FabricPolicyUnavailable):
            raise FabricPolicyUnavailable("Fabric registry read unavailable.") from None


class StrictObject(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


class Thresholds(StrictObject):
    automatic: float = Field(ge=0, le=1)
    human_validates: float = Field(ge=0, le=1)
    guard_block: float = Field(ge=0, le=1)

    @model_validator(mode="after")
    def ordered(self):
        if self.human_validates >= self.automatic:
            raise ValueError("Invalid threshold ordering.")
        return self


class AiPolicy(StrictObject):
    policy_version: str = Field(min_length=1, max_length=100)
    question_version: str = Field(min_length=1, max_length=100)
    model_version: str = Field(min_length=1, max_length=100)
    source: str = Field(min_length=1, max_length=500)
    registry: str
    thresholds: Thresholds
    # These are owned by deterministic business rules, not interpreted by this adapter.
    tariff_grid: dict
    calendar: dict

    @model_validator(mode="after")
    def approved_source(self):
        if self.registry != "fabric-apps-rayfin":
            raise ValueError("Not a Fabric active policy.")
        for value in (self.policy_version, self.question_version, self.model_version, self.source):
            if value != value.strip() or any(ord(char) < 32 for char in value):
                raise ValueError("Invalid policy text.")
        if self.model_version != "microsoft-decision-1.1":
            raise ValueError("Unapproved Decision model version.")
        return self


@dataclass(frozen=True)
class ActiveFabricPolicy:
    document: dict
    revision: int
    policy_id: str
    sha256: str

    @property
    def provenance(self) -> dict:
        return {
            "provider": "fabric-apps-rayfin", "revision": self.revision,
            "policy_id": self.policy_id, "sha256": self.sha256,
        }

    def bind_journal(self, journal: AuditJournal) -> "RegistryAuditJournal":
        return RegistryAuditJournal(journal, self.provenance)


class RegistryAuditJournal:
    def __init__(self, journal: AuditJournal, provenance: dict):
        self.journal = journal
        self.provenance = dict(provenance)

    def record(self, *args, metadata=None, **kwargs):
        return self.journal.record(
            *args, metadata={**(metadata or {}), "registry": self.provenance}, **kwargs,
        )


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key.")
        result[key] = value
    return result


def _reject_constant(value):
    raise ValueError("Non-finite JSON number.")


def validate_active_policy(response: dict) -> ActiveFabricPolicy:
    try:
        if set(response) != {"revision", "policyId", "policyJson", "sha256"}:
            raise ValueError()
        revision, policy_id = response["revision"], response["policyId"]
        payload, digest = response["policyJson"], response["sha256"]
        if (
            type(revision) is not int or not 1 <= revision <= 2147483647
            or not isinstance(payload, str) or len(payload) > 4000
            or not isinstance(digest, str) or not re.fullmatch("[0-9a-f]{64}", digest)
        ):
            raise ValueError()
        _uuid(policy_id)
        if not hmac.compare_digest(hashlib.sha256(payload.encode("utf-8")).hexdigest(), digest):
            raise ValueError()
        document = json.loads(
            payload, object_pairs_hook=_unique_pairs, parse_constant=_reject_constant,
        )
        policy = AiPolicy.model_validate(document)
        return ActiveFabricPolicy(policy.model_dump(), revision, policy_id, digest)
    except (ValueError, TypeError, KeyError, AttributeError):
        raise FabricPolicyUnavailable("Active registry policy is invalid or missing.") from None


class FabricPolicyProvider:
    def __init__(self, obo: ManagedIdentityObo, reader: RayfinSdkReader):
        if obo.settings.tenant_id != reader.settings.tenant_id:
            raise ValueError("Fabric and OBO tenants must match.")
        self.obo = obo
        self.reader = reader

    def __call__(self, actor: DelegatedActor) -> ActiveFabricPolicy:
        token = self.obo.exchange(actor)
        return validate_active_policy(self.reader.read(token))

    @classmethod
    def from_env(cls) -> "FabricPolicyProvider":
        return cls(ManagedIdentityObo(OboSettings.from_env()), RayfinSdkReader(
            FabricSettings.from_env(),
        ))
