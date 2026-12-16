# Temporary SQL sessions are a distinct authority, never a substitute Entra issuer.
variable "parcel_password_auth" {
  description = "Use fictitious SQL accounts instead of Entra for the dev demonstrator only"
  type        = bool
  default     = false
  validation {
    condition     = !var.parcel_password_auth || var.environment == "dev"
    error_message = "Temporary password accounts are only allowed in dev, never production."
  }
}

variable "parcel_password_mirroring_excluded" {
  description = "Operator attestation after excluding all r4t_login_* tables from Fabric/OneLake replication and verifying the exclusion; does not configure replication"
  type        = bool
  default     = false
}

locals {
  password_auth_enabled = var.parcel_enabled && var.parcel_password_auth && var.apim_enabled
  password_secret_names = local.password_auth_enabled ? toset(["gateway", "bootstrap", "worker"]) : toset([])
  password_expiration   = local.password_auth_enabled ? timeadd(time_static.parcel_password[0].rfc3339, "72h") : ""
  password_readers = local.password_auth_enabled ? merge(
    { for key in ["operations", "tracking", "mobility", "identity"] : key => {
      principal_id = azurerm_user_assigned_identity.parcel[key].principal_id
      secret       = "gateway"
    } },
    {
      apim = {
        principal_id = azurerm_api_management.gateway[0].identity[0].principal_id
        secret       = "gateway"
      }
      migrator = {
        principal_id = azurerm_user_assigned_identity.parcel["migrator"].principal_id
        secret       = "bootstrap"
      }
      simulator = {
        principal_id = azurerm_user_assigned_identity.workload["simulator"].principal_id
        secret       = "worker"
      }
    }
  ) : {}
}

resource "time_static" "parcel_password" {
  count = local.password_auth_enabled ? 1 : 0
}

resource "azurerm_key_vault" "parcel_password" {
  count                      = local.password_auth_enabled ? 1 : 0
  name                       = "kv-auth-${local.resource_suffix_short}"
  resource_group_name        = local.resource_group_name
  location                   = local.resource_group_location
  tenant_id                  = var.tenant_id
  sku_name                   = "standard"
  rbac_authorization_enabled = true
  purge_protection_enabled   = var.key_vault_purge_protection_enabled
  soft_delete_retention_days = 7
  tags                       = local.tags
}

resource "azurerm_role_assignment" "password_deployer" {
  count                = local.password_auth_enabled ? 1 : 0
  scope                = azurerm_key_vault.parcel_password[0].id
  role_definition_name = "Key Vault Secrets Officer"
  principal_id         = data.azurerm_client_config.current.object_id
}

resource "random_password" "parcel_login" {
  for_each = local.password_auth_enabled ? toset(["client", "expediteur", "atelier", "chauffeur", "superviseur", "support", "worker"]) : toset([])
  length   = 32
  special  = false
}

resource "random_password" "parcel_gateway" {
  count   = local.password_auth_enabled ? 1 : 0
  length  = 48
  special = false
}

resource "azurerm_key_vault_secret" "parcel_password" {
  for_each     = local.password_secret_names
  name         = "parcel-demo-${each.key}"
  key_vault_id = azurerm_key_vault.parcel_password[0].id
  value = each.key == "gateway" ? random_password.parcel_gateway[0].result : (
    each.key == "worker" ? random_password.parcel_login["worker"].result :
    jsonencode({ for key, password in random_password.parcel_login : key => password.result })
  )
  content_type    = "Temporary demonstrator credentials; never export into logs"
  expiration_date = local.password_expiration
  depends_on      = [azurerm_role_assignment.password_deployer]
}

resource "azurerm_role_assignment" "password_reader" {
  for_each             = local.password_readers
  scope                = "${azurerm_key_vault.parcel_password[0].id}/secrets/parcel-demo-${each.value.secret}"
  role_definition_name = "Key Vault Secrets User"
  principal_id         = each.value.principal_id
  principal_type       = "ServicePrincipal"
}

resource "azurerm_api_management_named_value" "parcel_gateway" {
  count               = local.password_auth_enabled ? 1 : 0
  name                = "parcel-demo-gateway"
  display_name        = "parcel-demo-gateway"
  api_management_name = azurerm_api_management.gateway[0].name
  resource_group_name = local.resource_group_name
  secret              = true
  value_from_key_vault {
    secret_id = azurerm_key_vault_secret.parcel_password["gateway"].id
  }
  depends_on = [azurerm_role_assignment.password_reader]
}

output "parcel_password_bootstrap" {
  description = "Private bootstrap location only. Values are intentionally never exported."
  value = local.password_auth_enabled ? {
    vault_name  = azurerm_key_vault.parcel_password[0].name
    secret_name = azurerm_key_vault_secret.parcel_password["bootstrap"].name
  } : null
}
