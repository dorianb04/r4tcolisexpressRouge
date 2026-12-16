"""Nora's draft-only Foundry v1 prompt agents (RACI 3.8, DEC-005/007/012).

The only hosted tool is read-only Azure AI Search. Dossier/optimizer reads are
supplied by the caller, which must enforce parcel authorization and synthetic
data boundaries before calling this module. No notifications or business writes
are exposed. REST tool schema:
https://learn.microsoft.com/azure/foundry/agents/how-to/tools/ai-search
https://learn.microsoft.com/azure/foundry/reference/rest/agents-create-agent-version-agents-create-agent-version-from-code

ensure_agents returns immutable name:version references. run_agent keeps its
assistant_id parameter for callers, but rejects classic asst_* IDs. response_id
is also returned as run_id for existing audit consumers; thread_id is None unless
Responses supplies a conversation. Classic assistants/threads are never touched.

The polling budget includes setup and message retrieval, but the injected
transport must also bound individual requests to meet an end-to-end SLA.
"""

import hashlib
import json
import math
import re
import time
from importlib.resources import files
from urllib.parse import quote

from .knowledge import KnowledgeService
from .settings import FOUNDRY_SCOPE

API_VERSION = "v1"
PROMPT_VERSION = "2.0.0"
AGENT_NAMES = {
    "support": "r4t-support-v1",
    "tour-de-controle": "r4t-tour-de-controle-v1",
}
TERMINAL_STATES = frozenset({"completed", "failed", "cancelled", "expired", "incomplete"})
PENDING_STATES = frozenset({"queued", "in_progress"})
GROUNDING_FIELDS = (
    "id", "document_id", "title", "content", "source_url", "source_path",
    "source_version", "source_hash", "page", "chunk", "retrieved_at", "scope",
    "category", "quality_notes", "chunk_hash", "managed_by",
)


def build_agent_spec(role, settings):
    """Build a v1 prompt agent version body without making Azure requests."""
    if role not in AGENT_NAMES:
        raise ValueError(f"Unknown agent role: {role}")
    if not settings.search_connection_id or not settings.search_index:
        raise ValueError("An existing Search project connection and index are required.")
    instructions = files("r4t_ai").joinpath("prompts", f"{role}.txt").read_text(
        encoding="utf-8"
    )
    return {
        "definition": {
            "kind": "prompt",
            "model": settings.model_deployment,
            "instructions": instructions,
            "tools": [{
                "type": "azure_ai_search",
                "azure_ai_search": {
                    "indexes": [{
                        "project_connection_id": settings.search_connection_id,
                        "index_name": settings.search_index,
                        "query_type": "simple",
                        "top_k": 5,
                        "filter": "scope eq 'business_reference' and managed_by eq 'r4t-ai'",
                    }]
                },
            }],
        },
        "metadata": {
            "managed_by": "r4t-ai",
            "role": role,
            "prompt_version": PROMPT_VERSION,
            "prompt_sha256": hashlib.sha256(instructions.encode("utf-8")).hexdigest(),
        },
    }


class _DeadlineExceeded(Exception):
    pass


