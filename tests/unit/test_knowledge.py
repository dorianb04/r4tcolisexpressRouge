import hashlib
import json
from unittest.mock import Mock
from zipfile import ZipFile

import pytest

from r4t_ai.knowledge import KnowledgeService, index_definition, prepare_corpus, split_text
from r4t_ai.settings import Settings


@pytest.fixture
def settings():
    return Settings(
        "https://test.services.ai.azure.com",
        "https://test.services.ai.azure.com/api/projects/test",
        "https://test.search.windows.net",
    )


def test_chunking_is_bounded_deterministic_and_preserves_every_character():
    text = "\n".join(f"Section {number}: contenu contractuel." for number in range(120))
    chunks = split_text(text)
    assert chunks == split_text(text)
    assert max(map(len, chunks)) <= 1800
    for line in text.splitlines():
        assert any(line in chunk for chunk in chunks)
    assert text[-80:] in chunks[-1]


def test_prepare_snapshots_provenance_and_stable_keys(tmp_path):
    with ZipFile(tmp_path / "source.zip", "w") as archive:
        archive.writestr("source.md", "Texte metier fourni.\n" * 100)
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({
        "version": "test",
        "sources": [{
            "id": "test", "title": "Source", "archive": "source.zip",
            "member": "source.md", "quality_notes": "Exemple incoherent.",
            "category": "vehicle_reference",
        }],
    }), encoding="utf-8")
    first, provenance = prepare_corpus(tmp_path, tmp_path / "snapshots", manifest)
    second, _ = prepare_corpus(tmp_path, tmp_path / "snapshots", manifest)
    assert [doc["id"] for doc in first] == [doc["id"] for doc in second]
    assert [doc["chunk_hash"] for doc in first] == [doc["chunk_hash"] for doc in second]
    assert len({doc["id"] for doc in first}) == len(first)
    assert provenance["sources"][0]["chunks"] == len(first)
    assert all("Exemple incoherent." in doc["content"] for doc in first)
    assert first[0]["source_path"] == "source.md"
    assert first[0]["source_hash"] == hashlib.sha256(
        ("Texte metier fourni.\n" * 100).encode()
    ).hexdigest()


def test_changed_contract_is_preserved_but_not_accepted(tmp_path, monkeypatch):
    response = Mock(content=b"*Version 2.0*\nNouvelles conditions.", is_redirect=False)
    monkeypatch.setattr("r4t_ai.knowledge.requests.get", Mock(return_value=response))
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({
        "version": "test",
        "sources": [{
            "id": "sla", "url": "https://example.test/sla.md", "expected_version": "1.0",
        }],
    }), encoding="utf-8")
    with pytest.raises(ValueError, match="version changed"):
        prepare_corpus(tmp_path, tmp_path / "snapshots", manifest)
    assert len(list((tmp_path / "snapshots" / "sla").glob("*.md"))) == 1


def test_existing_schema_is_not_silently_overwritten(settings):
    client = Mock()
    current = index_definition(settings)
    current["fields"][-1]["dimensions"] = 1024
    client.request.return_value = current
    with pytest.raises(ValueError, match="schema mismatch"):
        KnowledgeService(client, settings).ensure_index()
    assert client.request.call_count == 1


def test_canonical_citation_url_migration_is_additive_and_etag_guarded(settings):
    client = Mock()
    current = index_definition(settings)
    current["fields"] = [field for field in current["fields"] if field["name"] != "url"]
    current["@odata.etag"] = '"known-version"'
    client.request.side_effect = [current, {"name": settings.search_index}]
    KnowledgeService(client, settings).ensure_index()
    migration = client.request.call_args
    assert migration.args[0] == "PUT"
    assert migration.kwargs["if_match"] == '"known-version"'
    assert "@odata.etag" not in migration.kwargs["json"]
    assert len(migration.kwargs["json"]["fields"]) == len(current["fields"]) + 1


def test_reingestion_skips_unchanged_chunks_and_embeddings(tmp_path, settings):
    service = KnowledgeService(Mock(), settings)
    service.ensure_index = Mock()
    record = {
        "id": "first", "document_id": "sla", "source_hash": "hash",
        "chunk_hash": "chunk-hash", "content": "Texte.",
    }
    service.existing = Mock(return_value=[record])
    service.embeddings = Mock()
    result = service.ingest([record], tmp_path)
    assert result["skipped"] == 1
    assert result["uploaded"] == 0
    service.embeddings.assert_not_called()


def test_stale_chunks_removed_only_after_successful_upload(tmp_path, settings):
    service = KnowledgeService(Mock(), settings)
    service.ensure_index = Mock()
    service.existing = Mock(return_value=[{"id": "stale", "chunk_hash": "old"}])
    service.embeddings = Mock(return_value=[[0.0] * 1536])
    service._write = Mock(side_effect=RuntimeError("Partial indexing failure"))
    record = {
        "id": "new", "document_id": "sla", "source_hash": "hash",
        "chunk_hash": "new-hash", "content": "Texte.",
    }
    with pytest.raises(RuntimeError, match="Partial indexing"):
        service.ingest([record], tmp_path)
    assert service._write.call_count == 1
    assert service._write.call_args.args[0][0]["@search.action"] == "mergeOrUpload"


def test_partial_index_acknowledgement_is_an_error(settings):
    client = Mock()
    client.request.return_value = {"value": [{"key": "one", "status": True}]}
    with pytest.raises(RuntimeError, match="whole batch"):
        KnowledgeService(client, settings)._write([{"id": "one"}, {"id": "two"}])


def test_embedding_batch_indices_cannot_be_missing_or_duplicated(tmp_path, settings):
    client = Mock()
    client.request.return_value = {"data": [
        {"index": 0, "embedding": [0.0] * 1536},
        {"index": 0, "embedding": [0.0] * 1536},
    ]}
    with pytest.raises(ValueError, match="does not match"):
        KnowledgeService(client, settings).embeddings(["one", "two"], tmp_path)


def test_vectorizer_search_is_filtered_and_returns_provenance(settings):
    client = Mock()
    client.request.return_value = {"value": [{"document_id": "sla", "page": 1}]}
    result = KnowledgeService(client, settings).search("delais")
    payload = client.request.call_args.kwargs["json"]
    assert "managed_by eq 'r4t-ai'" in payload["filter"]
    assert "source_hash" in payload["select"]
    assert payload["vectorQueries"][0]["kind"] == "text"
    assert result[0]["document_id"] == "sla"
