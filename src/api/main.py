"""Safe unconfigured host; replace composition in source when owner providers are ready."""

from collections.abc import Callable

from r4t_ai.fabricpolicy import FabricPolicyProvider
from r4t_ai.http import (
    EntraSettings,
    EvidenceProvider,
    WarehouseProvider,
    build_azure_services,
    create_app,
)


def compose_business_api(
    *, evidence: EvidenceProvider, warehouses: WarehouseProvider, ready: Callable[[], bool],
):
    """Owner hook: actual authorized business providers, delegated Fabric, durable audit."""
    services = build_azure_services(
        evidence=evidence, warehouses=warehouses, ready=ready,
        policy_provider=FabricPolicyProvider.from_env(),
    )
    return create_app(identity=EntraSettings.from_env(), services=services)

# Business evidence, active policy and durable audit must be wired by the owning API.
# Liveness is available; readiness and AI calls fail closed until this is done.
app = create_app(identity=EntraSettings.from_env())
