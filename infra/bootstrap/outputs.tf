output "tfstate_resource_group" {
  description = "Resource group of the Terraform state"
  value       = local.cicd_resource_group.name
}

output "tfstate_storage_account" {
  description = "Storage account of the Terraform state"
  value       = azurerm_storage_account.tfstate.name
}

output "tfstate_container" {
  description = "Container of the Terraform state"
  value       = azurerm_storage_container.tfstate.name
}

output "environments" {
  description = "Per environment: resource group and deployment identity"
  value = {
    for env in keys(var.environments) : env => {
      resource_group_name          = local.environment_resource_groups[env].name
      deploy_identity_client_id    = azurerm_user_assigned_identity.deploy[env].client_id
      deploy_identity_principal_id = azurerm_user_assigned_identity.deploy[env].principal_id
    }
  }
}

output "backend_config" {
  description = "Arguments for `terraform -chdir=infra init` (local runs)"
  value = {
    for env in keys(var.environments) : env => join(" ", [
      format("-backend-config=resource_group_name=%s", local.cicd_resource_group.name),
      format("-backend-config=storage_account_name=%s", azurerm_storage_account.tfstate.name),
      format("-backend-config=container_name=%s", azurerm_storage_container.tfstate.name),
      format("-backend-config=key=%s.tfstate", env),
      "-backend-config=use_azuread_auth=true",
    ])
  }
}
