variable "loading_enabled" {
  description = "Deploy the separate loading workshop in the existing dev environment, after reviewing the additional Container Apps"
  type        = bool
  default     = false
  validation {
    condition     = !var.loading_enabled || (var.environment == "dev" && var.parcel_enabled && var.parcel_password_auth && var.apim_enabled)
    error_message = "The loading demonstrator requires dev and the existing password-enabled parcel Identity behind APIM."
  }
}

variable "loading_lot_id" {
  description = "Existing immutable synthetic TransportSimulationLots identifier; never generates fallback data"
  type        = string
  default     = "PARIS-20261217-V1"
  validation {
    condition     = can(regex("^[A-Za-z0-9_-]{1,64}$", var.loading_lot_id))
    error_message = "The synthetic loading lot identifier must contain 1 to 64 letters, numbers, underscores or hyphens."
  }
}

locals {
  loading_api_name = format("ca-loading-api-%s", local.resource_suffix_short)
  loading_web_name = format("ca-loading-web-%s", local.resource_suffix_short)
  loading_sql_url = format("mssql+pyodbc:///?odbc_connect=%s", urlencode(format(
    "Driver={ODBC Driver 18 for SQL Server};Server=tcp:%s;Database=%s;Encrypt=yes;TrustServerCertificate=no;Connection Timeout=10;",
    fabric_sql_database.this.properties.server_fqdn,
    fabric_sql_database.this.properties.database_name
  )))
}

resource "azurerm_user_assigned_identity" "loading" {
  count               = var.loading_enabled ? 1 : 0
  name                = format("id-loading-api-%s", local.resource_suffix_kebabcase)
  resource_group_name = local.resource_group_name
  location            = local.resource_group_location
  tags                = local.tags
}

resource "azurerm_role_assignment" "loading_acr" {
  count                = var.loading_enabled ? 1 : 0
  scope                = azurerm_container_registry.this.id
  role_definition_name = "AcrPull"
  principal_id         = azurerm_user_assigned_identity.loading[0].principal_id
  principal_type       = "ServicePrincipal"
}

resource "azurerm_role_assignment" "loading_maps" {
  count                = var.loading_enabled ? 1 : 0
  scope                = azurerm_maps_account.this.id
  role_definition_name = "Azure Maps Data Reader"
  principal_id         = azurerm_user_assigned_identity.loading[0].principal_id
  principal_type       = "ServicePrincipal"
}

resource "azurerm_container_app" "loading_api" {
  count                        = var.loading_enabled ? 1 : 0
  name                         = local.loading_api_name
  resource_group_name          = local.resource_group_name
  container_app_environment_id = azurerm_container_app_environment.this.id
  revision_mode                = "Single"
  workload_profile_name        = "Consumption"
  tags                         = merge(local.tags, { Personas = "Atelier, superviseur", Access = "Internal; shared temporary Identity" })

  identity {
    type         = "UserAssigned"
    identity_ids = [azurerm_user_assigned_identity.loading[0].id]
  }
  registry {
    server   = azurerm_container_registry.this.login_server
    identity = azurerm_user_assigned_identity.loading[0].id
  }
  ingress {
    external_enabled           = false
    target_port                = 8080
    transport                  = "http"
    allow_insecure_connections = false
    traffic_weight {
      latest_revision = true
      percentage      = 100
    }
  }
  template {
    min_replicas = var.app_min_replicas
    max_replicas = var.app_max_replicas
    container {
      name   = "loading-api"
      image  = lookup(var.component_images, "loading-api", "")
      cpu    = 0.5
      memory = "1Gi"
      dynamic "env" {
        for_each = merge(local.common_env, {
          AZURE_CLIENT_ID                               = azurerm_user_assigned_identity.loading[0].client_id
          AZURE_MAPS_CLIENT_ID                          = azurerm_maps_account.this.x_ms_client_id
          R4T_AUTH_MODE                                 = "password"
          R4T_SIMULATION_IDENTITY_URL                   = "${local.parcel_gateway_url}/identity"
          R4T_SIMULATION_LOCAL_PROFILE_SWITCHER         = "0"
          R4T_SIMULATION_GENERATIVE_EXPLANATION_ENABLED = "0"
          R4T_SIMULATION_DB_URL                         = local.loading_sql_url
          R4T_SIMULATION_ORDERS_SOURCE                  = "fabric"
          R4T_SIMULATION_LOT_ID                         = var.loading_lot_id
        })
        content {
          name  = env.key
          value = env.value
        }
      }
      liveness_probe {
        transport = "HTTP"
        port      = 8080
        path      = "/healthz"
      }
      readiness_probe {
        transport = "HTTP"
        port      = 8080
        path      = "/readyz"
      }
    }
    http_scale_rule {
      name                = "http"
      concurrent_requests = "20"
    }
  }
  lifecycle {
    precondition {
      condition = (
        can(regex("@sha256:[0-9a-f]{64}$", lookup(var.component_images, "loading-api", ""))) &&
        startswith(lookup(var.component_images, "loading-api", ""), "${azurerm_container_registry.this.login_server}/")
      )
      error_message = "component_images[loading-api] must be an immutable SHA-256 image from the existing ACR, built with src/api/Dockerfile.loading."
    }
  }
  depends_on = [azurerm_role_assignment.loading_acr, azurerm_role_assignment.loading_maps]
}

