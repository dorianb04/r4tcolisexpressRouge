import logging
import re
from dataclasses import dataclass
from os import environ
from urllib.parse import urljoin, urlsplit
from uuid import UUID

import httpx
import jwt
from fastapi import Header, HTTPException

logger = logging.getLogger("r4t.simulation")


@dataclass(frozen=True)
class Principal:
    owner: str
    can_approve: bool


class Auth:
    def __init__(self):
        self.mode = environ.get("R4T_AUTH_MODE", "entra")
        self.local_profile_switcher = False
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
        elif self.mode == "password":
            environment = environ.get("R4T_ENVIRONMENT")
            if environment not in {"dev", "local"} or (
                    environment == "local" and environ.get("CONTAINER_APP_NAME")):
                raise RuntimeError("Connexion temporaire reservee a dev/local.")
            self.identity_url = environ.get("R4T_SIMULATION_IDENTITY_URL", "").rstrip("/")
            parsed = urlsplit(self.identity_url)
            local_http = (environment == "local" and parsed.scheme == "http"
                          and parsed.hostname in {"127.0.0.1", "localhost"})
            if (not parsed.hostname or (parsed.scheme != "https" and not local_http)
                    or parsed.username or parsed.password or parsed.query or parsed.fragment
                    or parsed.path != "/identity"):
                raise RuntimeError("URL HTTPS du service Identity partage requise "
                                   "(HTTP loopback uniquement en local).")
            self.local_profile_switcher = (
                local_http and environ.get("R4T_SIMULATION_LOCAL_PROFILE_SWITCHER") == "1")
        else:
            raise RuntimeError("Mode d'authentification inconnu.")

    def identity_request(self, method: str, action: str, authorization=None, body=None) -> dict:
        if self.mode != "password":
            raise HTTPException(404, "Service indisponible dans ce mode.")
        headers = {"Authorization": authorization} if authorization else {}
        try:
            with httpx.Client(timeout=5, follow_redirects=False, trust_env=False) as client:
                response = client.request(
                    method, urljoin(f"{self.identity_url}/", action), headers=headers, json=body)
                if response.status_code in {400, 401, 403, 422, 429}:
                    raise HTTPException(response.status_code, "Connexion ou session refusee "
                                        "par le service partage.")
                response.raise_for_status()
                data = {} if response.status_code == 204 else response.json()
                if not isinstance(data, dict):
                    raise ValueError("Invalid identity response")
                return data
        except (httpx.HTTPError, ValueError) as exc:
            logger.error("simulation_identity_unavailable error_type=%s", type(exc).__name__)
            raise HTTPException(503, "Service de connexion partage indisponible ; "
                                "aucun acces local de remplacement.") from exc

    @staticmethod
    def session_header(authorization: str | None) -> str:
        if (not authorization or not authorization.startswith("Bearer r4t_demo_")
                or len(authorization) > 512 or re.search(r"\s", authorization[7:])):
            raise HTTPException(401, "Session temporaire requise.",
                                headers={"WWW-Authenticate": "Bearer"})
        return authorization

    def password_login(self, username: str, password: str) -> dict:
        data = self.identity_request("POST", "login",
                                     body={"username": username, "password": password})
        return self._login_session(data)

    def workshop_login(self, authorization: str | None) -> dict:
        if not self.local_profile_switcher:
            raise HTTPException(404, "Selection de profil indisponible.")
        previous = self.session_header(authorization) if authorization else None
        data = self.identity_request("POST", "/demo/session/atelier", previous)
        return self._login_session(data)

    def _login_session(self, data: dict) -> dict:
        token, expires = data.get("access_token"), data.get("expires_in")
        if (not isinstance(token, str) or data.get("token_type") != "Bearer"
                or type(expires) is not int or not 0 < expires <= 900):
            logger.error("simulation_identity_invalid_login_response")
            raise HTTPException(503, "Reponse du service de connexion invalide.")
        self.principal(f"Bearer {token}")
        return {"access_token": token, "token_type": "Bearer", "expires_in": expires}

    def password_logout(self, authorization: str | None):
        self.identity_request("POST", "logout", self.session_header(authorization))

    def principal(self, authorization: str | None = Header(default=None)) -> Principal:
        if self.mode == "local":
            return Principal("local-simulator", True)
        if self.mode == "password":
            data = self.identity_request("GET", "whoami", self.session_header(authorization))
            subject, roles = data.get("subject"), data.get("roles")
            if (not isinstance(subject, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,90}", subject)
                    or not isinstance(roles, list) or not all(isinstance(r, str) for r in roles)):
                logger.error("simulation_identity_invalid_principal")
                raise HTTPException(503, "Identite partagee invalide.")
            if not {"Workshop", "Driver", "Tour"}.intersection(roles):
                raise HTTPException(403, "Profil atelier, chauffeur ou superviseur requis.")
            return Principal(f"password:{subject}", "Tour" in roles)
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
