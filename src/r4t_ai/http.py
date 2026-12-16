"""Authenticated advisory HTTP boundary; business data and audit remain owner supplied."""

import json
import os
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass, field
from typing import Annotated, Any, Literal, Protocol
from uuid import UUID

import jwt
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request, Security
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import PyJWKClient
from jwt.exceptions import PyJWKClientConnectionError
from pydantic import BaseModel, ConfigDict, Field, JsonValue, field_validator
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from .agents import AgentService
from .audit import AuditJournal, BlobAuditJournal, fingerprint
from .authgateway import ApimSettings
from .decisions import DecisionService
from .fabricpolicy import ActiveFabricPolicy
from .settings import Settings
from .transport import AzureTransport
from .workflow import GovernedAI

SUPPORT_ROLE = "R4T.Support"
TOUR_ROLE = "R4T.Tour"
BEARER = HTTPBearer(auto_error=False)
ResourceKind = Literal["parcel", "incident"]


@dataclass(frozen=True)
class Principal:
    tenant_id: str
    object_id: str
    roles: frozenset[str]
    scopes: frozenset[str] = frozenset()
    user_assertion: str | None = field(default=None, repr=False, compare=False)

    @property
    def audit_subject(self) -> str:
        return fingerprint({"tenant": self.tenant_id, "object": self.object_id})


@dataclass(frozen=True)
class EntraSettings:
    tenant_id: str
    audience: str

    def __post_init__(self):
        if str(UUID(self.tenant_id)) != self.tenant_id:
            raise ValueError("An exact canonical tenant UUID is required.")
        # This boundary accepts only our API application, never ARM/Graph/Foundry audiences.
        UUID(self.audience.removeprefix("api://"))

    @property
    def issuer(self) -> str:
        return f"https://login.microsoftonline.com/{self.tenant_id}/v2.0"

    @property
    def jwks_url(self) -> str:
        return f"https://login.microsoftonline.com/{self.tenant_id}/discovery/v2.0/keys"

    @classmethod
    def from_env(cls) -> "EntraSettings | None":
        tenant = os.environ.get("R4T_API_TENANT_ID")
        audience = os.environ.get("R4T_API_AUDIENCE")
        if not tenant and not audience:
            return None
        if not tenant or not audience:
            raise ValueError("Both R4T_API_TENANT_ID and R4T_API_AUDIENCE are required.")
        return cls(tenant, audience)


