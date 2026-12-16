import os
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Settings:
    environment: str = "local"
    auth_mode: str = "entra"
    tenant: str = ""
    audience: str = ""
    gateway_principal_id: str = ""
    demo_secret: str = ""
    database_url: str = ""
    maps_client_id: str = ""
    maps_mode: str = "azure"
    proof_directory: str = ".local/proofs"
    proof_endpoint: str = ""
    delay_minutes: int = 15
    vision_endpoint: str = ""
    vision_deployment: str = "decision"
    password_gateway_secret: str = field(default="", repr=False)

    @classmethod
    def from_env(cls):
        return cls(
            environment=os.getenv("R4T_ENVIRONMENT", "local"),
            auth_mode=os.getenv("R4T_PARCEL_AUTH_MODE", "entra"),
            tenant=os.getenv("R4T_API_TENANT_ID", ""),
            audience=os.getenv("R4T_API_AUDIENCE", ""),
            gateway_principal_id=os.getenv("R4T_APIM_PRINCIPAL_ID", ""),
            demo_secret=os.getenv("R4T_DEMO_SECRET", ""),
            database_url=os.getenv("R4T_DATABASE_URL", ""),
            maps_client_id=os.getenv("AZURE_MAPS_CLIENT_ID", ""),
            maps_mode=os.getenv("R4T_MAPS_MODE", "azure"),
            proof_directory=os.getenv("R4T_PROOF_DIRECTORY", ".local/proofs"),
            proof_endpoint=os.getenv("PROOFS_BLOB_ENDPOINT", ""),
            delay_minutes=int(os.getenv("R4T_DELAY_MINUTES", "15")),
            vision_endpoint=os.getenv("R4T_DAMAGE_FOUNDRY_ENDPOINT", ""),
            vision_deployment=os.getenv("R4T_DAMAGE_FOUNDRY_DEPLOYMENT", "decision"),
            password_gateway_secret=os.getenv("R4T_PASSWORD_GATEWAY_SECRET", ""),
        )

    def validate(self, *, require_gateway=True):
        if self.auth_mode not in {"entra", "demo", "password"}:
            raise ValueError("Unsupported authentication mode")
        if self.auth_mode == "demo" and (self.environment != "local" or len(self.demo_secret) < 32):
            raise ValueError("Demo authentication requires local mode and a 32-character secret")
        if self.auth_mode == "entra" and (not self.tenant or not self.audience):
            raise ValueError("Entra tenant and audience are required")
        if self.auth_mode == "password":
            if self.environment not in {"local", "dev"}:
                raise ValueError("Password identity is restricted to the local/dev demonstrator")
            if (
                require_gateway
                and self.environment != "local"
                and len(self.password_gateway_secret) < 32
            ):
                raise ValueError("Password identity requires a private APIM gateway credential")
        if (
            self.environment != "local"
            and self.auth_mode == "entra"
            and not self.gateway_principal_id
        ):
            raise ValueError("Cloud business APIs require the trusted APIM principal")
        if self.maps_mode not in {"azure", "fixture"}:
            raise ValueError("Unsupported Maps mode")
        if self.maps_mode == "fixture" and self.environment != "local":
            raise ValueError("Fixture routes are local-only")
        if self.delay_minutes < 0:
            raise ValueError("Delay threshold cannot be negative")
