# The existing AI API and shared APIM remain owned by their original modules.
variable "parcel_enabled" {
  description = "Deploy the parcel demonstrator after APIM and the selected identity provider are configured"
  type        = bool
  default     = false
}

variable "parcel_auth_audience" {
  description = "Client UUID of the business API registration from infra/parcel-access"
  type        = string
  default     = ""
}

variable "parcel_portal_client_id" {
  description = "Public SPA client UUID from infra/parcel-access"
  type        = string
  default     = ""
}

variable "parcel_eventhub_namespace" {
  description = "Non-secret Entra namespace of the Fabric Custom Endpoint"
  type        = string
  default     = ""
}

variable "parcel_eventhub_name" {
  description = "Non-secret event hub name of the Fabric Custom Endpoint"
  type        = string
  default     = ""
}

variable "component_images" {
  description = "Immutable release image references keyed by component; supplied by CD"
  type        = map(string)
  default     = {}
}

variable "parcel_delay_minutes" {
  description = "Alert when ETA drift from initial commitment strictly exceeds this threshold"
  type        = number
  default     = 15
  validation {
    condition     = var.parcel_delay_minutes >= 0 && var.parcel_delay_minutes <= 1440 && floor(var.parcel_delay_minutes) == var.parcel_delay_minutes
    error_message = "Delay threshold must be a whole number between 0 and 1440 minutes."
  }
}

variable "parcel_migration_command" {
  description = "Explicit manual data job command; normal releases always use migrate"
  type        = string
  default     = "migrate"
  validation {
    condition     = contains(["prepare-auth-schema", "prepare-receipt-schema", "prepare-quality-schema", "prepare-loading-schema", "migrate-business", "seed-global", "migrate", "seed", "import-existing", "rotate-accounts"], var.parcel_migration_command)
    error_message = "Unsupported data job command."
  }
}

variable "parcel_demo_bindings" {
  description = "Synthetic demonstration parcel/warehouse/tour grants keyed by test user object ID"
  type        = map(tuple([string, string]))
  default     = {}
}

locals {
  parcel_gateway_url = var.apim_enabled ? azurerm_api_management.gateway[0].gateway_url : ""
  parcel_services = var.parcel_enabled ? merge({
    operations = { personas = "Atelier, chauffeur, superviseur", identity = "operations" }
    tracking   = { personas = "Client, expediteur, support", identity = "tracking" }
    mobility   = { personas = "Tour de controle, simulateur", identity = "mobility" }
    }, local.password_auth_enabled ? {
    identity = { personas = "Comptes fictifs du demonstrateur", identity = "identity" }
  } : {}) : {}
  parcel_identities = var.parcel_enabled ? toset(concat(
    ["operations", "tracking", "mobility", "migrator"],
    local.password_auth_enabled ? ["identity"] : []
  )) : toset([])
  parcel_names = {
    for key in ["operations", "tracking", "mobility", "migrator", "identity"] :
    key => format("ca-%s-%s", key, local.resource_suffix_short)
  }
  parcel_urls = {
    for key in keys(local.parcel_services) :
    key => format("https://%s.%s", local.parcel_names[key], azurerm_container_app_environment.this.default_domain)
  }
  parcel_origins = [
    for key in ["suivi", "tour", "terrain"] :
    format("https://%s.%s", local.app_names[key], azurerm_container_app_environment.this.default_domain)
  ]
  parcel_env = merge(local.common_env, local.fabric_env, {
    R4T_API_TENANT_ID       = var.tenant_id
    R4T_API_AUDIENCE        = var.parcel_auth_audience
    R4T_PARCEL_AUTH_MODE    = local.password_auth_enabled ? "password" : "entra"
    R4T_APIM_PRINCIPAL_ID   = var.apim_enabled ? azurerm_api_management.gateway[0].identity[0].principal_id : ""
    R4T_ALLOWED_ORIGINS     = join(",", local.parcel_origins)
    R4T_MAPS_MODE           = "azure"
    R4T_DELAY_MINUTES       = tostring(var.parcel_delay_minutes)
    R4T_PASSWORD_EXPIRES_AT = local.password_expiration
  })
  parcel_job_env = merge(local.parcel_env, {
    R4T_BUSINESS_GATEWAY_URL = var.apim_enabled ? azurerm_api_management.gateway[0].gateway_url : ""
    R4T_EVENTHUB_NAMESPACE   = var.parcel_eventhub_namespace
    R4T_EVENTHUB_NAME        = var.parcel_eventhub_name
  })
}

resource "azurerm_user_assigned_identity" "parcel" {
  for_each            = local.parcel_identities
  name                = format("id-%s-%s", each.key, local.resource_suffix_kebabcase)
  resource_group_name = local.resource_group_name
  location            = local.resource_group_location
  tags                = local.tags
}

resource "azurerm_role_assignment" "parcel_acr" {
  for_each             = local.parcel_identities
  scope                = azurerm_container_registry.this.id
  role_definition_name = "AcrPull"
  principal_id         = azurerm_user_assigned_identity.parcel[each.key].principal_id
  principal_type       = "ServicePrincipal"
}