class EntraAuthenticator:
    """Validate user JWTs; accept forwarded JWTs only behind an independently verified APIM MI."""

    def __init__(self, settings: EntraSettings | None, gateway: ApimSettings | None = None):
        self.settings = settings
        self.gateway = gateway if gateway is not None else ApimSettings.from_env()
        if self.gateway is not None and (
            settings is None or settings.audience.startswith("api://")
        ):
            raise ValueError("APIM requires configured Entra identity and an exact UUID audience.")
        self.keys = PyJWKClient(settings.jwks_url, timeout=5) if settings else None

    def __call__(
        self,
        request: Request,
        credentials: Annotated[
            HTTPAuthorizationCredentials | None, Security(BEARER)
        ],
    ) -> Principal:
        if credentials is None:
            raise HTTPException(401, "Bearer token required.", headers={
                "WWW-Authenticate": "Bearer",
            })
        if self.settings is None or self.keys is None:
            raise HTTPException(503, "API identity is not configured.")
        try:
            token = credentials.credentials
            if len(request.headers.getlist("authorization")) != 1:
                raise ValueError("Ambiguous authorization.")
            claims = self._decode(token)
            if self.gateway is not None:
                self.gateway.verify_claims(claims)
                forwarded = request.headers.getlist("x-r4t-user-authorization")
                if len(forwarded) != 1:
                    raise ValueError("One forwarded user token is required.")
                scheme, separator, token = forwarded[0].partition(" ")
                if scheme.lower() != "bearer" or separator != " " or not token:
                    raise ValueError("A forwarded bearer token is required.")
                claims = self._decode(token)
            roles = claims.get("roles")
            if (
                not isinstance(roles, list)
                or not roles
                or not all(isinstance(role, str) and role for role in roles)
            ):
                raise ValueError("Invalid principal claims.")
            object_id = str(UUID(claims["oid"]))
            scope_claim = claims.get("scp", "")
            if not isinstance(scope_claim, str):
                raise TypeError("Invalid delegated scopes.")
            scopes = frozenset(scope_claim.split())
            if self.gateway is not None and not scopes:
                raise ValueError("The forwarded token must be a delegated user token.")
            return Principal(
                self.settings.tenant_id, object_id, frozenset(roles), scopes,
                token if scopes else None,
            )
        except PyJWKClientConnectionError as exc:
            raise HTTPException(503, "Identity signing keys unavailable.") from exc
        except (jwt.PyJWTError, ValueError, TypeError, KeyError) as exc:
            raise HTTPException(401, "Invalid access token.", headers={
                "WWW-Authenticate": "Bearer",
            }) from exc

    def _decode(self, token: str) -> dict:
        if len(token) > 16384 or any(character.isspace() for character in token):
            raise ValueError("Invalid token length or whitespace.")
        if jwt.get_unverified_header(token).get("alg") != "RS256":
            raise ValueError("RS256 required.")
        key = self.keys.get_signing_key_from_jwt(token).key
        claims = jwt.decode(
            token, key, algorithms=["RS256"], audience=self.settings.audience,
            issuer=self.settings.issuer, leeway=0,
            options={
                "require": ["exp", "nbf", "iat", "iss", "aud", "tid", "oid", "sub"],
                "strict_aud": True,
            },
        )
        if (
            claims["tid"] != self.settings.tenant_id
            or claims.get("ver") != "2.0"
            or not isinstance(claims["sub"], str)
            or not claims["sub"].strip()
            or str(UUID(claims["oid"])) != claims["oid"]
        ):
            raise ValueError("Invalid tenant or principal claims.")
        return claims


class ResourceNotVisible(Exception):
    """Provider must raise this for missing OR unauthorized resources."""


class ProviderUnavailable(Exception):
    """Provider cannot safely retrieve or authorize authoritative data."""


@dataclass(frozen=True)
class TrustedEvidence:
    kind: ResourceKind
    resource_id: str
    data: Mapping[str, Any]


class EvidenceProvider(Protocol):
    def read(
        self, principal: Principal, kind: ResourceKind, resource_id: str,
    ) -> TrustedEvidence:
        """Authorize principal against the business resource BEFORE reading its data."""
        ...


class WarehouseProvider(Protocol):
    def permitted_warehouses(self, principal: Principal) -> Mapping[str, str]:
        """Return the authoritative warehouse IDs and names visible to this actor."""
        ...


@dataclass(frozen=True)
class HttpAuditEvent:
    actor_sha256: str
    operation: str
    resource_sha256: str | None
    workflow_event_id: str
    policy_version: str
    outcome_sha256: str


class HttpAuditSink(Protocol):
    def record(self, event: HttpAuditEvent) -> str:
        """Persist the verified actor linkage durably before returning an event ID."""
        ...


@dataclass(frozen=True)
class ServiceBindings:
    workflow_factory: Callable[[Principal], GovernedAI]
    evidence: EvidenceProvider
    warehouses: WarehouseProvider
    audit: HttpAuditSink
    ready: Callable[[], bool]
    support_agent: str = "r4t-support-v1:1"
    tour_agent: str = "r4t-tour-de-controle-v1:1"

    def __post_init__(self):
        for value, name in (
            (self.support_agent, "r4t-support-v1"),
            (self.tour_agent, "r4t-tour-de-controle-v1"),
        ):
            agent, separator, version = value.partition(":")
            if agent != name or separator != ":" or not version.isdigit() or int(version) < 1:
                raise ValueError("A deployed named Foundry agent version is required.")


