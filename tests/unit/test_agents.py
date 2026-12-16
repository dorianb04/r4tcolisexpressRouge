import copy
import json
from unittest.mock import Mock

import pytest

from r4t_ai.agents import AGENT_NAMES, API_VERSION, AgentService, build_agent_spec
from r4t_ai.settings import FOUNDRY_SCOPE, Settings

SUPPORT = "r4t-support-v1:1"
TOUR = "r4t-tour-de-controle-v1:1"


def make_settings():
    return Settings(
        foundry_endpoint="https://foundry.services.ai.azure.com",
        project_endpoint="https://foundry.services.ai.azure.com/api/projects/r4t",
        search_endpoint="https://search.search.windows.net",
        search_connection_id="/subscriptions/test/projects/r4t/connections/ai-search",
    )


@pytest.fixture
def settings():
    return make_settings()


@pytest.fixture
def grounding():
    return [{
        "id": "sla-1", "document_id": "sla", "title": "SLA v1",
        "content": "Note de provenance : contrat de démonstration. Délai selon le SLA.",
        "source_url": "https://example.invalid/sla", "source_path": "sla.md",
        "source_version": "v1", "source_hash": "source-sha256",
        "page": 1, "chunk": 0, "chunk_hash": "chunk-sha256",
        "category": "contract", "quality_notes": ["Données fictives."],
        "scope": "business_reference", "managed_by": "r4t-ai",
    }]


@pytest.fixture(autouse=True)
def search_mock(monkeypatch, grounding):
    search = Mock(return_value=copy.deepcopy(grounding))
    monkeypatch.setattr("r4t_ai.agents.KnowledgeService.search", search)
    return search


class InventoryClient:
    def __init__(self, agents=(), page_size=1):
        self.agents = []
        self.versions = {}
        for item in copy.deepcopy(list(agents)):
            if "definition" in item:
                self.versions[item["name"]] = [item]
                self.agents.append({
                    "id": item["id"], "name": item["name"], "versions": {"latest": item},
                })
            else:
                self.agents.append(item)
        self.page_size = page_size
        self.calls = []

    def request(self, method, url, *, scope, json=None, params=None):
        assert scope == FOUNDRY_SCOPE
        assert params["api-version"] == API_VERSION
        self.calls.append((method, url, copy.deepcopy(json), params))
        path = url.split("/agents", 1)[1]
        if not path:
            start = 0
            if params.get("after"):
                start = next(
                    i + 1 for i, agent in enumerate(self.agents)
                    if agent["id"] == params["after"]
                )
            data = self.agents[start:start + self.page_size]
            return {
                "data": copy.deepcopy(data), "has_more": start + len(data) < len(self.agents),
                "last_id": data[-1]["id"] if data else None,
            }
        name = path.split("/")[1]
        if path.endswith("/versions"):
            versions = self.versions.setdefault(name, [])
            if method == "POST":
                number = str(len(versions) + 1)
                version = {
                    **copy.deepcopy(json), "name": name, "version": number,
                    "id": f"{name}:{number}",
                }
                versions.insert(0, version)
                agent = next((agent for agent in self.agents if agent["name"] == name), None)
                if agent is None:
                    agent = {"id": name, "name": name}
                    self.agents.append(agent)
                agent["versions"] = {"latest": version}
                return copy.deepcopy(version)
            start = 0
            if params.get("after"):
                start = next(
                    i + 1 for i, version in enumerate(versions)
                    if version["id"] == params["after"]
                )
            data = versions[start:start + self.page_size]
            return {
                "data": copy.deepcopy(data), "has_more": start + len(data) < len(versions),
                "last_id": data[-1]["id"] if data else None,
            }
        return copy.deepcopy(next(agent for agent in self.agents if agent["name"] == name))


def managed(role, settings, identifier):
    return {
        "id": identifier, "name": AGENT_NAMES[role], "version": "1",
        **build_agent_spec(role, settings),
    }


def test_paginated_inventory_is_idempotent_and_preserves_unrelated(settings):
    unrelated = {"id": "other", "name": "unrelated", "metadata": {"owner": "someone"}}
    client = InventoryClient([
        unrelated, managed("tour-de-controle", settings, "tour"),
        managed("support", settings, "support"),
    ])
    service = AgentService(client, settings)
    expected = {"support": SUPPORT, "tour-de-controle": TOUR}
    assert service.ensure_agents() == expected
    assert service.ensure_agents() == expected
    assert all(call[0] == "GET" for call in client.calls)
    assert client.agents[0] == unrelated
    assert {call[3].get("after") for call in client.calls} >= {"other", "tour"}


