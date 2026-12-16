# Tests du bootstrap (fournisseurs simulés, aucun accès au cloud ni à GitHub) :
# terraform -chdir=infra/bootstrap test

mock_provider "azurerm" {
  mock_data "azurerm_resource_group" {
    defaults = {
      id       = "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg-dev-swc-r4t-clxp-0f36"
      location = "swedencentral"
    }
  }

  mock_resource "azurerm_resource_group" {
    defaults = {
      id = "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg-cicd-swc-r4t-clxp-mock"
    }
  }

  mock_resource "azurerm_storage_account" {
    defaults = {
      id = "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg-cicd-swc-r4t-clxp-mock/providers/Microsoft.Storage/storageAccounts/sttfstatemock"
    }
  }

  mock_resource "azurerm_storage_container" {
    defaults = {
      id = "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg-cicd-swc-r4t-clxp-mock/providers/Microsoft.Storage/storageAccounts/sttfstatemock/blobServices/default/containers/tfstate-dev"
    }
  }
}

mock_provider "azapi" {}
mock_provider "random" {}
mock_provider "github" {}

override_resource {
  target = random_id.this
  values = {
    hex = "0f37"
  }
}

override_resource {
  target = azurerm_user_assigned_identity.deploy
  values = {
    id           = "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg-cicd/providers/Microsoft.ManagedIdentity/userAssignedIdentities/id-github-dev"
    client_id    = "11111111-1111-1111-1111-111111111111"
    principal_id = "22222222-2222-2222-2222-222222222222"
  }
}

override_resource {
  target = azurerm_user_assigned_identity.plan
  values = {
    id           = "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg-cicd/providers/Microsoft.ManagedIdentity/userAssignedIdentities/id-github-plan-dev"
    client_id    = "33333333-3333-3333-3333-333333333333"
    principal_id = "44444444-4444-4444-4444-444444444444"
  }
}

variables {
  subscription_id = "00000000-0000-0000-0000-000000000000"
  tenant_id       = "00000000-0000-0000-0000-000000000001"
  environments = {
    dev = {
      resource_group_name = "rg-dev-swc-r4t-clxp-0f36"
      name_suffix         = "0f36"
      events_api_url      = "https://events.example.com"
    }
  }
  fabric_capacity_admin_upns = ["admin@example.com"]
  team_group_object_id       = "55555555-5555-5555-5555-555555555555"
  budget_contact_emails      = ["equipe@example.com"]
}

# Les clés de for_each ne dépendent que des variables d'entrée (jamais d'un identifiant calculé).
run "first_plan_has_known_keys" {
  command = plan

  assert {
    condition     = length(github_actions_environment_secret.this) == 5 && length(github_actions_secret.this) == 5
    error_message = "Secrets must be planned with known keys (capacity admins, workspace admins, team group, budget, events URL)."
  }
}

run "pull_requests_use_the_read_only_plan_identity" {
  assert {
    condition     = azurerm_federated_identity_credential.pull_request.user_assigned_identity_id == azurerm_user_assigned_identity.plan["dev"].id
    error_message = "The pull_request subject must map to the plan identity."
  }

  assert {
    condition     = alltrue([for fic in azurerm_federated_identity_credential.environment : fic.user_assigned_identity_id == azurerm_user_assigned_identity.deploy["dev"].id && endswith(fic.subject, ":environment:dev")])
    error_message = "The deployment identity must only trust the protected GitHub environment."
  }

  assert {
    condition     = azurerm_role_assignment.plan_reader["dev"].role_definition_name == "Reader" && azurerm_role_assignment.plan_state["dev"].role_definition_name == "Storage Blob Data Reader"
    error_message = "The plan identity must be read-only."
  }

  assert {
    condition     = length([for ra in azurerm_role_assignment.deploy : ra if ra.principal_id == azurerm_user_assigned_identity.plan["dev"].principal_id]) == 0
    error_message = "The plan identity must not hold any deployment role."
  }
}

run "deploy_client_id_is_never_a_repository_variable" {
  assert {
    condition     = !contains(keys(github_actions_variable.this), "AZURE_CLIENT_ID") && github_actions_variable.this["AZURE_PLAN_CLIENT_ID"].value == "33333333-3333-3333-3333-333333333333"
    error_message = "Only the plan identity may be published at repository level."
  }

  assert {
    condition     = github_actions_environment_variable.this["dev-AZURE_CLIENT_ID"].value == "11111111-1111-1111-1111-111111111111"
    error_message = "The deployment identity must be published in the dev environment."
  }
}

