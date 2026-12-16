mock_provider "azuread" {
  mock_data "azuread_client_config" {
    defaults = {
      object_id = "00000000-0000-0000-0000-000000000001"
    }
  }
  mock_resource "azuread_application" {
    defaults = {
      id        = "/applications/00000000-0000-0000-0000-000000000002"
      object_id = "00000000-0000-0000-0000-000000000002"
      client_id = "00000000-0000-0000-0000-000000000003"
    }
  }
  mock_resource "azuread_service_principal" {
    defaults = {
      id        = "/servicePrincipals/00000000-0000-0000-0000-000000000004"
      object_id = "00000000-0000-0000-0000-000000000004"
    }
  }
}

variables {
  tenant_id                     = "00000000-0000-0000-0000-000000000005"
  managed_identity_principal_id = "00000000-0000-0000-0000-000000000006"
}

run "identity_matches_the_gateway_and_delegated_fabric_contract" {
  command = apply
  assert {
    condition = (
      toset(azuread_application.api.owners) == toset([data.azuread_client_config.current.object_id]) &&
      toset(azuread_service_principal.api.owners) == toset([data.azuread_client_config.current.object_id])
    )
    error_message = "The provisioner must own both new directory objects explicitly for subsequent updates."
  }
  assert {
    condition = (
      azuread_application.api.api[0].requested_access_token_version == 2 &&
      azuread_application_identifier_uri.api.identifier_uri == "api://${azuread_application.api.client_id}" &&
      !azuread_service_principal.api.app_role_assignment_required
    )
    error_message = "The API needs v2 tokens and must allow APIM's object-ID-pinned, roleless MI token."
  }
  assert {
    condition = (
      azuread_application_federated_identity_credential.api.subject == var.managed_identity_principal_id &&
      azuread_application_federated_identity_credential.api.issuer == "https://login.microsoftonline.com/${var.tenant_id}/v2.0" &&
      toset(azuread_application_federated_identity_credential.api.audiences) == toset(["api://AzureADTokenExchange"])
    )
    error_message = "OBO must trust the API UAMI principal, not a client ID, secret, or other issuer."
  }
  assert {
    condition = alltrue(flatten([
      for permission in azuread_application.api.required_resource_access : [
        for access in permission.resource_access : access.type == "Scope"
      ]
    ]))
    error_message = "Fabric access must remain delegated, never application-only."
  }
  assert {
    condition = (
      length(azuread_app_role_assignment.personas) == 0 &&
      alltrue([
        for role in azuread_application.api.app_role :
        contains(["R4T.Support", "R4T.Tour"], role.value) &&
        toset(role.allowed_member_types) == toset(["User"])
      ])
    )
    error_message = "Provisioning must not invent user assignments or let an application impersonate a persona."
  }
}

run "assigning_only_explicit_owner_approved_personas" {
  command = apply
  variables {
    principal_roles = {
      "00000000-0000-0000-0000-000000000007" = ["Support", "Tour"]
    }
  }
  assert {
    condition = (
      length(azuread_app_role_assignment.personas) == 2 &&
      alltrue([
        for assignment in azuread_app_role_assignment.personas :
        assignment.principal_object_id == "00000000-0000-0000-0000-000000000007"
      ])
    )
    error_message = "Only explicitly configured principals may receive the selected AI persona roles."
  }
}

run "rejecting_non_ai_roles" {
  command = plan
  variables {
    principal_roles = {
      "00000000-0000-0000-0000-000000000007" = ["Gateway"]
    }
  }
  expect_failures = [var.principal_roles]
}