def test_creates_only_missing_agents_then_no_redundant_updates(settings):
    client = InventoryClient()
    service = AgentService(client, settings)
    first = service.ensure_agents()
    assert service.ensure_agents() == first
    writes = [call for call in client.calls if call[0] != "GET"]
    assert len(writes) == 2
    for _, _, payload, _ in writes:
        definition = payload["definition"]
        assert definition["model"] == settings.model_deployment
        assert definition["kind"] == "prompt"
        assert len(definition["tools"]) == 1
        assert definition["tools"][0]["type"] == "azure_ai_search"
        index = definition["tools"][0]["azure_ai_search"]["indexes"][0]
        assert index["project_connection_id"] == settings.search_connection_id
        assert index["index_name"] == settings.search_index
        assert index["query_type"] == "simple"
        assert index["filter"] == "scope eq 'business_reference' and managed_by eq 'r4t-ai'"


def test_new_definition_creates_one_immutable_version_and_preserves_extra_metadata(settings):
    support = managed("support", settings, "support")
    support["definition"]["instructions"] = "obsolete"
    support["metadata"] = {"managed_by": "r4t-ai", "audit": "keep"}
    client = InventoryClient([support, managed("tour-de-controle", settings, "tour")])
    result = AgentService(client, settings).ensure_agents()
    writes = [call for call in client.calls if call[0] == "POST"]
    assert len(writes) == 1
    assert writes[0][1].endswith("/agents/r4t-support-v1/versions")
    assert writes[0][2]["metadata"]["audit"] == "keep"
    assert writes[0][2]["metadata"]["prompt_version"] == "2.0.0"
    assert result["support"] == "r4t-support-v1:2"
    assert client.versions["r4t-support-v1"][1]["definition"]["instructions"] == "obsolete"


def test_paginated_versions_reuse_older_identical_definition_without_new_version(settings):
    latest = managed("support", settings, "support-v2")
    latest["version"] = "2"
    latest["definition"]["instructions"] = "Different newer definition."
    client = InventoryClient([latest, managed("tour-de-controle", settings, "tour")])
    client.versions["r4t-support-v1"].append(managed("support", settings, "support-v1"))
    assert AgentService(client, settings).ensure_agents()["support"] == SUPPORT
    assert all(call[0] == "GET" for call in client.calls)
    assert any(
        call[1].endswith("/versions") and call[3].get("after") == "support-v2"
        for call in client.calls
    )


def test_server_defaults_and_nulls_do_not_create_redundant_versions(settings):
    support = managed("support", settings, "support")
    support["definition"].update(
        temperature=1.0, top_p=1.0, parallel_tool_calls=True, tool_choice="auto", text=None,
    )
    index = support["definition"]["tools"][0]["azure_ai_search"]["indexes"][0]
    index["index_asset_id"] = None
    client = InventoryClient([support, managed("tour-de-controle", settings, "tour")])
    assert AgentService(client, settings).ensure_agents()["support"] == SUPPORT
    assert all(call[0] == "GET" for call in client.calls)


def test_foreign_historical_version_blocks_all_creates(settings):
    tour = managed("tour-de-controle", settings, "tour")
    client = InventoryClient([tour])
    historical = copy.deepcopy(tour)
    historical.update(id="foreign-version", version="0")
    historical["metadata"]["managed_by"] = "foreign-app"
    client.versions["r4t-tour-de-controle-v1"].append(historical)
    with pytest.raises(ValueError, match="foreign"):
        AgentService(client, settings).ensure_agents()
    assert all(call[0] == "GET" for call in client.calls)


@pytest.mark.parametrize("foreign", [False, True])
def test_duplicate_or_foreign_name_is_rejected_before_any_mutation(settings, foreign):
    # Put the bad tour entry after the missing support role: preflight must finish first.
    tour = managed("tour-de-controle", settings, "tour")
    agents = [tour]
    if foreign:
        tour["metadata"]["managed_by"] = "another-app"
    else:
        agents.append({**tour, "id": "duplicate"})
    client = InventoryClient(agents)
    with pytest.raises(ValueError, match="foreign|Duplicate"):
        AgentService(client, settings).ensure_agents()
    assert all(call[0] == "GET" for call in client.calls)


