from dataclasses import dataclass
from os import environ
from uuid import UUID

import jwt
from fastapi import Header, HTTPException


@dataclass(frozen=True)
class Principal:
    owner: str
    can_approve: bool


class Auth:
    def __init__(self):
        self.mode = environ.get("R4T_AUTH_MODE", "entra")
        self.tenant = environ.get("R4T_TENANT_ID", "")
        self.audience = environ.get("R4T_API_AUDIENCE", "")
        self.client = environ.get("R4T_SPA_CLIENT_ID", "")
        self.scope = environ.get("R4T_API_SCOPE", "")
        if self.mode == "local":
            if environ.get("R4T_ENVIRONMENT") != "local" or environ.get("CONTAINER_APP_NAME"):
                raise RuntimeError("Authentification locale interdite hors environnement local.")
        elif self.mode == "entra":
            UUID(self.tenant)
            UUID(self.client)
            if not self.audience or not self.scope:
                raise RuntimeError("Configuration Entra incomplete ; demarrage refuse.")
            self.issuer = f"https://login.microsoftonline.com/{self.tenant}/v2.0"
            self.jwks = jwt.PyJWKClient(
                f"https://login.microsoftonline.com/{self.tenant}/discovery/v2.0/keys",
                timeout=5, cache_jwk_set=True, lifespan=3600)
        else:
            raise RuntimeError("Mode d'authentification inconnu.")

    def principal(self, authorization: str | None = Header(default=None)) -> Principal:
        if self.mode == "local":
            return Principal("local-simulator", True)
        if not authorization or not authorization.startswith("Bearer "):
            raise HTTPException(401, "Authentification requise.", headers={"WWW-Authenticate": "Bearer"})
        token = authorization[7:]
        try:
            key = self.jwks.get_signing_key_from_jwt(token)
            claims = jwt.decode(token, key.key, algorithms=["RS256"],
                                audience=self.audience, issuer=self.issuer,
                                options={"require": ["exp", "iat", "nbf", "oid", "tid", "sub"]})
            if (claims["tid"] != self.tenant
                    or claims.get("azp") != self.client
                    or "Simulation.Access" not in claims.get("scp", "").split()):
                raise HTTPException(403, "Portee Simulation.Access requise.")
            owner = str(UUID(claims["oid"]))
            return Principal(owner, "Simulation.Supervisor" in claims.get("roles", []))
        except jwt.PyJWKClientConnectionError as exc:
            raise HTTPException(503, "Verification d'identite temporairement indisponible.") from exc
        except (jwt.PyJWTError, ValueError) as exc:
            raise HTTPException(401, "Jeton invalide.", headers={"WWW-Authenticate": "Bearer"}) from exc