class JournalHttpAuditSink:
    """Persist correlation to the workflow event; the workflow journal owns actor identity."""

    def __init__(self, journal: AuditJournal):
        self.journal = journal

    def record(self, event: HttpAuditEvent) -> str:
        return self.journal.record(
            "http_advisory", asdict(event), {"workflow_event_id": event.workflow_event_id},
            policy_version=event.policy_version, deployment="r4t-http",
            metadata={"decision_id": event.workflow_event_id},
        )


def build_azure_services(
    *, evidence: EvidenceProvider, warehouses: WarehouseProvider,
    ready: Callable[[], bool], policy_loader: Callable[[], dict] | None = None,
    policy_provider: Callable[[Principal], ActiveFabricPolicy] | None = None,
    journal_factory: Callable[[Principal | None], AuditJournal] | None = None,
    settings: Settings | None = None, transport: AzureTransport | None = None,
) -> ServiceBindings:
    """Compose real AI services; owner provides business authorization and active policy.

    journal_factory(None) creates the HTTP correlation journal; other calls receive
    the verified actor. The default writes private Blob events, not local JSONL.
    """
    if (policy_loader is None) == (policy_provider is None):
        raise ValueError("Choose exactly one active policy loader or delegated provider.")
    settings = settings or Settings.from_env()
    transport = transport or AzureTransport()
    if journal_factory is None:
        endpoint = os.environ.get("AI_AUDIT_BLOB_ENDPOINT")
        container = os.environ.get("AI_AUDIT_CONTAINER")
        if not endpoint or not container:
            raise ValueError("AI_AUDIT_BLOB_ENDPOINT and AI_AUDIT_CONTAINER are required.")

        def blob_journal(principal: Principal | None) -> AuditJournal:
            actor = f"entra:{principal.object_id}" if principal else "service:r4t-http"
            return BlobAuditJournal(endpoint, container, actor=actor)

        journal_factory = blob_journal

    def workflow(principal: Principal) -> GovernedAI:
        journal = journal_factory(principal)
        if policy_provider is not None:
            snapshot = policy_provider(principal)
            if not isinstance(snapshot, ActiveFabricPolicy):
                raise ValueError("A verified active Fabric policy snapshot is required.")
            policy = snapshot.document
            journal = snapshot.bind_journal(journal)
        else:
            policy = policy_loader()
        decisions = DecisionService(transport, settings, policy=policy)
        return GovernedAI(
            decisions, AgentService(transport, settings), journal, settings,
        )

    return ServiceBindings(
        workflow, evidence, warehouses, JournalHttpAuditSink(journal_factory(None)), ready,
    )


class RequestSizeLimit:
    """Bound even chunked JSON before FastAPI parses it; never rely on Content-Length."""

    def __init__(self, app: ASGIApp, max_bytes: int = 131072):
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        messages: list[Message] = []
        size = 0
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            size += len(message.get("body", b""))
            if size > self.max_bytes:
                await JSONResponse(
                    status_code=413, content={"detail": "Request too large."},
                    headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"},
                )(scope, receive, send)
                return
            messages.append(message)
            if not message.get("more_body", False):
                break
        buffered = iter(messages)

        async def replay() -> Message:
            message = next(buffered, None)
            return message if message is not None else await receive()

        await self.app(scope, replay, send)


class InputModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class TextInput(InputModel):
    text: str = Field(min_length=1, max_length=20000)


class ClaimInput(TextInput):
    parcel_id: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9_-]+$")


class DraftInput(InputModel):
    message: str = Field(min_length=1, max_length=20000)


class GuardInput(InputModel):
    draft: str = Field(min_length=1, max_length=20000)