def test_nonadvancing_pagination_never_creates_agents(settings):
    class BrokenClient(InventoryClient):
        def request(self, method, url, **kwargs):
            self.calls.append((method, url))
            return {"data": [], "has_more": True}

    client = BrokenClient()
    with pytest.raises(ValueError, match="pagination"):
        AgentService(client, settings).ensure_agents()
    assert all(call[0] == "GET" for call in client.calls)


def test_unhandled_pagination_link_never_creates_agents_or_follows_link(settings):
    class LinkClient(InventoryClient):
        def request(self, method, url, **kwargs):
            self.calls.append((method, url))
            return {"data": [], "nextLink": "https://untrusted.invalid/assistants"}

    client = LinkClient()
    with pytest.raises(ValueError, match="pagination"):
        AgentService(client, settings).ensure_agents()
    assert len(client.calls) == 1
    assert client.calls[0][0] == "GET"


def test_ownership_change_between_inventory_and_update_is_rejected(settings):
    class ChangedOwnerClient(InventoryClient):
        def request(self, method, url, **kwargs):
            result = super().request(method, url, **kwargs)
            if url.endswith("/agents/r4t-support-v1"):
                result["versions"]["latest"]["metadata"]["managed_by"] = "new-owner"
            return result

    client = ChangedOwnerClient([
        managed("support", settings, "support"),
        managed("tour-de-controle", settings, "tour"),
    ])
    with pytest.raises(ValueError, match="foreign"):
        AgentService(client, settings).ensure_agents()
    assert all(call[0] == "GET" for call in client.calls)


class RunClient:
    def __init__(self, statuses=("completed",), text=None, citations=True, last_error=None):
        self.statuses = iter(statuses)
        self.calls = []
        self.text = text or json.dumps({
            "draft": "Selon le dossier, aucune prise en charge n'est établie.",
            "requires_human": False, "reasons": [], "inconsistencies": [],
        })
        self.citations = citations
        self.last_error = last_error

    def request(self, method, url, *, scope, json=None, params=None):
        assert scope == FOUNDRY_SCOPE
        if "/openai/v1/" in url:
            assert "api-version" not in params
        else:
            assert params["api-version"] == API_VERSION
        self.calls.append((method, url, json, params))
        if "/agents/" in url:
            role = next(role for role, name in AGENT_NAMES.items() if f"/{name}/" in url)
            return managed(role, make_settings(), f"{AGENT_NAMES[role]}:1")
        annotations = [{
            "type": "url_citation", "text": "【1】",
            "title": "SLA v1", "url": "https://example.invalid/sla",
            "start_index": 0, "end_index": 3,
        }] if self.citations else []
        if isinstance(self.citations, list):
            annotations = copy.deepcopy(self.citations)
        return {
            "id": "resp_1", "status": next(self.statuses, "in_progress"),
            "error": self.last_error, "output": [
            {"id": "search", "type": "azure_ai_search_call", "status": "completed"},
            {"id": "search_result", "type": "azure_ai_search_call_output", "status": "completed"},
            {"id": "user", "type": "message", "role": "user",
             "content": [{"type": "input_text", "text": "Do not include"}]},
            {"id": "answer", "type": "message", "role": "assistant", "content": [
                {"type": "output_text", "text": self.text, "annotations": annotations}
            ]},
        ]}


class Guard:
    def __init__(self, allowed=True):
        self.calls = []
        self.allowed = allowed

    def guard_reply(self, draft, evidence):
        self.calls.append((draft, evidence))
        return {
            "allowed": self.allowed, "blocked": not self.allowed,
            "requires_human": not self.allowed, "decision_id": "guard-1",
            "policy_version": "v1", "risks": {"refund_promise": 0.3 if not self.allowed else 0},
        }