resource "azurerm_role_assignment" "mobility_maps" {
  count                = var.parcel_enabled ? 1 : 0
  scope                = azurerm_maps_account.this.id
  role_definition_name = "Azure Maps Data Reader"
  principal_id         = azurerm_user_assigned_identity.parcel["mobility"].principal_id
  principal_type       = "ServicePrincipal"
}

resource "azurerm_role_assignment" "operations_proofs" {
  count                = var.parcel_enabled ? 1 : 0
  scope                = azurerm_storage_container.proofs.id
  role_definition_name = "Storage Blob Data Contributor"
  principal_id         = azurerm_user_assigned_identity.parcel["operations"].principal_id
  principal_type       = "ServicePrincipal"
}

resource "azurerm_role_assignment" "operations_vision" {
  count                = var.parcel_enabled ? 1 : 0
  scope                = azurerm_cognitive_account.foundry.id
  role_definition_name = "Cognitive Services OpenAI User"
  principal_id         = azurerm_user_assigned_identity.parcel["operations"].principal_id
  principal_type       = "ServicePrincipal"
}

resource "azurerm_role_definition" "parcel_decision_inference" {
  count             = var.parcel_enabled ? 1 : 0
  name              = format("r4t-decision-inference-%s", local.resource_suffix_short)
  scope             = local.resource_group_id
  description       = "Call Foundry provider inference without keys or administration"
  assignable_scopes = [local.resource_group_id]

  permissions {
    actions      = []
    data_actions = ["Microsoft.CognitiveServices/accounts/AIServices/providers/action"]
  }
}

resource "azurerm_role_assignment" "operations_decision" {
  count              = var.parcel_enabled ? 1 : 0
  scope              = azurerm_cognitive_account.foundry.id
  role_definition_id = azurerm_role_definition.parcel_decision_inference[0].role_definition_resource_id
  principal_id       = azurerm_user_assigned_identity.parcel["operations"].principal_id
  principal_type     = "ServicePrincipal"
}

resource "azurerm_role_assignment" "migrator_maps" {
  count                = var.parcel_enabled ? 1 : 0
  scope                = azurerm_maps_account.this.id
  role_definition_name = "Azure Maps Data Reader"
  principal_id         = azurerm_user_assigned_identity.parcel["migrator"].principal_id
  principal_type       = "ServicePrincipal"
}

resource "azurerm_role_assignment" "migrator_proofs" {
  count                = var.parcel_enabled && var.parcel_migration_command == "seed-global" ? 1 : 0
  scope                = azurerm_storage_container.proofs.id
  role_definition_name = "Storage Blob Data Contributor"
  principal_id         = azurerm_user_assigned_identity.parcel["migrator"].principal_id
  principal_type       = "ServicePrincipal"
}

resource "fabric_workspace_role_assignment" "parcel" {
  for_each     = toset([for key in local.parcel_identities : key if key != "identity"])
  workspace_id = fabric_workspace.this.id
  role         = each.key == "migrator" ? "Contributor" : "Viewer"
  principal = {
    id   = azurerm_user_assigned_identity.parcel[each.key].principal_id
    type = "ServicePrincipal"
  }
}

resource "azurerm_container_app" "parcel" {
  for_each                     = local.parcel_services
  name                         = local.parcel_names[each.key]
  resource_group_name          = local.resource_group_name
  container_app_environment_id = azurerm_container_app_environment.this.id
  revision_mode                = "Single"
  workload_profile_name        = "Consumption"
  tags                         = merge(local.tags, { Personas = each.value.personas })

  identity {
    type         = "UserAssigned"
    identity_ids = [azurerm_user_assigned_identity.parcel[each.key].id]
  }
  registry {
    server   = azurerm_container_registry.this.login_server
    identity = azurerm_user_assigned_identity.parcel[each.key].id
  }
  dynamic "secret" {
    for_each = local.password_auth_enabled ? [1] : []
    content {
      name                = "password-gateway"
      identity            = azurerm_user_assigned_identity.parcel[each.key].id
      key_vault_secret_id = azurerm_key_vault_secret.parcel_password["gateway"].id
    }
  }
  ingress {
    external_enabled           = true
    target_port                = var.app_port
    transport                  = "auto"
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
      name   = each.key
      image  = lookup(var.component_images, each.key, var.placeholder_app_image)
      cpu    = 0.5
      memory = "1Gi"
      env {
        name  = "AZURE_CLIENT_ID"
        value = azurerm_user_assigned_identity.parcel[each.key].client_id
      }
      dynamic "env" {
        for_each = local.password_auth_enabled ? [1] : []
        content {
          name        = "R4T_PASSWORD_GATEWAY_SECRET"
          secret_name = "password-gateway"
        }
      }
      dynamic "env" {
        for_each = merge(local.parcel_env,
          each.key == "operations" ? {
            PROOFS_BLOB_ENDPOINT          = azurerm_storage_account.proofs.primary_blob_endpoint
            R4T_DAMAGE_FOUNDRY_ENDPOINT   = "https://${azurerm_cognitive_account.foundry.custom_subdomain_name}.services.ai.azure.com"
            R4T_DAMAGE_FOUNDRY_DEPLOYMENT = "decision"
          } : {},
          each.key == "mobility" ? {
            AZURE_MAPS_CLIENT_ID = azurerm_maps_account.this.x_ms_client_id
          } : {}
        )
        content {
          name  = env.key
          value = env.value
        }
      }
      liveness_probe {
        transport = "TCP"
        port      = var.app_port
      }
      readiness_probe {
        transport = "TCP"
        port      = var.app_port
      }
    }
    http_scale_rule {
      name                = "http"
      concurrent_requests = each.key == "tracking" ? "100" : "30"
    }
  }
  lifecycle {
    precondition {
      condition     = var.apim_enabled && (local.password_auth_enabled || (can(regex("^[0-9a-fA-F-]{36}$", var.parcel_auth_audience)) && var.parcel_portal_client_id != ""))
      error_message = "Parcel services require shared APIM and either Entra registrations or explicit dev password authentication."
    }
  }
  depends_on = [
    azurerm_role_assignment.parcel_acr,
    azurerm_role_assignment.password_reader,
    azurerm_role_assignment.operations_vision,
    azurerm_role_assignment.operations_decision,
  ]
}