class ExplanationInput(InputModel):
    optimizer_proposal: dict[str, JsonValue] | None = None

    @field_validator("optimizer_proposal")
    @classmethod
    def bound_proposal(cls, value):
        if len(json.dumps(value, allow_nan=False).encode()) > 65536:
            raise ValueError("Optimizer proposal is too large.")
        return value


class AdvisoryResult(BaseModel):
    advisory_only: Literal[True] = True
    execution_authorized: Literal[False] = False
    human_review_status: Literal["not_recorded"] = "not_recorded"
    http_audit_event_id: str
    result: dict[str, Any]


def _require_role(principal: Principal, role: str):
    if role not in principal.roles:
        raise HTTPException(403, "Role not permitted.")


def _services(bindings: ServiceBindings | None) -> ServiceBindings:
    try:
        if bindings is None or bindings.ready() is not True:
            raise ProviderUnavailable()
        if any(value is None for value in (
            bindings.evidence, bindings.warehouses, bindings.audit, bindings.workflow_factory,
        )):
            raise ProviderUnavailable()
        return bindings
    except Exception as exc:
        raise HTTPException(503, "AI dependencies are not ready.") from exc


def _evidence(
    bindings: ServiceBindings, principal: Principal, kind: ResourceKind, resource_id: str,
) -> dict:
    try:
        evidence = bindings.evidence.read(principal, kind, resource_id)
        if (
            not isinstance(evidence, TrustedEvidence)
            or evidence.kind != kind
            or evidence.resource_id != resource_id
            or not isinstance(evidence.data, Mapping)
            or not evidence.data
        ):
            raise ProviderUnavailable()
        return dict(evidence.data)
    except ResourceNotVisible as exc:
        raise HTTPException(404, "Resource not found.") from exc
    except Exception as exc:
        raise HTTPException(503, "Authoritative evidence unavailable.") from exc


def _execute(
    bindings: ServiceBindings, principal: Principal, operation: str,
    invoke: Callable[[GovernedAI], dict], resource: tuple[ResourceKind, str] | None = None,
) -> AdvisoryResult:
    try:
        # The factory captures one active, immutable policy snapshot for this request.
        workflow = bindings.workflow_factory(principal)
        result = invoke(workflow)
        workflow_id = result.get("audit_event_id")
        if not isinstance(workflow_id, str) or not workflow_id:
            raise ProviderUnavailable()
        http_id = bindings.audit.record(HttpAuditEvent(
            actor_sha256=principal.audit_subject, operation=operation,
            resource_sha256=fingerprint(resource) if resource else None,
            workflow_event_id=workflow_id, policy_version=workflow.policy["policy_version"],
            outcome_sha256=fingerprint(result),
        ))
        if not isinstance(http_id, str) or not http_id:
            raise ProviderUnavailable()
        return AdvisoryResult(http_audit_event_id=http_id, result=result)
    except Exception as exc:
        # Never disclose provider exceptions, model inputs or backend credentials.
        raise HTTPException(503, "Governed AI or mandatory audit unavailable.") from exc


