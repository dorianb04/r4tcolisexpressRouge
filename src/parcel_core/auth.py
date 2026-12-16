from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from functools import lru_cache

import jwt
from fastapi import HTTPException, Request
from jwt import PyJWKClient

from parcel_core.settings import Settings

ROLES = {"Client", "Sender", "Workshop", "Driver", "Tour", "Support", "Worker"}
DEMO_PROFILES = {
    "client": ("demo-client", "Client"),
    "expediteur": ("demo-sender", "Sender"),
    "atelier": ("demo-workshop", "Workshop"),
    "chauffeur": ("demo-driver", "Driver"),
    "superviseur": ("demo-tour", "Tour"),
    "support": ("demo-support", "Support"),
}


@dataclass(frozen=True)
class Principal:
    subject: str
    roles: frozenset[str]

    def require(self, *roles):
        if not self.roles.intersection(roles):
            raise HTTPException(403, "Action non autorisée pour ce profil")


@lru_cache(maxsize=8)
def jwks(tenant: str):
    return PyJWKClient(
        f"https://login.microsoftonline.com/{tenant}/discovery/v2.0/keys",
        cache_keys=True,
        lifespan=300,
        timeout=10,
    )


def decode_entra(token: str, settings: Settings):
    key = jwks(settings.tenant).get_signing_key_from_jwt(token)
    return jwt.decode(
        token,
        key.key,
        algorithms=["RS256"],
        audience=settings.audience,
        issuer=f"https://login.microsoftonline.com/{settings.tenant}/v2.0",
        options={"require": ["exp", "iat", "iss", "aud", "tid", "oid", "ver"]},
    )


def authenticate(request: Request) -> Principal:
    settings = request.app.state.settings
    bearer = request.headers.get("authorization", "")
    if not bearer.startswith("Bearer "):
        raise HTTPException(401, "Connexion requise", headers={"WWW-Authenticate": "Bearer"})
    if settings.auth_mode == "password":
        from parcel_core.passwords import principal_for, require_gateway

        require_gateway(request)
        with request.app.state.sessions() as session:
            return principal_for(session, bearer[7:])
    try:
        token = bearer[7:]
        if settings.auth_mode == "demo":
            claims = jwt.decode(
                token,
                settings.demo_secret,
                algorithms=["HS256"],
                audience="r4t-local",
                issuer="r4t-local",
                options={"require": ["exp", "sub", "roles"]},
            )
        else:
            gateway = decode_entra(token, settings) if settings.gateway_principal_id else None
            if gateway is not None:
                if (
                    gateway.get("oid") != settings.gateway_principal_id
                    or gateway.get("tid") != settings.tenant
                ):
                    raise HTTPException(403, "Appel hors passerelle")
                forwarded = request.headers.get("x-r4t-user-authorization", "")
                if not forwarded.startswith("Bearer "):
                    raise HTTPException(401, "Identité utilisateur absente")
                token = forwarded[7:]
            claims = decode_entra(token, settings)
            if claims["tid"] != settings.tenant or claims.get("ver") != "2.0":
                raise HTTPException(401, "Tenant non autorisé")
            if "access_as_user" not in claims.get("scp", "").split() and (
                "R4T.Worker" not in claims.get("roles", []) or claims.get("scp")
            ):
                raise HTTPException(403, "Permission access_as_user requise")
        roles = frozenset(
            r.removeprefix("R4T.")
            for r in claims.get("roles", [])
            if r.removeprefix("R4T.") in ROLES
        )
        if not roles:
            raise HTTPException(403, "Aucun rôle métier attribué")
        return Principal(claims.get("oid") or claims["sub"], roles)
    except (jwt.PyJWTError, jwt.PyJWKClientError) as exc:
        raise HTTPException(401, "Jeton invalide ou expiré") from exc


def demo_token(settings: Settings, profile: str):
    if settings.auth_mode != "demo":
        raise HTTPException(404, "Not found")
    if profile not in DEMO_PROFILES:
        raise HTTPException(422, "Profil de démonstration inconnu")
    subject, role = DEMO_PROFILES[profile]
    now = datetime.now(UTC)
    return jwt.encode(
        {
            "sub": subject,
            "roles": [f"R4T.{role}"],
            "iss": "r4t-local",
            "aud": "r4t-local",
            "iat": now,
            "exp": now + timedelta(hours=2),
        },
        settings.demo_secret,
        algorithm="HS256",
    )