resource "azurerm_container_app_job" "migrator" {
  count                        = var.parcel_enabled ? 1 : 0
  name                         = format("caj-migrator-%s", local.resource_suffix_short)
  resource_group_name          = local.resource_group_name
  location                     = local.container_apps_location
  container_app_environment_id = azurerm_container_app_environment.this.id
  workload_profile_name        = "Consumption"
  replica_timeout_in_seconds   = 600
  replica_retry_limit          = 0
  tags                         = local.tags
  manual_trigger_config {
    parallelism              = 1
    replica_completion_count = 1
  }
  identity {
    type         = "UserAssigned"
    identity_ids = [azurerm_user_assigned_identity.parcel["migrator"].id]
  }
  registry {
    server   = azurerm_container_registry.this.login_server
    identity = azurerm_user_assigned_identity.parcel["migrator"].id
  }
  dynamic "secret" {
    for_each = local.password_auth_enabled ? [1] : []
    content {
      name                = "bootstrap-passwords"
      identity            = azurerm_user_assigned_identity.parcel["migrator"].id
      key_vault_secret_id = azurerm_key_vault_secret.parcel_password["bootstrap"].id
    }
  }
  template {
    container {
      name    = "migrator"
      image   = lookup(var.component_images, "migrator", var.placeholder_job_image)
      command = ["python", "-m", "parcel_core.manage", var.parcel_migration_command]
      cpu     = 0.5
      memory  = "1Gi"
      env {
        name  = "AZURE_CLIENT_ID"
        value = azurerm_user_assigned_identity.parcel["migrator"].client_id
      }
      dynamic "env" {
        for_each = local.password_auth_enabled ? [1] : []
        content {
          name        = "R4T_BOOTSTRAP_PASSWORDS"
          secret_name = "bootstrap-passwords"
        }
      }
      dynamic "env" {
        for_each = merge(local.parcel_env, {
          AZURE_MAPS_CLIENT_ID            = azurerm_maps_account.this.x_ms_client_id
          R4T_DEMO_BINDINGS               = jsonencode(var.parcel_demo_bindings)
          R4T_PASSWORD_MIRRORING_EXCLUDED = tostring(var.parcel_password_mirroring_excluded)
          PROOFS_BLOB_ENDPOINT            = azurerm_storage_account.proofs.primary_blob_endpoint
          R4T_SIMULATION_DB_URL           = var.loading_enabled ? local.loading_sql_url : ""
          R4T_SQL_CLIENT_IDS = jsonencode(merge(
            { for key, identity in azurerm_user_assigned_identity.parcel : key => identity.client_id },
            { for key in ["simulator", "collector"] : key => azurerm_user_assigned_identity.workload[key].client_id },
            var.loading_enabled ? { loading = azurerm_user_assigned_identity.loading[0].client_id } : {}
          ))
        })
        content {
          name  = env.key
          value = env.value
        }
      }
    }
  }
  depends_on = [
    azurerm_role_assignment.parcel_acr,
    azurerm_role_assignment.password_reader,
    azurerm_role_assignment.migrator_proofs,
  ]
}

output "parcel_urls" {
  value = var.parcel_enabled ? local.parcel_urls : {}
}

output "parcel_principal_ids" {
  value = { for key, identity in azurerm_user_assigned_identity.parcel : key => identity.principal_id }
}

output "parcel_migrator_job" {
  value = var.parcel_enabled ? azurerm_container_app_job.migrator[0].name : null
}

output "component_images" {
  value = var.component_images
}