def create_router(
    *, authenticate: EntraAuthenticator, services: ServiceBindings | None,
) -> APIRouter:
    """Mount with app.include_router(create_router(authenticate=..., services=...))."""
    router = APIRouter(prefix="/ai", tags=["Nora — advisory AI"])
    actor = Annotated[Principal, Depends(authenticate)]
    resource_id = Annotated[str, Field(
        min_length=1, max_length=128, pattern=r"^[A-Za-z0-9_-]+$",
    )]

    @router.post("/claims/classify", response_model=AdvisoryResult)
    def classify(body: ClaimInput, principal: actor):
        _require_role(principal, SUPPORT_ROLE)
        bound = _services(services)
        _evidence(bound, principal, "parcel", body.parcel_id)
        return _execute(bound, principal, "claim",
                        lambda flow: flow.classify_claim(body.text), ("parcel", body.parcel_id))

    @router.post("/incidents/qualify", response_model=AdvisoryResult)
    def qualify(body: TextInput, principal: actor):
        _require_role(principal, TOUR_ROLE)
        bound = _services(services)
        try:
            warehouses = bound.warehouses.permitted_warehouses(principal)
            if not isinstance(warehouses, Mapping) or not warehouses:
                raise ProviderUnavailable()
            if any(not isinstance(k, str) or not k or not isinstance(v, str) or not v
                   for k, v in warehouses.items()):
                raise ProviderUnavailable()
        except ResourceNotVisible as exc:
            raise HTTPException(403, "No permitted warehouse scope.") from exc
        except Exception as exc:
            raise HTTPException(503, "Authoritative warehouses unavailable.") from exc
        return _execute(bound, principal, "incident",
                        lambda flow: flow.qualify_incident(body.text, dict(warehouses)))

    @router.post("/parcels/{parcel_id}/support-draft", response_model=AdvisoryResult)
    def support(parcel_id: resource_id, body: DraftInput, principal: actor):
        _require_role(principal, SUPPORT_ROLE)
        bound = _services(services)
        evidence = _evidence(bound, principal, "parcel", parcel_id)
        return _execute(bound, principal, "support_draft", lambda flow: flow.draft_support(
            body.message, evidence, bound.support_agent,
        ), ("parcel", parcel_id))

    @router.post("/parcels/{parcel_id}/guard", response_model=AdvisoryResult)
    def guard(parcel_id: resource_id, body: GuardInput, principal: actor):
        _require_role(principal, SUPPORT_ROLE)
        bound = _services(services)
        evidence = _evidence(bound, principal, "parcel", parcel_id)
        return _execute(bound, principal, "reply_guard",
                        lambda flow: flow.guard_reply(body.draft, evidence), ("parcel", parcel_id))

    @router.post("/incidents/{incident_id}/explain", response_model=AdvisoryResult)
    def explain(incident_id: resource_id, body: ExplanationInput, principal: actor):
        _require_role(principal, TOUR_ROLE)
        bound = _services(services)
        incident = _evidence(bound, principal, "incident", incident_id)
        return _execute(bound, principal, "incident_explanation", lambda flow: flow.explain_incident(
            incident, body.optimizer_proposal, bound.tour_agent,
        ), ("incident", incident_id))

    return router


def create_app(
    *, identity: EntraSettings | None = None, services: ServiceBindings | None = None,
    gateway: ApimSettings | None = None,
) -> FastAPI:
    """Explicit composition only: no import-from-env plugin or fictitious data fallback."""
    app = FastAPI(title="Box Radar — Nora AI", version="1.0.0",
                  docs_url=None, redoc_url=None, openapi_url=None)
    authenticate = EntraAuthenticator(identity, gateway)
    app.state.authenticate = authenticate
    app.include_router(create_router(authenticate=authenticate, services=services))
    app.add_middleware(RequestSizeLimit)

    @app.middleware("http")
    async def private_responses(request: Request, call_next):
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @app.exception_handler(RequestValidationError)
    async def invalid_input(request: Request, exc: RequestValidationError):
        # FastAPI's default includes rejected input (potentially the entire customer mail).
        return JSONResponse(status_code=422, content={"detail": [
            {"loc": error["loc"], "type": error["type"], "msg": "Invalid request value."}
            for error in exc.errors()
        ]})

    @app.get("/healthz", include_in_schema=False)
    def health():
        return {"status": "alive"}

    @app.get("/readyz", include_in_schema=False)
    def ready():
        if identity is None:
            raise HTTPException(503, "API identity is not configured.")
        _services(services)
        return {"status": "ready"}

    @app.get("/openapi.json", include_in_schema=False)
    def openapi(principal: Annotated[Principal, Depends(authenticate)]):
        if not principal.roles.intersection({SUPPORT_ROLE, TOUR_ROLE}):
            raise HTTPException(403, "Role not permitted.")
        return app.openapi()

    return app
