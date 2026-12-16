mock_provider "azuread" {
  mock_data "azuread_client_config" {
    defaults = {
      object_id = "00000000-0000-0000-0000-000000000008"
    }
  }
  mock_resource "azuread_application" {
    defaults = {
      id        = "/applications/00000000-0000-0000-0000-000000000001"
      object_id = "00000000-0000-0000-0000-000000000001"
      client_id = "00000000-0000-0000-0000-000000000002"
    }
  }
  mock_resource "azuread_service_principal" {
    defaults = {
      id        = "/servicePrincipals/00000000-0000-0000-0000-000000000003"
      object_id = "00000000-0000-0000-0000-000000000003"
    }
  }
}
variables {
  tenant_id            = "00000000-0000-0000-0000-000000000004"
  redirect_uris        = ["https://portal.example.test/"]
  gateway_principal_id = "00000000-0000-0000-0000-000000000005"
  worker_principal_ids = ["00000000-0000-0000-0000-000000000006"]
  principal_roles = {
    "00000000-0000-0000-0000-000000000007" = ["Workshop", "Driver"]
  }
}
run "business_personas_are_explicit_and_app_roles_are_not_user_roles" {
  command = apply
  assert {
    condition = alltrue([
      for owners in [
        azuread_application.api.owners,
        azuread_application.portal.owners,
        azuread_service_principal.api.owners,
        azuread_service_principal.portal.owners
      ] : contains(owners, data.azuread_client_config.current.object_id)
    ])
    error_message = "The deployment principal must explicitly own its applications and service principals."
  }
  assert {
    condition     = azuread_application.api.api[0].requested_access_token_version == 2
    error_message = "Business API tokens must use Entra v2 and UUID audiences."
  }
  assert {
    condition     = azuread_service_principal.api.app_role_assignment_required && length(azuread_app_role_assignment.personas) == 2
    error_message = "Personas require explicit assignments, not a client-side role selector."
  }
  assert {
    condition = alltrue([
      for role in azuread_application.api.app_role :
      contains(["R4T.Worker", "R4T.Gateway"], role.value) ?
      contains(role.allowed_member_types, "Application") && !contains(role.allowed_member_types, "User") :
      contains(role.allowed_member_types, "User") && !contains(role.allowed_member_types, "Application")
    ])
    error_message = "Gateway/worker roles must be application-only, not delegated user personas."
  }
}