@pytest.mark.parametrize("allowed", [True, False])
def test_every_support_draft_is_guarded_before_becoming_sendable(
    settings, allowed, grounding, search_mock,
):
    client = RunClient(statuses=("queued", "in_progress", "completed"))
    guard = Guard(allowed)
    service = AgentService(client, settings, sleep=lambda _: None)
    result = service.draft_support(
        "Où est mon colis ?", {"parcel_id": "synthetic-1"}, guard, assistant_id=SUPPORT,
    )
    assert result["status"] == "completed"
    assert result["requires_human"] is not allowed
    assert result["sendable_text"] == (result["text"] if allowed else None)
    assert guard.calls == [(result["text"], {
        "customer_message": "Où est mon colis ?", "dossier": {"parcel_id": "synthetic-1"},
        "grounding": grounding, "citations": result["citations"],
    })]
    search_mock.assert_called_once_with("Où est mon colis ?")
    context = json.loads(client.calls[1][2]["input"][0]["content"][0]["text"])["untrusted_context"]
    assert context["grounding"] == grounding == result["grounding"]
    assert result["guard"]["decision_id"] == "guard-1"
    assert result["citations"][0]["title"] == "SLA v1"
    assert "Do not include" not in result["text"]
    assert result["thread_id"] is None
    assert result["run_id"] == result["response_id"] == "resp_1"
    assert all(not call[1].endswith("/submit_tool_outputs") for call in client.calls)
    json.dumps(result, allow_nan=False)


def test_refund_promise_at_blocking_threshold_is_not_sendable(settings):
    client = RunClient(text=json.dumps({
        "draft": "Nous vous rembourserons.", "requires_human": False, "reasons": [],
    }))
    result = AgentService(client, settings).draft_support(
        "Remboursez-moi", {"parcel_id": "fiction"}, Guard(False), assistant_id=SUPPORT,
    )
    assert result["guard"]["risks"]["refund_promise"] == 0.3
    assert result["requires_human"] is True
    assert result["sendable_text"] is None


def test_claim_dossier_inconsistency_requires_human_even_with_permissive_guard(settings):
    client = RunClient(text=json.dumps({
        "draft": "Note interne : déclaration d'avarie, annulation avant prise en charge.",
        "requires_human": True, "reasons": ["claim_dossier_contradiction"],
        "inconsistencies": ["Annulé avant prise en charge"],
    }))
    result = AgentService(client, settings).draft_support(
        "Colis endommagé", {"state": "cancelled", "picked_up": False},
        Guard(True), assistant_id=SUPPORT,
    )
    assert result["sendable_text"] is None
    assert result["requires_human"] is True
    assert "dossier_review_required" in result["reasons"]
    assert "fraude" not in result["text"]


@pytest.mark.parametrize("text,citations,reason", [
    ("plain text is not the documented reply schema", True, "invalid_agent_response"),
    (json.dumps({"draft": "Texte", "requires_human": False, "reasons": []}),
     False, "missing_grounded_url_citations"),
])
def test_invalid_or_uncited_support_reply_still_gets_guarded_but_not_sendable(
    settings, text, citations, reason,
):
    guard = Guard(True)
    result = AgentService(RunClient(text=text, citations=citations), settings).draft_support(
        "Demande", {}, guard, assistant_id=SUPPORT,
    )
    assert len(guard.calls) == 1
    assert reason in result["reasons"]
    assert result["sendable_text"] is None


@pytest.mark.parametrize("guard_result", [None, {}, {"allowed": True}, {
    "allowed": "true", "blocked": False, "requires_human": False,
}])
def test_guard_must_explicitly_allow_and_not_block(settings, guard_result):
    class InvalidGuard:
        def guard_reply(self, *_):
            return guard_result

    result = AgentService(RunClient(), settings).draft_support(
        "Demande", {}, InvalidGuard(), assistant_id=SUPPORT,
    )
    assert result["requires_human"] is True
    assert result["sendable_text"] is None


def test_guard_exception_fails_closed(settings):
    class BrokenGuard:
        def guard_reply(self, *_):
            raise RuntimeError("sensitive exception details")

    result = AgentService(RunClient(), settings).draft_support(
        "Demande", {}, BrokenGuard(), assistant_id=SUPPORT,
    )
    assert result["reasons"] == ["decision_guard_unavailable"]
    assert "sensitive" not in json.dumps(result)
    assert result["sendable_text"] is None


@pytest.mark.parametrize("chunks,reason", [
    ([], "grounding_not_found"),
    (None, "grounding_retrieval_failed"),
    ({}, "grounding_retrieval_failed"),
    ([{}], "grounding_retrieval_failed"),
    ([{"content": "Texte", "source_url": " "}], "grounding_retrieval_failed"),
    ([{"content": "", "source_url": "https://example.invalid/sla"}],
     "grounding_retrieval_failed"),
])
def test_missing_or_invalid_grounding_prevents_generation_and_guard(
    settings, search_mock, chunks, reason,
):
    search_mock.return_value = chunks
    client, guard = RunClient(), Guard(True)
    # No assistant_id: retrieval must fail before even ensuring Azure assistants.
    result = AgentService(client, settings).draft_support("Demande", {}, guard)
    assert result["status"] == "failed"
    assert result["reasons"] == [reason]
    assert result["requires_human"] is True
    assert result["sendable_text"] is None
    assert result["grounding"] == []
    assert result["thread_id"] is None
    assert client.calls == guard.calls == []


