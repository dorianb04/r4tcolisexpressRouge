"""APIM trust configuration; headers are never identity until both JWTs are verified."""

import os
from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True)
class ApimSettings:
    principal_id: str

    def __post_init__(self):
        if str(UUID(self.principal_id)) != self.principal_id:
            raise ValueError("An exact APIM managed-identity principal UUID is required.")

    @classmethod
    def from_env(cls) -> "ApimSettings | None":
        required = os.environ.get("R4T_REQUIRE_APIM", "false")
        if required not in {"true", "false"}:
            raise ValueError("R4T_REQUIRE_APIM must be true or false.")
        if required == "false":
            return None
        principal_id = os.environ.get("R4T_APIM_PRINCIPAL_ID")
        if not principal_id:
            raise ValueError("R4T_APIM_PRINCIPAL_ID is required in APIM mode.")
        return cls(principal_id)

    def verify_claims(self, claims: dict):
        # Exact MI object allowlist is sufficient; app-role assignment is not required.
        if claims.get("oid") != self.principal_id or "scp" in claims:
            raise ValueError("Only the configured app-only APIM identity is trusted.")
