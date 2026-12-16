"""Temporary demonstrator identity provider; never issues or accepts Entra tokens."""

import hashlib
import hmac
import re
import secrets
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException, Request
from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, delete, select, true
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from parcel_core.auth import DEMO_PROFILES, Principal
from parcel_core.database import now

SESSION_SECONDS = 900
ITERATIONS = 600_000
ACCOUNTS = {**DEMO_PROFILES, "worker": ("demo-worker", "Worker")}


class IdentityBase(DeclarativeBase):
    pass


class Account(IdentityBase):
    __tablename__ = "r4t_login_account"
    subject: Mapped[str] = mapped_column(String(80), primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True)
    role: Mapped[str] = mapped_column(String(20))
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    failures: Mapped[int] = mapped_column(Integer, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime)
    expires_at: Mapped[datetime] = mapped_column(DateTime)


class Credential(IdentityBase):
    __tablename__ = "r4t_login_credential"
    subject: Mapped[str] = mapped_column(ForeignKey(Account.subject), primary_key=True)
    password_hash: Mapped[str] = mapped_column(String(256))


class LoginSession(IdentityBase):
    __tablename__ = "r4t_login_session"
    digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    subject: Mapped[str] = mapped_column(ForeignKey(Account.subject), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime, index=True)


def hash_password(password, *, salt=None):
    if not isinstance(password, str) or not 14 <= len(password) <= 256:
        raise ValueError("Demonstration passwords must contain 14 to 256 characters")
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), ITERATIONS)
    return f"pbkdf2_sha256${ITERATIONS}${salt}${digest.hex()}"


def verify_password(password, encoded):
    algorithm, iterations, salt, expected = encoded.split("$")
    if algorithm != "pbkdf2_sha256" or int(iterations) != ITERATIONS:
        raise ValueError("Unsupported password hash")
    actual = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), bytes.fromhex(salt), ITERATIONS
    )
    return hmac.compare_digest(actual.hex(), expected)


def require_gateway(request: Request):
    settings = request.app.state.settings
    if settings.environment != "local" and not hmac.compare_digest(
        request.headers.get("x-r4t-gateway-key", "").encode("utf-8"),
        settings.password_gateway_secret.encode("utf-8"),
    ):
        raise HTTPException(403, "Appel hors passerelle")


def session_digest(token):
    if not re.fullmatch(r"r4t_demo_[A-Za-z0-9_-]{43}", token):
        raise HTTPException(401, "Session invalide ou expirée")
    return hashlib.sha256(token.encode("ascii")).hexdigest()


def principal_for(session, token):
    row = session.execute(
        select(Account.subject, Account.role)
        .join(LoginSession, LoginSession.subject == Account.subject)
        .where(
            LoginSession.digest == session_digest(token),
            LoginSession.expires_at > now(),
            Account.active == true(),
            Account.expires_at > now(),
        )
    ).one_or_none()
    if row is None or row.role not in {role for _, role in ACCOUNTS.values()}:
        raise HTTPException(401, "Session invalide ou expirée")
    return Principal(row.subject, frozenset([row.role]))


def login(session, username, password):
    account = session.scalar(
        select(Account)
        .where(Account.username == username.strip().lower())
        .with_hint(Account, "WITH (UPDLOCK, ROWLOCK)", dialect_name="mssql")
    )
    credential = session.get(Credential, account.subject) if account else None
    # Unknown accounts have the same costly verification and public response.
    encoded = (
        credential.password_hash
        if credential
        else f"pbkdf2_sha256${ITERATIONS}${'0' * 32}${'0' * 64}"
    )
    valid = verify_password(password, encoded)
    current = now()
    locked = account and account.locked_until and account.locked_until > current
    usable = account and account.active and account.expires_at > current
    if not usable or not credential or locked or not valid:
        if usable and not locked:
            if account.locked_until:
                account.failures = 0
                account.locked_until = None
            account.failures += 1
            if account.failures >= 5:
                account.locked_until = current + timedelta(minutes=15)
        session.commit()
        raise HTTPException(401, "Identifiants invalides ou connexion temporairement indisponible")
    account.failures = 0
    account.locked_until = None
    session.execute(delete(LoginSession).where(LoginSession.expires_at <= current))
    existing = session.scalars(
        select(LoginSession)
        .where(LoginSession.subject == account.subject)
        .order_by(LoginSession.expires_at.desc(), LoginSession.digest)
    ).all()
    for previous in existing[4:]:
        session.delete(previous)
    token = "r4t_demo_" + secrets.token_urlsafe(32)
    expiry = min(current + timedelta(seconds=SESSION_SECONDS), account.expires_at)
    session.add(
        LoginSession(
            digest=session_digest(token),
            subject=account.subject,
            expires_at=expiry,
        )
    )
    session.commit()
    return {
        "access_token": token,
        "token_type": "Bearer",
        "expires_in": int((expiry - current).total_seconds()),
    }


def bootstrap_accounts(engine, passwords, *, rotate=False, expires_at=None):
    if set(passwords) != set(ACCOUNTS):
        raise ValueError("Exactly the six fictitious personas and the worker account are required")
    for password in passwords.values():
        if not isinstance(password, str) or not 14 <= len(password) <= 256:
            raise ValueError("Invalid bootstrap password")
    expiry = now() + timedelta(days=3)
    if expires_at:
        expiry = datetime.fromisoformat(expires_at)
        if expiry.tzinfo is None:
            raise ValueError("Account expiration requires an explicit timezone")
        expiry = expiry.astimezone(UTC).replace(tzinfo=None)
    if expiry <= now():
        raise ValueError("Demonstration accounts expired; renewal must be explicit")
    from parcel_core.database import sessions_for

    with sessions_for(engine)() as session:
        for username, (subject, role) in ACCOUNTS.items():
            account = session.get(Account, subject)
            if account is None:
                account = Account(subject=subject, username=username, role=role, expires_at=expiry)
                session.add(account)
                session.flush()
                session.add(
                    Credential(subject=subject, password_hash=hash_password(passwords[username]))
                )
                continue
            credential = session.get(Credential, subject)
            if account.username != username or account.role != role or credential is None:
                raise ValueError("Existing account differs from its fixed demonstration persona")
            if rotate:
                credential.password_hash = hash_password(passwords[username])
                account.failures = 0
                account.locked_until = None
                account.expires_at = expiry
                session.execute(delete(LoginSession).where(LoginSession.subject == subject))
            elif not verify_password(passwords[username], credential.password_hash):
                raise ValueError("Existing accounts differ; use explicit rotation, not migration")
            elif account.expires_at <= now():
                raise ValueError("Demonstration accounts expired; use explicit rotation")
        session.commit()
