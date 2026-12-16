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
  validation {
    condition     = can(regex("^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$", var.tenant_id))
    error_message = "Supply the Entra tenant UUID."
  }
}

variable "managed_identity_principal_id" {
  description = "Object/principal ID of the API UAMI, not its client ID."
  type        = string
  validation {
    condition     = can(regex("^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$", var.managed_identity_principal_id))
    error_message = "Supply the API managed identity's principal UUID."
  }
}

variable "principal_roles" {
  description = "Explicit user/group object IDs and AI roles approved by the owner."
  type        = map(set(string))
  default     = {}
  validation {
    condition = alltrue(flatten([
      for roles in values(var.principal_roles) : [
        for role in roles : contains(["Support", "Tour"], role)
      ]
    ]))
    error_message = "Only Support and Tour are delegated AI personas."
  }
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
  scope_id = uuidv5("url", "r4t-ai/access_as_user")
  roles = {
    for role in ["Support", "Tour"] :
    role => uuidv5("url", "r4t-ai/roles/${role}")
  }
  assignments = merge({}, [
    for principal, roles in var.principal_roles : {
      for role in roles : "${principal}/${role}" => { principal = principal, role = role }
    }
  ]...)
}

resource "azuread_application" "api" {
  display_name     = "r4t-ai-api"
  sign_in_audience = "AzureADMyOrg"
  owners           = [data.azuread_client_config.current.object_id]

  api {
    requested_access_token_version = 2
    oauth2_permission_scope {
      id                         = local.scope_id
      value                      = "access_as_user"
      type                       = "User"
      enabled                    = true
      admin_consent_display_name = "Use governed R4T AI services"
      admin_consent_description  = "Request advisory AI under the user's assigned Support or Tour role."
      user_consent_display_name  = "Use governed R4T AI services"
      user_consent_description   = "Request advisory AI under my identity and business resource grants."
    }
  }

  dynamic "app_role" {
    for_each = local.roles
    content {
      id                   = app_role.value
      value                = "R4T.${app_role.key}"
      display_name         = "R4T AI ${app_role.key}"
      description          = "Advisory AI ${app_role.key} permissions, constrained by business authorization."
      allowed_member_types = ["User"]
      enabled              = true
    }
  }

  required_resource_access {
    resource_app_id = "00000009-0000-0000-c000-000000000000"
    resource_access {
      id   = "caf40b1a-f10e-4da1-86e4-5fda17eb2b07"
      type = "Scope"
    }
  }

  lifecycle {
    # The identifier URI is managed below after Entra assigns the client UUID.
    ignore_changes = [identifier_uris]
  }
}

resource "azuread_application_identifier_uri" "api" {
  application_id = azuread_application.api.id
  identifier_uri = "api://${azuread_application.api.client_id}"
}

resource "azuread_service_principal" "api" {
  client_id = azuread_application.api.client_id
  owners    = [data.azuread_client_config.current.object_id]
  # APIM uses a roleless MI token; the backend pins its signed object ID.
  # Delegated users still need the Support/Tour role enforced by APIM and Python.
  app_role_assignment_required = false
}

resource "azuread_application_federated_identity_credential" "api" {
  #checkov:skip=CKV_AZURE_249:Not a GitHub Actions trust: the issuer is this tenant's Entra ID and the subject is pinned to the API managed identity (managed identity as federated credential, no secret).
  application_id = azuread_application.api.id
  display_name   = "r4t-api-managed-identity"
  audiences      = ["api://AzureADTokenExchange"]
  issuer         = "https://login.microsoftonline.com/${var.tenant_id}/v2.0"
  subject        = var.managed_identity_principal_id
}

resource "azuread_app_role_assignment" "personas" {
  for_each            = local.assignments
  app_role_id         = local.roles[each.value.role]
  principal_object_id = each.value.principal
  resource_object_id  = azuread_service_principal.api.object_id
}

output "api_auth_audience" {
  value = azuread_application.api.client_id
}

output "api_scope" {
  value = "api://${azuread_application.api.client_id}/access_as_user"
}

output "api_scope_id" {
  value = local.scope_id
}

output "api_service_principal_id" {
  value = azuread_service_principal.api.object_id
}
