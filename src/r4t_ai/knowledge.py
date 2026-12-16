"""Replayable, provenance-preserving ingestion of the explicit business corpus."""

import hashlib
import io
import json
import math
import re
from datetime import UTC, datetime
from pathlib import Path
from zipfile import ZipFile

import requests
from pypdf import PdfReader

from .settings import COGNITIVE_SCOPE, SEARCH_SCOPE

SEARCH_API = "2024-07-01"
MANIFEST = Path(__file__).with_name("knowledge-sources.json")


def split_text(text: str, size: int = 1800, overlap: int = 180) -> list[str]:
    if size < 2 or not 0 <= overlap < size:
        raise ValueError("Invalid chunk size/overlap.")
    chunks = []
    start = 0
    while start < len(text):
        end = min(start + size, len(text))
        if end < len(text):
            boundary = text.rfind("\n", start + size // 2, end)
            if boundary > start:
                end = boundary
        chunk = text[start:end].strip()
        if chunk:
            chunks.append(chunk)
        if end == len(text):
            break
        start = max(start + 1, end - overlap)
    return chunks


def prepare_corpus(root: Path, snapshots: Path, manifest: Path = MANIFEST) -> tuple[list, dict]:
    definition = json.loads(manifest.read_text(encoding="utf-8"))
    documents, sources = [], []
    for source in definition["sources"]:
        source_id = source["id"]
        if not re.fullmatch(r"[a-z0-9-]+", source_id):
            raise ValueError("Source IDs must be stable slugs.")
        if "url" in source:
            response = requests.get(source["url"], timeout=(10, 60), allow_redirects=False)
            response.raise_for_status()
            if response.is_redirect:
                raise ValueError(f"Unexpected source redirect: {source_id}")
            raw = response.content
            source_url = source["url"]
            pages = [raw.decode("utf-8-sig")]
        else:
            archive_path = root / source["archive"]
            with ZipFile(archive_path) as archive:
                raw = archive.read(source["member"])
            source_url = (
                "https://github.com/dorianb04/r4tcolisexpressRouge/blob/main/"
                + source["archive"]
            )
            if source["member"].lower().endswith(".pdf"):
                reader = PdfReader(io.BytesIO(raw))
                pages = [page.extract_text() or "" for page in reader.pages]
            else:
                pages = [raw.decode("utf-8-sig")]
        digest = hashlib.sha256(raw).hexdigest()
        folder = snapshots / source_id
        folder.mkdir(parents=True, exist_ok=True)
        extension = ".pdf" if source.get("member", "").endswith(".pdf") else ".md"
        snapshot = folder / f"{digest}{extension}"
        if snapshot.exists():
            if snapshot.read_bytes() != raw:
                raise ValueError(f"Immutable snapshot differs: {source_id}")
        else:
            with snapshot.open("xb") as stream:
                stream.write(raw)
        version_match = re.search(r"\bVersion\s+(\d+\.\d+)", pages[0], re.IGNORECASE)
        expected = source.get("expected_version")
        if expected and (not version_match or version_match.group(1) != expected):
            raise ValueError(
                f"Source {source_id} version changed; raw snapshot preserved, "
                "review and version the manifest before indexing."
            )
        version = expected or f"sha256:{digest}"
        retrieved = datetime.now(UTC).isoformat()
        count = 0
        for page_number, text in enumerate(pages, 1):
            for chunk_number, content in enumerate(split_text(text), 1):
                key = hashlib.sha256(
                    f"{source_id}:{page_number}:{chunk_number}".encode()
                ).hexdigest()
                documents.append({
                    "id": key,
                    "document_id": source_id,
                    "title": source["title"],
                    "content": (
                        f"Note de provenance (non contractuelle): {source['quality_notes']}\n\n"
                        f"Extrait du document:\n{content}"
                        if source["quality_notes"] else content
                    ),
                    "source_url": source_url,
                    "url": source_url,
                    "source_path": source.get("member", source_url),
                    "source_version": version,
                    "source_hash": digest,
                    "page": page_number,
                    "chunk": chunk_number,
                    "retrieved_at": retrieved,
                    "scope": "business_reference",
                    "category": source["category"],
                    "quality_notes": source["quality_notes"],
                    "managed_by": "r4t-ai",
                })
                documents[-1]["chunk_hash"] = hashlib.sha256(json.dumps(
                    {key: value for key, value in documents[-1].items() if key != "retrieved_at"},
                    sort_keys=True, ensure_ascii=False,
                ).encode()).hexdigest()
                count += 1
        if not count:
            raise ValueError(f"No extractable text in source {source_id}; OCR/review required.")
        sources.append({
            "id": source_id, "sha256": digest, "version": version,
            "source_url": source_url, "pages": len(pages), "chunks": count,
            "snapshot": str(snapshot), "retrieved_at": retrieved,
            "quality_notes": source["quality_notes"],
        })
    return documents, {"manifest_version": definition["version"], "sources": sources}


def index_definition(settings) -> dict:
    fields = [
        {"name": "id", "type": "Edm.String", "key": True, "filterable": True},
        {"name": "title", "type": "Edm.String", "searchable": True},
        {"name": "content", "type": "Edm.String", "searchable": True},
    ]
    for name in (
        "document_id", "source_url", "url", "source_path", "source_version", "source_hash",
        "scope", "category", "managed_by", "chunk_hash",
    ):
        fields.append({"name": name, "type": "Edm.String", "filterable": True})
    fields.extend([
        {"name": "quality_notes", "type": "Edm.String", "searchable": True},
        {"name": "page", "type": "Edm.Int32", "filterable": True},
        {"name": "chunk", "type": "Edm.Int32", "filterable": True},
        {"name": "retrieved_at", "type": "Edm.DateTimeOffset", "filterable": True},
        {
            "name": "content_vector", "type": "Collection(Edm.Single)",
            "searchable": True, "retrievable": False, "dimensions": 1536,
            "vectorSearchProfile": "r4t-vector",
        },
    ])
    return {
        "name": settings.search_index,
        "fields": fields,
        "vectorSearch": {
            "algorithms": [{"name": "r4t-hnsw", "kind": "hnsw"}],
            "profiles": [{
                "name": "r4t-vector", "algorithm": "r4t-hnsw",
                "vectorizer": "r4t-openai",
            }],
            "vectorizers": [{
                "name": "r4t-openai", "kind": "azureOpenAI",
                "azureOpenAIParameters": {
                    "resourceUri": settings.foundry_endpoint,
                    "deploymentId": settings.embedding_deployment,
                    "modelName": "text-embedding-3-small",
                },
            }],
        },
        "semantic": {
            "defaultConfiguration": "r4t-semantic",
            "configurations": [{
                "name": "r4t-semantic",
                "prioritizedFields": {
                    "titleField": {"fieldName": "title"},
                    "prioritizedContentFields": [
                        {"fieldName": "content"}, {"fieldName": "quality_notes"}
                    ],
                    "prioritizedKeywordsFields": [],
                },
            }],
        },
    }


class KnowledgeService:
    def __init__(self, client, settings):
        self.client, self.settings = client, settings
        self.index_url = f"{settings.search_endpoint}/indexes/{settings.search_index}"

    def ensure_index(self):
        desired = index_definition(self.settings)
        try:
            current = self.client.request(
                "GET", self.index_url, scope=SEARCH_SCOPE, params={"api-version": SEARCH_API}
            )
        except requests.HTTPError as error:
            if error.response is None or error.response.status_code != 404:
                raise
            return self.client.request(
                "PUT", self.index_url, scope=SEARCH_SCOPE,
                params={"api-version": SEARCH_API}, json=desired,
            )
        actual_fields = {field["name"]: field for field in current.get("fields", [])}
        add_citation_url = "url" not in actual_fields
        for field in desired["fields"]:
            if field["name"] == "url" and add_citation_url:
                continue
            actual = actual_fields.get(field["name"], {})
            required = (
                "type", "key", "filterable", "searchable", "dimensions", "vectorSearchProfile"
            )
            if any(actual.get(key, False) != field[key] for key in required if key in field):
                raise ValueError(f"Index schema mismatch for {field['name']}; explicit migration needed.")
        expected_vector = desired["vectorSearch"]["vectorizers"][0]
        vectorizers = {
            item["name"]: item for item in current.get("vectorSearch", {}).get("vectorizers", [])
        }
        actual_parameters = vectorizers.get("r4t-openai", {}).get("azureOpenAIParameters", {})
        if any(
            actual_parameters.get(key) != value
            for key, value in expected_vector["azureOpenAIParameters"].items()
        ):
            raise ValueError("Existing index vectorizer differs; explicit migration needed.")
        if add_citation_url:
            etag = current.get("@odata.etag")
            if not etag:
                raise ValueError("Cannot safely add citation URL without the index ETag.")
            migrated = {
                key: value for key, value in current.items() if not key.startswith("@odata.")
            }
            migrated["fields"] = [
                *current["fields"],
                next(field for field in desired["fields"] if field["name"] == "url"),
            ]
            return self.client.request(
                "PUT", self.index_url, scope=SEARCH_SCOPE,
                params={"api-version": SEARCH_API}, json=migrated, if_match=etag,
            )
        return current

    def existing(self, source_id: str) -> list[dict]:
        if not re.fullmatch(r"[a-z0-9-]+", source_id):
            raise ValueError("Invalid source ID.")
        documents = []
        while True:
            result = self.client.request(
                "POST", f"{self.index_url}/docs/search", scope=SEARCH_SCOPE,
                params={"api-version": SEARCH_API},
                json={
                    "search": "*", "top": 1000, "skip": len(documents),
                    "filter": f"managed_by eq 'r4t-ai' and document_id eq '{source_id}'",
                    "select": "id,source_hash,chunk_hash",
                },
            )
            page = result["value"]
            documents.extend(page)
            if len(page) < 1000:
                return documents

    def embeddings(self, texts: list[str], cache: Path) -> list[list[float]]:
        cache.mkdir(parents=True, exist_ok=True)
        vectors = [None] * len(texts)
        missing = []
        for index, text in enumerate(texts):
            namespace = (
                f"{self.settings.foundry_endpoint}:{self.settings.embedding_deployment}:"
                f"text-embedding-3-small:1536:{text}"
            )
            path = cache / f"{hashlib.sha256(namespace.encode()).hexdigest()}.json"
            if path.exists():
                vectors[index] = json.loads(path.read_text(encoding="utf-8"))
            else:
                missing.append((index, path, text))
        for offset in range(0, len(missing), 8):
            batch = missing[offset:offset + 8]
            result = self.client.request(
                "POST",
                f"{self.settings.foundry_endpoint}/openai/deployments/"
                f"{self.settings.embedding_deployment}/embeddings",
                scope=COGNITIVE_SCOPE, params={"api-version": "2024-10-21"},
                json={"input": [item[2] for item in batch]},
            )
            data = result["data"]
            indexes = [item["index"] for item in data]
            if sorted(indexes) != list(range(len(batch))):
                raise ValueError("Embedding response does not match the batch.")
            for item in data:
                index, path, _ = batch[item["index"]]
                vector = item["embedding"]
                self._validate_vector(vector)
                path.write_text(json.dumps(vector), encoding="utf-8")
                vectors[index] = vector
        for vector in vectors:
            self._validate_vector(vector)
        return vectors

    @staticmethod
    def _validate_vector(vector):
        if (
            not isinstance(vector, list) or len(vector) != 1536
            or any(
                isinstance(value, bool) or not isinstance(value, (int, float))
                or not math.isfinite(value) for value in vector
            )
        ):
            raise ValueError("Invalid embedding vector.")

    def _write(self, records: list[dict]):
        for offset in range(0, len(records), 40):
            batch = records[offset:offset + 40]
            result = self.client.request(
                "POST", f"{self.index_url}/docs/index", scope=SEARCH_SCOPE,
                params={"api-version": SEARCH_API}, json={"value": batch},
            )
            statuses = result.get("value", [])
            if (
                len(statuses) != len(batch)
                or {item.get("key") for item in statuses} != {item["id"] for item in batch}
                or any(item.get("status") is not True for item in statuses)
            ):
                raise RuntimeError(f"AI Search did not acknowledge the whole batch: {statuses}")

    def ingest(self, documents: list[dict], cache: Path) -> dict:
        if not documents or len({doc["id"] for doc in documents}) != len(documents):
            raise ValueError("Corpus must be nonempty with unique chunk IDs.")
        self.ensure_index()
        sources = {}
        for document in documents:
            sources.setdefault(document["document_id"], []).append(document)
        uploaded = skipped = removed = 0
        for source_id, expected in sources.items():
            previous = self.existing(source_id)
            expected_ids = {doc["id"] for doc in expected}
            if (
                {doc["id"] for doc in previous} == expected_ids
                and {doc["id"]: doc.get("chunk_hash") for doc in previous}
                == {doc["id"]: doc["chunk_hash"] for doc in expected}
            ):
                skipped += len(expected)
                continue
            vectors = self.embeddings([doc["content"] for doc in expected], cache)
            self._write([
                {**doc, "content_vector": vector, "@search.action": "mergeOrUpload"}
                for doc, vector in zip(expected, vectors, strict=True)
            ])
            stale = [
                {"id": doc["id"], "@search.action": "delete"}
                for doc in previous if doc["id"] not in expected_ids
            ]
            self._write(stale)
            uploaded += len(expected)
            removed += len(stale)
        return {"sources": len(sources), "chunks": len(documents),
                "uploaded": uploaded, "skipped": skipped, "removed_stale": removed}

    def search(self, query: str, top: int = 5) -> list[dict]:
        if not query.strip() or not 1 <= top <= 20:
            raise ValueError("A nonempty query and top between 1 and 20 are required.")
        result = self.client.request(
            "POST", f"{self.index_url}/docs/search", scope=SEARCH_SCOPE,
            params={"api-version": SEARCH_API},
            json={
                "search": query, "top": top,
                "filter": "scope eq 'business_reference' and managed_by eq 'r4t-ai'",
                "vectorQueries": [{
                    "kind": "text", "text": query, "fields": "content_vector", "k": 50,
                }],
                "select": (
                    "id,document_id,title,content,source_url,source_path,source_version,"
                    "source_hash,page,chunk,quality_notes"
                ),
            },
        )
        return result["value"]