run "personal_and_tenant_values_are_secrets" {
  assert {
    condition = alltrue([
      for name in ["FABRIC_CAPACITY_ADMINS", "FABRIC_WORKSPACE_ADMINS", "TEAM_GROUP_OBJECT_ID", "BUDGET_CONTACT_EMAILS", "EVENTS_API_URL", "APIM_PUBLISHER_EMAIL"] :
      !contains(keys(github_actions_variable.this), name) && !contains([for item in github_actions_environment_variable.this : item.variable_name], name)
    ])
    error_message = "Sensitive values must never be GitHub variables (printed in public logs)."
  }

  assert {
    condition     = contains([for item in github_actions_environment_secret.this : item.secret_name], "BUDGET_CONTACT_EMAILS") && contains(keys(github_actions_secret.this), "FABRIC_CAPACITY_ADMINS")
    error_message = "Sensitive values must be published as GitHub secrets."
  }
}

run "rbac_administrator_is_an_allowlist" {
  assert {
    condition = alltrue([
      strcontains(azurerm_role_assignment.deploy_rbac_admin["dev"].condition, "ForAnyOfAnyValues:GuidEquals"),
      !strcontains(azurerm_role_assignment.deploy_rbac_admin["dev"].condition, "GuidNotEquals"),
      strcontains(azurerm_role_assignment.deploy_rbac_admin["dev"].condition, "StringEqualsIgnoreCase {'ServicePrincipal', 'Group'}"),
      strcontains(azurerm_role_assignment.deploy_rbac_admin["dev"].condition, "53ca6127-db72-4b80-b1b0-d745d6d5456d"),
    ])
    error_message = "The ABAC condition must allow only listed roles, to service principals and groups."
  }

  assert {
    # Owner, User Access Administrator, RBAC Administrator, Contributor.
    condition = alltrue([
      for guid in ["8e3af657-a8ff-443c-a75c-2fe8c4bcb635", "18d7d88d-d35e-4fb5-a5c3-7773c20a72d9", "f58310d9-a9f6-439a-9e8d-f62e7b41a168", "b24988ac-6180-42a0-ab88-20f7382dd24c"] :
      !strcontains(azurerm_role_assignment.deploy_rbac_admin["dev"].condition, guid)
    ])
    error_message = "Privileged roles must never be assignable."
  }
}

run "cicd_platform_is_isolated_and_locked" {
  assert {
    condition     = length(azurerm_resource_group.cicd) == 1 && azurerm_storage_container.tfstate["dev"].name == "tfstate-dev"
    error_message = "A dedicated CI/CD group and one state container per environment are expected."
  }

  assert {
    condition     = azurerm_management_lock.tfstate.lock_level == "CanNotDelete" && azurerm_management_lock.deploy_identity["dev"].lock_level == "ReadOnly" && azurerm_management_lock.plan_identity["dev"].lock_level == "ReadOnly"
    error_message = "The state account and the CI/CD identities must be locked."
  }
}

run "required_checks_come_from_github_actions_without_bypass" {
  assert {
    condition     = alltrue([for check in github_repository_ruleset.main_checks[0].rules[0].required_status_checks[0].required_check : check.integration_id == 15368])
    error_message = "Every required check must be bound to the GitHub Actions app."
  }

  assert {
    condition     = length(github_repository_ruleset.main_checks[0].bypass_actors) == 0 && github_repository_ruleset.main[0].rules[0].pull_request[0].require_code_owner_review
    error_message = "Checks have no bypass; code owner review is required."
  }
}

run "cicd_group_cannot_be_a_workload_group" {
  command = plan

  variables {
    cicd_resource_group_name = "rg-dev-swc-r4t-clxp-0f36"
  }

  expect_failures = [data.azurerm_resource_group.cicd]
}

run "temporary_login_is_passed_to_the_dev_workflows" {
  command = plan

  variables {
    environments = {
      dev = {
        parcel_password_auth = true
      }
    }
  }

  assert {
    condition     = github_actions_variable.this["PARCEL_PASSWORD_AUTH"].value == "true" && github_actions_environment_variable.this["dev-PARCEL_PASSWORD_AUTH"].value == "true"
    error_message = "The selected temporary provider must reach both plan and deployment workflows."
  }
}

run "temporary_login_is_rejected_outside_dev" {
  command = plan

  variables {
    environments = {
      dev = {}
      pro = { parcel_password_auth = true }
    }
  }

  expect_failures = [var.environments]
}
