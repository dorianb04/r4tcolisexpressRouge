locals {
  suffix                    = var.name_suffix != "" ? var.name_suffix : random_id.resource_group_name_suffix[0].hex
  resource_suffix           = [lower(var.environment), lower(var.region), lower(var.domain), lower(var.workload), local.suffix]
  resource_suffix_kebabcase = join("-", local.resource_suffix)
  resource_suffix_lowercase = join("", local.resource_suffix)
  # Container Apps names are limited to 32 characters.
  resource_suffix_short = join("-", [lower(var.workload), lower(var.environment), local.suffix])

  # Abréviations du Cloud Adoption Framework.
  names = {
    log_analytics      = format("log-%s", local.resource_suffix_kebabcase)
    app_insights       = format("appi-%s", local.resource_suffix_kebabcase)
    api_management     = format("apim-%s", local.resource_suffix_kebabcase)
    key_vault          = format("kv%s", local.resource_suffix_lowercase)
    storage_account    = format("st%s", local.resource_suffix_lowercase)
    container_registry = format("cr%s", local.resource_suffix_lowercase)
    maps_account       = format("map-%s", local.resource_suffix_kebabcase)
    ai_services        = format("ais-%s", local.resource_suffix_kebabcase)
    ai_project         = format("proj-%s", local.resource_suffix_kebabcase)
    search_service     = format("srch-%s", local.resource_suffix_kebabcase)
    container_env      = format("cae-%s", local.resource_suffix_kebabcase)
    fabric_capacity    = format("fc%s", local.resource_suffix_lowercase)
  }

  # Une identité managée par rôle technique (moindre privilège). Les trois
  # applications web partagent « web » : elles n'appellent que l'API.
  identities = toset(["api", "web", "collector", "simulator"])

  # Une application par frontière de confiance (personas de la spécification).
  # Chaque clé correspond au dossier src/<clé>/Dockerfile construit par le pipeline.
  apps = {
    api = {
      identity = "api"
      personas = "Partenaires (API), applications web, agents Foundry"
      access   = "Entra ID (utilisateurs internes, partenaires)"
    }
    suivi = {
      identity = "web"
      personas = "Destinataires, expéditeurs particuliers et entreprises"
      access   = "Entra ID et droits sur les colis"
    }
    tour = {
      identity = "web"
      personas = "Responsable de la tour de contrôle, superviseurs de dépôt, support"
      access   = "Entra ID"
    }
    terrain = {
      identity = "web"
      personas = "Chauffeurs, agents de quai (application mobile)"
      access   = "Entra ID"
    }
  }

  jobs = {
    collector = { identity = "collector" }
    simulator = { identity = "simulator" }
  }

  app_names = { for key, app in local.apps : key => format("ca-%s-%s", key, local.resource_suffix_short) }
  job_names = { for key, job in local.jobs : key => format("caj-%s-%s", key, local.resource_suffix_short) }

  # L'URL de l'API se déduit du domaine de l'environnement : pas de dépendance
  # circulaire entre les applications.
  api_backend_url = format("https://%s.%s", local.app_names.api, azurerm_container_app_environment.this.default_domain)
  api_url         = local.api_backend_url

  resource_group_id = coalesce(
    try(data.azurerm_resource_group.this[0].id, null),
    try(azurerm_resource_group.this[0].id, null)
  )
  resource_group_name = coalesce(
    try(data.azurerm_resource_group.this[0].name, null),
    try(azurerm_resource_group.this[0].name, null)
  )
  resource_group_location = coalesce(
    try(data.azurerm_resource_group.this[0].location, null),
    try(azurerm_resource_group.this[0].location, null)
  )

  ai_location             = var.ai_location != "" ? var.ai_location : local.resource_group_location
  container_apps_location = var.container_apps_location != "" ? var.container_apps_location : local.resource_group_location

  tags = merge(
    var.tags,
    {
      Environment       = var.environment
      ProjectName       = "r4tcolisexpress"
      Domain            = var.domain
      Workload          = var.workload
      TypeOfDeployment  = "terraform"
      "SecurityControl" = "Ignore",
      "CostControl"     = "Ignore"
    }
  )

  # Configuration injectée dans les conteneurs (aucun secret : identités managées).
  common_env = {
    R4T_ENVIRONMENT                       = var.environment
    APPLICATIONINSIGHTS_CONNECTION_STRING = azurerm_application_insights.this.connection_string
  }

  fabric_env = {
    FABRIC_WORKSPACE_ID = fabric_workspace.this.id
    SQL_SERVER_FQDN     = fabric_sql_database.this.properties.server_fqdn
    SQL_DATABASE_NAME   = fabric_sql_database.this.properties.database_name
  }

  web_env = {
    for key in ["suivi", "tour", "terrain"] : key => merge(local.common_env, {
      R4T_APP     = key
      R4T_API_URL = local.api_url
      PORT        = tostring(var.app_port)
      }, var.parcel_enabled ? {
      R4T_BUSINESS_GATEWAY_URL = local.parcel_gateway_url
      R4T_PARCEL_AUTH_MODE     = local.password_auth_enabled ? "password" : "entra"
      R4T_API_TENANT_ID        = var.tenant_id
      R4T_API_AUDIENCE         = var.parcel_auth_audience
      R4T_PORTAL_CLIENT_ID     = var.parcel_portal_client_id
      AZURE_MAPS_CLIENT_ID     = azurerm_maps_account.this.x_ms_client_id
      R4T_DEMO_GALLERY         = tostring(var.environment == "dev")
      R4T_LOADING_WORKSHOP_URL = var.loading_enabled ? "https://${local.loading_web_name}.${azurerm_container_app_environment.this.default_domain}" : ""
    } : {})
  }

  app_env = merge(local.web_env, {
    api = merge(local.common_env, local.fabric_env, {
      R4T_APP                            = "api"
      R4T_API_TENANT_ID                  = var.tenant_id
      R4T_API_AUDIENCE                   = var.api_auth_audience
      R4T_REQUIRE_APIM                   = tostring(var.apim_enabled)
      R4T_APIM_PRINCIPAL_ID              = var.apim_enabled ? azurerm_api_management.gateway[0].identity[0].principal_id : ""
      R4T_OBO_CLIENT_ID                  = trimprefix(var.api_auth_audience, "api://")
      R4T_OBO_MANAGED_IDENTITY_CLIENT_ID = azurerm_user_assigned_identity.workload["api"].client_id
      R4T_FABRIC_BACKEND_URL             = var.fabric_registry_backend_url
      R4T_FABRIC_PUBLISHABLE_KEY         = var.fabric_registry_publishable_key
      PORT                               = tostring(var.app_port)
      KUSTO_QUERY_URI                    = fabric_eventhouse.this.properties.query_service_uri
      KQL_DATABASE_NAME                  = fabric_kql_database.positions.display_name
      PROOFS_BLOB_ENDPOINT               = azurerm_storage_account.proofs.primary_blob_endpoint
      PROOFS_CONTAINER                   = azurerm_storage_container.proofs.name
      AZURE_MAPS_CLIENT_ID               = azurerm_maps_account.this.x_ms_client_id
      FOUNDRY_ENDPOINT                   = azurerm_cognitive_account.foundry.endpoint
      FOUNDRY_PROJECT_ENDPOINT           = format("https://%s.services.ai.azure.com/api/projects/%s", azurerm_cognitive_account.foundry.custom_subdomain_name, azurerm_cognitive_account_project.this.name)
      AI_SEARCH_ENDPOINT                 = var.ai_search_enabled ? format("https://%s.search.windows.net", azurerm_search_service.this[0].name) : ""
      AI_AUDIT_BLOB_ENDPOINT             = azurerm_storage_account.proofs.primary_blob_endpoint
      AI_AUDIT_CONTAINER                 = azurerm_storage_container.ai_audit.name
    })
  })

  job_env = {
    collector = merge(local.common_env, local.fabric_env, var.parcel_enabled ? local.parcel_job_env : {}, {
      R4T_JOB                    = "collector"
      KEY_VAULT_URI              = azurerm_key_vault.this.vault_uri
      EVENTS_API_URL             = var.events_api_url
      EVENTS_API_KEY_SECRET_NAME = var.events_api_key_secret_name
    })
    simulator = merge(local.common_env, var.parcel_enabled ? local.parcel_job_env : {}, {
      R4T_JOB                 = "simulator"
      FABRIC_WORKSPACE_ID     = fabric_workspace.this.id
      EVENTSTREAM_ID          = fabric_eventstream.positions.id
      EVENTSTREAM_SOURCE_NAME = "positions-camions"
      R4T_API_URL             = local.api_url
      POSITIONS_SIMULATED     = "true"
      POSITIONS_PERIOD_SEC    = "30"
    })
  }
}