resource "azurerm_container_app" "loading_web" {
  count                        = var.loading_enabled ? 1 : 0
  name                         = local.loading_web_name
  resource_group_name          = local.resource_group_name
  container_app_environment_id = azurerm_container_app_environment.this.id
  revision_mode                = "Single"
  workload_profile_name        = "Consumption"
  tags                         = merge(local.tags, { Personas = "Atelier, superviseur", Access = "Shared temporary Identity" })

  identity {
    type         = "UserAssigned"
    identity_ids = [azurerm_user_assigned_identity.workload["web"].id]
  }
  registry {
    server   = azurerm_container_registry.this.login_server
    identity = azurerm_user_assigned_identity.workload["web"].id
  }
  ingress {
    external_enabled           = true
    target_port                = 8080
    transport                  = "http"
    allow_insecure_connections = false
    traffic_weight {
      latest_revision = true
      percentage      = 100
    }
  }
  template {
    min_replicas = var.app_min_replicas
    max_replicas = var.app_max_replicas
    container {
      name   = "loading-web"
      image  = lookup(var.component_images, "loading-web", "")
      cpu    = 0.25
      memory = "0.5Gi"
      env {
        name  = "R4T_API_URL"
        value = "https://${azurerm_container_app.loading_api[0].ingress[0].fqdn}"
      }
      liveness_probe {
        transport = "HTTP"
        port      = 8080
        path      = "/healthz"
      }
      readiness_probe {
        transport = "HTTP"
        port      = 8080
        path      = "/healthz"
      }
    }
    http_scale_rule {
      name                = "http"
      concurrent_requests = "50"
    }
  }
  lifecycle {
    precondition {
      condition = (
        can(regex("@sha256:[0-9a-f]{64}$", lookup(var.component_images, "loading-web", ""))) &&
        startswith(lookup(var.component_images, "loading-web", ""), "${azurerm_container_registry.this.login_server}/")
      )
      error_message = "component_images[loading-web] must be an immutable SHA-256 image from the existing ACR, built with src/terrain/Dockerfile.loading."
    }
  }
  depends_on = [azurerm_role_assignment.this]
}

output "loading_workshop" {
  description = "Additional workshop endpoints and the dedicated SQL principal; SQL permissions must be granted separately"
  value = var.loading_enabled ? {
    web_url               = "https://${azurerm_container_app.loading_web[0].ingress[0].fqdn}"
    internal_api_url      = "https://${azurerm_container_app.loading_api[0].ingress[0].fqdn}"
    sql_principal_name    = azurerm_user_assigned_identity.loading[0].name
    sql_principal_id      = azurerm_user_assigned_identity.loading[0].principal_id
    sql_managed_client_id = azurerm_user_assigned_identity.loading[0].client_id
    lot_id                = var.loading_lot_id
  } : null
}
