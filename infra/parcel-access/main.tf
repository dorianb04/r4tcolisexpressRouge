terraform {
  required_version = ">= 1.8, < 2"
  backend "azurerm" {}
  required_providers {
    azuread = {
      source  = "hashicorp/azuread"
      version = "~> 3.0"
    }
  }
}

variable "tenant_id" {
  type = string
}
variable "redirect_uris" {
  type = set(string)
}
variable "principal_roles" {
  description = "Explicit Entra user/group object IDs and assigned business roles; no invented demo identities"
  type        = map(set(string))
  default     = {}
  validation {
    condition = alltrue(flatten([
      for roles in values(var.principal_roles) : [
        for role in roles : contains(["Client", "Sender", "Workshop", "Driver", "Tour", "Support"], role)
      ]
    ]))
    error_message = "Only the six delegated business persona roles may be assigned."
  }
}
variable "gateway_principal_id" {
  type    = string
  default = ""
}
variable "worker_principal_ids" {
  type    = set(string)
  default = []
}
variable "use_oidc" {
  type    = bool
  default = false
}

provider "azuread" {
  tenant_id = var.tenant_id
  use_oidc  = var.use_oidc
}

data "azuread_client_config" "current" {}

locals {
  scope_id = uuidv5("url", "r4t-parcel/access_as_user")
  roles = {
    for role in ["Client", "Sender", "Workshop", "Driver", "Tour", "Support", "Worker", "Gateway"] :
    role => uuidv5("url", "r4t-parcel/roles/${role}")
  }
  assignments = merge({}, [
    for principal, roles in var.principal_roles : {
      for role in roles : "${principal}/${role}" => { principal = principal, role = role }
    }
  ]...)
}

resource "azuread_application" "api" {
  display_name     = "r4t-parcel-api"
  sign_in_audience = "AzureADMyOrg"
  owners           = [data.azuread_client_config.current.object_id]
  lifecycle {
    # The dedicated identifier URI resource owns this attribute.
    ignore_changes = [identifier_uris]
  }
  api {
    requested_access_token_version = 2
    oauth2_permission_scope {
      id                         = local.scope_id
      value                      = "access_as_user"
      type                       = "User"
      enabled                    = true
      admin_consent_display_name = "Use R4T parcel services"
      admin_consent_description  = "Access parcel services within assigned persona and resource grants."
      user_consent_display_name  = "Use parcel services"
      user_consent_description   = "Use parcel services under my identity."
    }
  }
  dynamic "app_role" {
    for_each = local.roles
    content {
      id                   = app_role.value
      value                = "R4T.${app_role.key}"
      display_name         = "R4T ${app_role.key}"
      description          = "Parcel ${app_role.key} permissions, further constrained by backend access grants."
      allowed_member_types = contains(["Worker", "Gateway"], app_role.key) ? ["Application"] : ["User"]
      enabled              = true
    }
  }
}

resource "azuread_application_identifier_uri" "api" {
  application_id = azuread_application.api.id
  identifier_uri = "api://${azuread_application.api.client_id}"
}
resource "azuread_service_principal" "api" {
  client_id                    = azuread_application.api.client_id
  app_role_assignment_required = true
  owners                       = [data.azuread_client_config.current.object_id]
}
resource "azuread_application" "portal" {
  display_name     = "r4t-parcel-portals"
  sign_in_audience = "AzureADMyOrg"
  owners           = [data.azuread_client_config.current.object_id]
  single_page_application {
    redirect_uris = var.redirect_uris
  }
  required_resource_access {
    resource_app_id = azuread_application.api.client_id
    resource_access {
      id   = local.scope_id
      type = "Scope"
    }
  }
}
resource "azuread_service_principal" "portal" {
  client_id = azuread_application.portal.client_id
  owners    = [data.azuread_client_config.current.object_id]
}
resource "azuread_service_principal_delegated_permission_grant" "portal" {
  service_principal_object_id          = azuread_service_principal.portal.object_id
  resource_service_principal_object_id = azuread_service_principal.api.object_id
  claim_values                         = ["access_as_user"]
}
resource "azuread_app_role_assignment" "personas" {
  for_each            = local.assignments
  app_role_id         = local.roles[each.value.role]
  principal_object_id = each.value.principal
  resource_object_id  = azuread_service_principal.api.object_id
}
resource "azuread_app_role_assignment" "gateway" {
  count               = var.gateway_principal_id != "" ? 1 : 0
  app_role_id         = local.roles.Gateway
  principal_object_id = var.gateway_principal_id
  resource_object_id  = azuread_service_principal.api.object_id
}
resource "azuread_app_role_assignment" "workers" {
  for_each            = var.worker_principal_ids
  app_role_id         = local.roles.Worker
  principal_object_id = each.value
  resource_object_id  = azuread_service_principal.api.object_id
}
output "parcel_auth_audience" {
  value = azuread_application.api.client_id
}
output "parcel_portal_client_id" {
  value = azuread_application.portal.client_id
}
