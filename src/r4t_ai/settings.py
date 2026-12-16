"""Non-secret deployment settings, overridable by the application environment."""

import os
from dataclasses import dataclass

FOUNDRY_SCOPE = "https://ai.azure.com/.default"
COGNITIVE_SCOPE = "https://cognitiveservices.azure.com/.default"
SEARCH_SCOPE = "https://search.azure.com/.default"


@dataclass(frozen=True)
class Settings:
    foundry_endpoint: str
    project_endpoint: str
    search_endpoint: str
    search_index: str = "r4t-knowledge-v1"
    model_deployment: str = "llm"
    decision_deployment: str = "decision"
    embedding_deployment: str = "embeddings"
    search_connection_id: str = ""

    @classmethod
    def from_env(cls) -> "Settings":
        account = "ais-dev-swc-r4t-clxp-0f36"
        project = "proj-dev-swc-r4t-clxp-0f36"
        base = os.environ.get(
            "FOUNDRY_ENDPOINT", f"https://{account}.services.ai.azure.com"
        ).rstrip("/")
        connection = (
            "/subscriptions/51398503-2173-4ae0-a22c-70ba3e7ba2c8"
            "/resourceGroups/rg-dev-swc-r4t-clxp-0f36"
            f"/providers/Microsoft.CognitiveServices/accounts/{account}"
            f"/projects/{project}/connections/ai-search"
        )
        return cls(
            foundry_endpoint=base,
            project_endpoint=os.environ.get(
                "FOUNDRY_PROJECT_ENDPOINT", f"{base}/api/projects/{project}"
            ).rstrip("/"),
            search_endpoint=os.environ.get(
                "AI_SEARCH_ENDPOINT", "https://srch-dev-swc-r4t-clxp-0f36.search.windows.net"
            ).rstrip("/"),
            search_index=os.environ.get("AI_SEARCH_INDEX", "r4t-knowledge-v1"),
            model_deployment=os.environ.get("FOUNDRY_MODEL_DEPLOYMENT", "llm"),
            decision_deployment=os.environ.get("FOUNDRY_DECISION_DEPLOYMENT", "decision"),
            embedding_deployment=os.environ.get("FOUNDRY_EMBEDDING_DEPLOYMENT", "embeddings"),
            search_connection_id=os.environ.get("AI_SEARCH_CONNECTION_ID", connection),
        )