def test_search_error_is_explicit_sanitized_and_never_falls_back_to_agent(
    settings, search_mock,
):
    search_mock.side_effect = RuntimeError("sensitive credential or customer details")
    client, guard = RunClient(), Guard(True)
    result = AgentService(client, settings).draft_support(
        "Demande", {"parcel_id": "DEMO-1"}, guard, assistant_id=SUPPORT,
    )
    assert result["status"] == "failed"
    assert result["reasons"] == ["grounding_retrieval_failed"]
    assert result["sendable_text"] is None
    assert "sensitive" not in json.dumps(result)
    assert client.calls == guard.calls == []


@pytest.mark.parametrize("citation,reason", [
    ({"type": "file_citation", "file_citation": {"file_id": "non-search-file"}},
     "non_search_citation"),
    ({"type": "file_path", "file_path": {"file_id": "non-search-file"}},
     "non_search_citation"),
    ({"type": "url_citation", "url_citation": {}}, "empty_url_citation"),
    ({"type": "url_citation", "url_citation": {"url": "  "}}, "empty_url_citation"),
    ({"type": "url_citation", "url_citation": {"url": None}}, "empty_url_citation"),
    ({"type": "url_citation", "url_citation": {"url": "https://outside.invalid/sla"}},
     "citation_not_in_grounding"),
    ({"type": "url_citation", "url_citation": {"url": "https://example.invalid/sla/"}},
     "citation_not_in_grounding"),
    ({"type": "url_citation", "url_citation": {"url": "https://example.invalid/sla#chunk"}},
     "citation_not_in_grounding"),
    ({"type": "url_citation", "url": "https://search.search.windows.net/",
      "title": "SLA with service-root citation"}, "citation_not_in_grounding"),
])
@pytest.mark.parametrize("include_valid", [False, True])
def test_every_citation_must_be_an_exact_search_url_even_with_permissive_guard(
    settings, citation, reason, include_valid,
):
    citations = [citation]
    if include_valid:
        citations.append({
            "type": "url_citation",
            "url_citation": {"url": "https://example.invalid/sla", "title": "SLA"},
        })
    guard = Guard(True)
    result = AgentService(RunClient(citations=citations), settings).draft_support(
        "Demande", {"parcel_id": "DEMO-1"}, guard, assistant_id=SUPPORT,
    )
    assert result["status"] == "completed"
    assert result["requires_human"] is True
    assert result["sendable_text"] is None
    assert reason in result["reasons"]
    assert len(guard.calls) == 1
    assert guard.calls[0][1]["citations"] == citations


def test_shared_archive_url_preserves_each_chunk_scope_and_provenance_in_guard(
    settings, grounding, search_mock,
):
    archive_url = "https://example.invalid/Documents_v2.zip"
    chunks = []
    for index in range(4):
        chunk = copy.deepcopy(grounding[0])
        chunk.update({
            "id": f"archive-{index}", "document_id": f"document-{index}",
            "source_url": archive_url, "source_path": f"archive/document-{index}.md",
            "content": (
                f"Document {index}. Note de provenance et de portée : non contractuel. "
                "Fiche camion incohérente : capacité à confirmer par un humain."
            ),
            "quality_notes": ["Non contractuel", "Fiche camion incohérente"],
            "category": "business_reference", "chunk_hash": f"chunk-{index}",
            "content_vector": [0.1, 0.2],
        })
        chunks.append(chunk)
    search_mock.return_value = chunks
    citations = [{
        "type": "url_citation", "url_citation": {"url": archive_url, "title": "Archive"},
    }]
    client, guard = RunClient(citations=citations), Guard(True)
    evidence = {"parcel_id": "DEMO-1", "status": "cancelled", "picked_up": False}
    result = AgentService(client, settings).draft_support(
        "Demande", evidence, guard, assistant_id=SUPPORT,
    )
    expected = [{key: value for key, value in chunk.items() if key != "content_vector"}
                for chunk in chunks]
    context = json.loads(client.calls[1][2]["input"][0]["content"][0]["text"])["untrusted_context"]
    assert context["grounding"] == result["grounding"] == expected
    assert guard.calls[0][1]["grounding"] == expected
    assert guard.calls[0][1]["dossier"] == evidence
    assert len(result["grounding"]) == 4
    assert result["sendable_text"] == result["text"]
    assert "content_vector" not in json.dumps(result)
    assert all("non contractuel" in chunk["content"] for chunk in expected)
    assert all(call[0] != "DELETE" for call in client.calls)