class AgentService:
    """Inject AzureTransport and Settings; construction performs no Azure calls."""

    def __init__(self, client, settings, *, timeout=45, poll_interval=0.5,
                 clock=time.monotonic, sleep=time.sleep):
        if not math.isfinite(timeout) or not 0 < timeout <= 50:
            raise ValueError("Agent timeout must be greater than zero and at most 50 seconds.")
        if not math.isfinite(poll_interval) or poll_interval <= 0:
            raise ValueError("Poll interval must be finite and positive.")
        self.client = client
        self.settings = settings
        self.timeout = timeout
        self.poll_interval = poll_interval
        self.clock = clock
        self.sleep = sleep

    def _request(self, method, path, *, json=None, params=None, deadline=None):
        if deadline is not None and self.clock() >= deadline:
            raise _DeadlineExceeded
        result = self.client.request(
            method,
            f"{self.settings.project_endpoint.rstrip('/')}/{path}",
            scope=FOUNDRY_SCOPE,
            json=json,
            params=(
                dict(params or {}) if path.startswith("openai/v1/")
                else {"api-version": API_VERSION, **(params or {})}
            ),
        )
        if deadline is not None and self.clock() >= deadline:
            raise _DeadlineExceeded
        return result

    def _list(self, path, *, params=None, deadline=None):
        """Consume v1 cursor pagination completely, or fail before mutation."""
        cursor = None
        seen = set()
        for _ in range(1000):
            query = {"limit": 100, **(params or {})}
            if cursor:
                query["after"] = cursor
            page = self._request("GET", path, params=query, deadline=deadline)
            data = page.get("data")
            if not isinstance(data, list):
                raise TypeError("Malformed Foundry list response.")
            yield from data
            if page.get("nextLink") or page.get("next_link"):
                # This client intentionally never follows server-supplied URLs.
                raise ValueError("Unsupported pagination; refusing an incomplete agent listing.")
            if not page.get("has_more", False):
                return
            cursor = page.get("last_id") or (data[-1].get("id") if data else None)
            if not cursor or cursor in seen:
                raise ValueError("Foundry pagination did not advance.")
            seen.add(cursor)
        raise ValueError("Foundry pagination limit exceeded.")

    @staticmethod
    def _owned(agent):
        version = agent.get("versions", {}).get("latest", agent)
        if (version.get("metadata") or {}).get("managed_by") != "r4t-ai":
            raise ValueError(f"Refusing foreign managed agent: {agent.get('name')}")

    @staticmethod
    def _same_definition(actual, desired):
        def normalize(value):
            if isinstance(value, dict):
                return {key: normalize(item) for key, item in value.items() if item is not None}
            if isinstance(value, list):
                return [normalize(item) for item in value]
            return value

        actual, desired = normalize(actual), normalize(desired)
        if not isinstance(actual, dict):
            return False
        # v1 can materialize these defaults in otherwise identical definitions.
        for key, default in (
            ("temperature", 1.0), ("top_p", 1.0),
            ("parallel_tool_calls", True), ("tool_choice", "auto"),
        ):
            if key not in desired and actual.get(key) == default:
                actual.pop(key)
        return actual == desired

    def ensure_agents(self):
        """Return role -> name:version; reuse an identical owned immutable version.

        Inventory every page of agents and versions before creating anything.
        Never update/delete versions or touch classic agents. New definitions get
        new versions; identical definitions reuse even an older matching version.
        Concurrent deployers must serialize externally.
        """
        specs = {role: build_agent_spec(role, self.settings) for role in AGENT_NAMES}
        inventory = list(self._list("agents"))
        existing = {}
        for role, name in AGENT_NAMES.items():
            matches = [agent for agent in inventory if agent.get("name") == name]
            if len(matches) > 1:
                raise ValueError(f"Duplicate managed agent name: {name}")
            if matches:
                self._owned(matches[0])
                path = f"agents/{quote(name, safe='')}"
                live = self._request("GET", path)
                self._owned(live)
                versions = list(self._list(f"{path}/versions", params={"order": "desc"}))
                seen = set()
                for version in versions:
                    self._owned(version)
                    if version.get("name") != name or version.get("version") in seen:
                        raise ValueError("Duplicate or mismatched agent version.")
                    seen.add(version["version"])
                if not versions:
                    raise ValueError("Existing agent has no version inventory.")
                existing[role] = (live, versions)
        result = {}
        for role, spec in specs.items():
            name = AGENT_NAMES[role]
            path = f"agents/{quote(name, safe='')}"
            if role in existing:
                previous, versions = existing[role]
                matching = next((
                    version for version in versions
                    if self._same_definition(version.get("definition"), spec["definition"])
                ), None)
                if matching:
                    result[role] = f"{name}:{matching['version']}"
                    continue
                live = self._request("GET", path)
                self._owned(live)
                if live["versions"]["latest"]["id"] != previous["versions"]["latest"]["id"]:
                    raise ValueError("Agent changed during deployment; refusing a new version.")
                spec = {**spec, "metadata": {
                    **(live["versions"]["latest"].get("metadata") or {}), **spec["metadata"],
                }}
            created = self._request("POST", f"{path}/versions", json=spec)
            self._owned(created)
            if created.get("name") != name or not created.get("version"):
                raise ValueError("Created agent version has an unexpected identity; do not retry.")
            result[role] = f"{name}:{created['version']}"
        return result

    def _result(self, assistant_id):
        return {
            "assistant_id": assistant_id, "thread_id": None, "run_id": None,
            "status": "failed", "text": "", "citations": [],
            "requires_human": True, "reasons": [], "sendable_text": None,
            "prompt_version": PROMPT_VERSION, "model": self.settings.model_deployment,
            "grounding": [], "last_error": None, "error_code": None,
            "response_id": None, "conversation_id": None,
            "agent_name": None, "agent_version": None, "protocol": "responses-v1",
            "http_status": None,
        }

    @staticmethod
    def _capture_error(result, error):
        if isinstance(error, dict):
            result["last_error"] = {
                key: error[key] for key in ("code", "message")
                if isinstance(error.get(key), str)
            }
            result["error_code"] = result["last_error"].get("code")

    def run_agent(self, assistant_id, context):
        """Return a review-only JSON record; never dispatch client-side tool calls.

        Native annotations are retained, not links invented in generated text.
        assistant_id is a pinned name:version, not a classic assistant ID.
        draft_support validates citation URLs against its Search results. Only
        the Responses API is used; there is no ChatCompletions/model fallback.
        """
        deadline = self.clock() + self.timeout
        result = self._result(assistant_id)
        try:
            # Validate serialization before creating any server-side resources.
            content = json.dumps({"untrusted_context": context}, ensure_ascii=False)
            name, separator, version = assistant_id.partition(":")
            if (
                not separator or name not in AGENT_NAMES.values()
                or not re.fullmatch(r"[a-zA-Z0-9_.-]+", version)
            ):
                result["reasons"] = ["invalid_agent_reference"]
                return result
            result.update(agent_name=name, agent_version=version)
            agent = self._request(
                "GET", f"agents/{name}/versions/{quote(version, safe='')}", deadline=deadline,
            )
            self._owned(agent)
            if agent.get("name") != name or agent.get("version") != version:
                result["reasons"] = ["agent_reference_mismatch"]
                return result
            role = next(role for role, agent_name in AGENT_NAMES.items() if agent_name == name)
            if not self._same_definition(
                agent.get("definition"), build_agent_spec(role, self.settings)["definition"],
            ):
                result["reasons"] = ["agent_definition_mismatch"]
                return result
            response = self._request(
                "POST", "openai/v1/responses",
                json={
                    "agent_reference": {"type": "agent_reference", "name": name, "version": version},
                    "input": [{"role": "user", "content": [
                        {"type": "input_text", "text": content},
                    ]}],
                    "background": True, "store": True,
                    "tool_choice": "required",
                    "metadata": {"managed_by": "r4t-ai", "agent_reference": assistant_id},
                },
                deadline=deadline,
            )
            result["response_id"] = result["run_id"] = response["id"]
            response_path = f"openai/v1/responses/{quote(response['id'], safe='')}"
            while True:
                self._capture_error(result, response.get("error"))
                status = response.get("status")
                if status in TERMINAL_STATES:
                    result["status"] = status
                    if status != "completed":
                        result["reasons"] = [f"agent_{status}"]
                        return result
                    break
                if status == "requires_action":
                    result["status"] = "requires_action"
                    result["reasons"] = ["unsupported_tool_action"]
                    return result
                if status not in PENDING_STATES:
                    result["status"] = "failed"
                    result["reasons"] = ["unknown_run_status"]
                    return result
                remaining = deadline - self.clock()
                if remaining <= 0:
                    raise _DeadlineExceeded
                self.sleep(min(self.poll_interval, remaining))
                response = self._request("GET", response_path, deadline=deadline)
            texts = []
            for item in response.get("output", []):
                if item.get("type") not in {
                    "message", "reasoning", "azure_ai_search_call", "azure_ai_search_call_output",
                }:
                    result["status"] = "requires_action"
                    result["reasons"] = ["unsupported_tool_action"]
                    return result
                if item.get("type") != "message" or item.get("role") != "assistant":
                    continue
                for part in item.get("content", []):
                    if part.get("type") != "output_text":
                        continue
                    texts.append(part["text"])
                    result["citations"].extend(part.get("annotations", []))
            conversation = response.get("conversation")
            if isinstance(conversation, dict):
                result["conversation_id"] = result["thread_id"] = conversation.get("id")
            result["text"] = "\n".join(texts)
            result["reasons"] = ["human_review_required"]
            if not result["text"].strip():
                result["status"] = "failed"
                result["reasons"] = ["empty_agent_response"]
            elif not result["citations"]:
                result["reasons"].append("missing_grounded_citations")
            return result
        except _DeadlineExceeded:
            result.update(status="timeout", text="", citations=[], reasons=["agent_timeout"])
            return result
        except Exception as error:  # noqa: BLE001 -- fail closed at the injected service boundary
            http_response = getattr(error, "response", None)
            if http_response is not None:
                result["http_status"] = http_response.status_code
                try:
                    self._capture_error(result, http_response.json().get("error"))
                except (ValueError, TypeError, AttributeError):
                    pass
            # Retain only public error code/message, never raw bodies or headers.
            result.update(status="failed", text="", citations=[], reasons=["agent_service_error"])
            return result

    @staticmethod
    def _structured(result, field):
        try:
            payload = json.loads(result["text"])
            if (
                not isinstance(payload, dict)
                or not isinstance(payload.get(field), str)
                or not payload[field].strip()
                or not isinstance(payload.get("requires_human"), bool)
                or not isinstance(payload.get("reasons"), list)
                or not all(isinstance(reason, str) for reason in payload["reasons"])
            ):
                return None
            return payload
        except (ValueError, TypeError):
            return None

    def draft_support(self, message, evidence, decision_service, assistant_id=None):
        """Retrieve Search grounding, then guard every completed draft with DEC-007.

        ``guard_reply(draft, evidence)`` must return explicit ``allowed=True``,
        ``blocked=False`` and ``requires_human=False`` to permit a draft. The
        result retains the guard's decision ID/policy/model for the caller's audit.
        Every native annotation must be a nonempty URL citation matching an exact
        source_url retrieved by KnowledgeService.search(message). Chunks, including
        their complete content/provenance notes, reach both agent and guard; parcel
        facts remain in the unmodified dossier. Returned grounding excludes vectors.
        Even a permitted draft is never actually sent by this service.
        """
        result = self._result(assistant_id)
        try:
            chunks = KnowledgeService(self.client, self.settings).search(message)
            if not isinstance(chunks, list):
                raise TypeError("Search results must be a list.")
            if not chunks:
                result["reasons"] = ["grounding_not_found"]
                return result
            grounding = []
            for chunk in chunks:
                if (
                    not isinstance(chunk, dict)
                    or not isinstance(chunk.get("content"), str)
                    or not chunk["content"].strip()
                    or not isinstance(chunk.get("source_url"), str)
                    or not chunk["source_url"].strip()
                ):
                    raise ValueError("Search grounding lacks content or provenance.")
                grounding.append({
                    key: chunk[key] for key in GROUNDING_FIELDS if key in chunk
                })
            json.dumps(grounding, allow_nan=False)
        except Exception:  # noqa: BLE001 -- no generation if Search or its provenance is unusable
            result["reasons"] = ["grounding_retrieval_failed"]
            return result
        assistant_id = assistant_id or self.ensure_agents()["support"]
        result = self.run_agent(assistant_id, {
            "customer_message": message, "dossier": evidence,
            "grounding": grounding,
        })
        result["grounding"] = grounding
        if result["status"] != "completed":
            return result
        payload = self._structured(result, "draft")
        draft = payload["draft"] if payload else result["text"]
        result["text"] = draft
        result["reasons"] = []
        if payload is None:
            result["reasons"].append("invalid_agent_response")
        elif payload["requires_human"] or payload["reasons"] or payload.get("inconsistencies"):
            result["reasons"].append("dossier_review_required")
        source_urls = {chunk["source_url"] for chunk in grounding}
        if not result["citations"]:
            result["reasons"].append("missing_grounded_url_citations")
        for citation in result["citations"]:
            if not isinstance(citation, dict) or citation.get("type") != "url_citation":
                result["reasons"].append("non_search_citation")
                continue
            reference = citation.get("url_citation", citation)
            url = reference.get("url") if isinstance(reference, dict) else None
            if not isinstance(url, str) or not url.strip():
                result["reasons"].append("empty_url_citation")
            elif url not in source_urls:
                result["reasons"].append("citation_not_in_grounding")
        result["reasons"] = list(dict.fromkeys(result["reasons"]))
        try:
            guard = decision_service.guard_reply(draft, {
                "customer_message": message, "dossier": evidence,
                "grounding": grounding, "citations": result["citations"],
            })
            if not isinstance(guard, dict):
                raise TypeError("Invalid decision guard result.")
            # A non-serializable guard result is unusable by the audit caller.
            json.dumps(guard, allow_nan=False)
            result["guard"] = guard
            if (
                guard.get("allowed") is not True
                or guard.get("blocked") is not False
                or guard.get("requires_human") is not False
            ):
                result["reasons"].append("decision_guard_blocked")
        except Exception:  # noqa: BLE001 -- an unavailable guard must never permit a draft
            result["reasons"].append("decision_guard_unavailable")
        result["requires_human"] = bool(result["reasons"])
        if not result["requires_human"]:
            result["sendable_text"] = draft
        return result

    def explain_incident(self, incident, optimizer_proposal, assistant_id=None):
        """Explain caller-supplied optimizer results, never calculate/apply a replan."""
        assistant_id = assistant_id or self.ensure_agents()["tour-de-controle"]
        result = self.run_agent(assistant_id, {
            "qualified_incident": incident,
            "optimizer_proposal": optimizer_proposal,
        })
        if result["status"] == "completed":
            payload = self._structured(result, "explanation")
            if payload:
                result["text"] = payload["explanation"]
            else:
                result["reasons"].append("invalid_agent_response")
        result["requires_human"] = True
        result["reasons"] = list(dict.fromkeys([
            *result["reasons"], "mandatory_human_replan_approval",
            *([] if optimizer_proposal else ["missing_optimizer_proposal"]),
        ]))
        return result
