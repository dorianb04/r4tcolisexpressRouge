output "tfstate_resource_group" {
  description = "Resource group of the Terraform state"
  value       = local.cicd_resource_group.name
}

output "tfstate_storage_account" {
  description = "Storage account of the Terraform state"
  value       = azurerm_storage_account.tfstate.name
}

output "tfstate_containers" {
  description = "Container of the Terraform state, per environment"
  value       = { for env, container in azurerm_storage_container.tfstate : env => container.name }
}

output "environments" {
  description = "Per environment: resource group, deployment identity and read-only plan identity"
  value = {
    for env in keys(var.environments) : env => {
      resource_group_name          = local.environment_resource_groups[env].name
      deploy_identity_client_id    = azurerm_user_assigned_identity.deploy[env].client_id
      deploy_identity_principal_id = azurerm_user_assigned_identity.deploy[env].principal_id
      plan_identity_client_id      = azurerm_user_assigned_identity.plan[env].client_id
      plan_identity_principal_id   = azurerm_user_assigned_identity.plan[env].principal_id
    }
  }
}

output "backend_config" {
  description = "Arguments for `terraform -chdir=infra init` (local runs, -migrate-state)"
  value = {
    for env in keys(var.environments) : env => join(" ", [
      format("-backend-config=resource_group_name=%s", local.cicd_resource_group.name),
      format("-backend-config=storage_account_name=%s", azurerm_storage_account.tfstate.name),
      format("-backend-config=container_name=%s", azurerm_storage_container.tfstate[env].name),
      format("-backend-config=key=%s.tfstate", env),
      "-backend-config=use_azuread_auth=true",
    ])
  }
}

output "adoption_variables" {
  description = "Values published as GitHub secrets, for local runs (adoption, state migration): TF_VAR_fabric_capacity_admins and TF_VAR_fabric_workspace_admins"
  sensitive   = true
  value = {
    for env, secrets in local.environment_secrets : env => {
      fabric_capacity_admins  = secrets.FABRIC_CAPACITY_ADMINS
      fabric_workspace_admins = lookup(secrets, "FABRIC_WORKSPACE_ADMINS", "[]")
    }
  }
}