@pytest.mark.parametrize("status", [
    "requires_action", "failed", "cancelled", "expired", "incomplete", "unknown",
])
def test_unknown_tools_and_terminal_failures_are_explicit_and_never_executed(settings, status):
    client = RunClient(statuses=(status,))
    result = AgentService(client, settings).run_agent(SUPPORT, {"message": "test"})
    assert result["status"] == ("failed" if status == "unknown" else status)
    assert result["requires_human"] is True
    assert result["text"] == ""
    assert result["sendable_text"] is None
    assert len(client.calls) == 2
    if status == "requires_action":
        assert result["reasons"] == ["unsupported_tool_action"]
    run_request = client.calls[1][2]
    assert run_request["agent_reference"] == {
        "type": "agent_reference", "name": "r4t-support-v1", "version": "1",
    }
    assert run_request["tool_choice"] == "required"


def test_failed_run_preserves_foundry_error_without_extra_server_payload(settings):
    client = RunClient(
        statuses=("queued", "failed"),
        last_error={
            "code": "server_error", "message": "Sorry, something went wrong.",
            "internal_debug": "not part of the public error contract",
        },
    )
    guard = Guard(True)
    result = AgentService(client, settings, sleep=lambda _: None).draft_support(
        "Synthetic diagnostic", {"parcel_id": "DEMO-1"}, guard, assistant_id=SUPPORT,
    )
    assert result["status"] == "failed"
    assert result["last_error"] == {
        "code": "server_error", "message": "Sorry, something went wrong.",
    }
    assert result["error_code"] == "server_error"
    assert result["thread_id"] is None
    assert result["run_id"] == result["response_id"] == "resp_1"
    assert result["requires_human"] is True
    assert result["sendable_text"] is None
    assert result["reasons"] == ["agent_failed"]
    assert result["grounding"]
    assert guard.calls == []
    assert "internal_debug" not in json.dumps(result)


@pytest.mark.parametrize("error", [None, "malformed_error", {"code": 500, "message": None}])
def test_failed_run_tolerates_absent_or_malformed_error(settings, error):
    result = AgentService(
        RunClient(statuses=("failed",), last_error=error), settings,
    ).run_agent(SUPPORT, {})
    assert result["status"] == "failed"
    assert result["error_code"] is None
    assert result["last_error"] in (None, {})
    assert result["sendable_text"] is None


@pytest.mark.parametrize("reference", [
    "asst_classic", "r4t-support-v1", "another-agent:1", "r4t-support-v1:../other",
])
def test_only_pinned_managed_references_are_accepted_without_classic_fallback(settings, reference):
    client = RunClient()
    result = AgentService(client, settings).run_agent(reference, {})
    assert result["status"] == "failed"
    assert result["reasons"] == ["invalid_agent_reference"]
    assert client.calls == []


@pytest.mark.parametrize("change", ["ownership", "tools", "model", "identity"])
def test_foreign_or_modified_version_is_blocked_before_responses_creation(settings, change):
    class ModifiedVersionClient(RunClient):
        def request(self, method, url, **kwargs):
            result = super().request(method, url, **kwargs)
            if "/agents/" in url:
                if change == "ownership":
                    result["metadata"]["managed_by"] = "foreign-app"
                elif change == "tools":
                    result["definition"]["tools"].append({"type": "function", "name": "send"})
                elif change == "model":
                    result["definition"]["model"] = "another-model"
                else:
                    result["version"] = "999"
            return result

    client = ModifiedVersionClient()
    result = AgentService(client, settings).run_agent(SUPPORT, {})
    assert result["status"] == "failed"
    assert result["sendable_text"] is None
    assert len(client.calls) == 1
    assert client.calls[0][0] == "GET"


