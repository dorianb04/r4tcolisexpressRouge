from fastapi import Request
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from sqlalchemy import delete

from parcel_core.app import Caller, Database, create_app
from parcel_core.passwords import LoginSession, login, require_gateway, session_digest


class Login(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str = Field(min_length=1, max_length=64)
    password: SecretStr = Field(min_length=1, max_length=256)


def build_app(settings=None, engine=None):
    app = create_app("identity", settings, engine)
    if app.state.settings.auth_mode != "password":
        raise ValueError("Identity service requires explicit temporary password mode")

    @app.post("/identity/login")
    def sign_in(body: Login, request: Request, session: Database):
        require_gateway(request)
        return login(session, body.username, body.password.get_secret_value())

    @app.post("/identity/logout")
    def sign_out(request: Request, session: Database, principal: Caller):
        digest = session_digest(request.headers["authorization"][7:])
        session.execute(delete(LoginSession).where(LoginSession.digest == digest))
        session.commit()
        return {"signed_out": True}

    return app


def factory():
    return build_app()
