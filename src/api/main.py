"""Safe unconfigured host; replace composition in source when owner providers are ready."""

from r4t_ai.http import EntraSettings, create_app

# Business evidence, active policy and durable audit must be wired by the owning API.
# Liveness is available; readiness and AI calls fail closed until this is done.
app = create_app(identity=EntraSettings.from_env())