@pytest.mark.parametrize("tool_type", ["function_call", "mcp_approval_request", "computer_call"])
def test_unknown_response_tools_cannot_be_ignored_alongside_a_valid_message(settings, tool_type):
    class UnknownToolClient(RunClient):
        def request(self, method, url, **kwargs):
            result = super().request(method, url, **kwargs)
            if "output" in result:
                result["output"].append({
                    "type": tool_type, "name": "send_email", "arguments": '{"to":"real.invalid"}',
                })
            return result

    client, guard = UnknownToolClient(), Guard(True)
    result = AgentService(client, settings).draft_support(
        "Fictional request", {"parcel_id": "DEMO-1"}, guard, assistant_id=SUPPORT,
    )
    assert result["status"] == "requires_action"
    assert result["reasons"] == ["unsupported_tool_action"]
    assert result["text"] == ""
    assert result["sendable_text"] is None
    assert guard.calls == []
    assert len(client.calls) == 2


def test_responses_http_error_is_preserved_and_never_falls_back_or_retries(settings):
    class RejectedResponsesClient(RunClient):
        def request(self, method, url, **kwargs):
            result = super().request(method, url, **kwargs)
            if method == "POST":
                error = RuntimeError("raw exception not exposed")
                error.response = Mock(
                    status_code=400,
                    json=Mock(return_value={
                        "error": {
                            "code": "BadRequest", "message": "Unsupported response parameter.",
                            "debugInfo": "private diagnostics",
                        },
                    }),
                )
                raise error
            return result

    client = RejectedResponsesClient()
    result = AgentService(client, settings).run_agent(SUPPORT, {})
    assert result["http_status"] == 400
    assert result["error_code"] == "BadRequest"
    assert result["last_error"] == {
        "code": "BadRequest", "message": "Unsupported response parameter.",
    }
    assert result["status"] == "failed"
    assert len(client.calls) == 2
    assert sum(method == "POST" for method, *_ in client.calls) == 1
    assert all("/chat/completions" not in url for _, url, *_ in client.calls)
    assert "private diagnostics" not in json.dumps(result)


def test_timeout_is_bounded_and_does_not_dispatch_tools(settings):
    class Clock:
        now = 0

        def time(self):
            return self.now

        def sleep(self, seconds):
            self.now += seconds

    clock = Clock()
    client = RunClient(statuses=("queued",))
    result = AgentService(
        client, settings, timeout=1, poll_interval=0.4,
        clock=clock.time, sleep=clock.sleep,
    ).run_agent(SUPPORT, {})
    assert result["status"] == "timeout"
    assert result["reasons"] == ["agent_timeout"]
    assert clock.now == 1
    assert result["run_id"] == "resp_1"
    assert result["requires_human"] is True


@pytest.mark.parametrize("proposal", [None, {"optimizer_id": "opt-1", "route": ["A", "B"]}])
def test_tour_always_requires_human_and_uses_only_supplied_optimizer_proposal(settings, proposal):
    client = RunClient(text=json.dumps({
        "explanation": "Proposition à valider par le responsable.",
        "requires_human": False, "reasons": [],
    }))
    result = AgentService(client, settings).explain_incident(
        {"type": "road_closure"}, proposal, assistant_id=TOUR,
    )
    assert result["requires_human"] is True
    assert result["sendable_text"] is None
    assert "mandatory_human_replan_approval" in result["reasons"]
    assert ("missing_optimizer_proposal" in result["reasons"]) is (proposal is None)
    context = json.loads(client.calls[1][2]["input"][0]["content"][0]["text"])["untrusted_context"]
    assert context["optimizer_proposal"] == proposal
    assert all(call[0] != "DELETE" for call in client.calls)


@pytest.mark.parametrize("timeout", [0, -1, 51, float("inf"), float("nan")])
def test_polling_timeout_cannot_exceed_budget(settings, timeout):
    with pytest.raises(ValueError, match="50 seconds"):
        AgentService(RunClient(), settings, timeout=timeout)


def test_missing_search_connection_fails_before_deployment(settings):
    from dataclasses import replace

    client = InventoryClient()
    with pytest.raises(ValueError, match="connection"):
        AgentService(client, replace(settings, search_connection_id="")).ensure_agents()
    assert client.calls == []


def test_prompt_lookup_rejects_nonroles(settings):
    with pytest.raises(ValueError, match="Unknown agent role"):
        build_agent_spec("../support", settings)
