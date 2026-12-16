"""SQL-backed AI host: uvicorn api.main:app --app-dir src.

Missing configuration fails startup. SQL/schema failures fail readiness. The
business warehouse directory/visibility contract is still missing, so readiness
remains 503 rather than declaring the partially connected host ready. No startup
migrations, demonstration seeds, policy fallback or remote probes are performed.
"""

from collections.abc import Callable
from contextlib import asynccontextmanager

from parcel_core.database import engine_for, sessions_for
from parcel_core.settings import Settings as BusinessSettings
from r4t_ai.business import BusinessData
from r4t_ai.fabricpolicy import FabricPolicyProvider
from r4t_ai.http import (
    EntraSettings,
    EvidenceProvider,
    WarehouseProvider,
    build_azure_services,
    create_app,
)

AI_AUDIENCE = "63a10b3a-7687-42a5-88ea-5d982d70067f"


def compose_business_api(
    *, evidence: EvidenceProvider, warehouses: WarehouseProvider, ready: Callable[[], bool],
):
    """Owner hook: actual authorized business providers, delegated Fabric, durable audit."""
    services = build_azure_services(
        evidence=evidence, warehouses=warehouses, ready=ready,
        policy_provider=FabricPolicyProvider.from_env(),
    )
    return create_app(identity=EntraSettings.from_env(), services=services)


def factory():
    """Compose the real read-only business adapters and delegated Azure bindings."""
    identity = EntraSettings.from_env()
    if identity is None or identity.audience != AI_AUDIENCE:
        raise ValueError("The dedicated AI Entra tenant and API audience are required.")
    settings = BusinessSettings.from_env()
    if settings.auth_mode != "entra":
        raise ValueError("The AI business adapters require verified Entra users, not demo auth.")
    engine = engine_for(settings)
    business = BusinessData(sessions_for(engine), identity.tenant_id)
    try:
        app = compose_business_api(
            evidence=business, warehouses=business, ready=business.ready,
        )
    except (ValueError, KeyError):
        engine.dispose()
        raise

    @asynccontextmanager
    async def lifespan(app):
        try:
            yield
        finally:
            engine.dispose()

    app.router.lifespan_context = lifespan
    return app


@asynccontextmanager
async def startup(application):
    # Keep offline OpenAPI export importable; no credentials or SQL work at import.
    # Serve only the fully composed routes after successful ASGI startup.
    configured = factory()
    application.router.routes[:] = configured.router.routes
    application.state = configured.state
    async with configured.router.lifespan_context(configured):
        yield


app = create_app(identity=EntraSettings.from_env())
app.router.lifespan_context = startup
