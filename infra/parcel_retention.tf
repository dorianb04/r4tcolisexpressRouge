# Independent from simulation and incidents: GPS retention must not need a healthy feed.
resource "azurerm_container_app_job" "parcel_retention" {
  count                        = var.parcel_enabled ? 1 : 0
  name                         = format("caj-retention-%s", local.resource_suffix_short)
  resource_group_name          = local.resource_group_name
  location                     = local.container_apps_location
  container_app_environment_id = azurerm_container_app_environment.this.id
  workload_profile_name        = "Consumption"
  replica_timeout_in_seconds   = 110
  replica_retry_limit          = 1
  tags                         = local.tags
  schedule_trigger_config {
    cron_expression          = "*/15 * * * *"
    parallelism              = 1
    replica_completion_count = 1
  }
  identity {
    type         = "UserAssigned"
    identity_ids = [azurerm_user_assigned_identity.workload["simulator"].id]
  }
  registry {
    server   = azurerm_container_registry.this.login_server
    identity = azurerm_user_assigned_identity.workload["simulator"].id
  }
  template {
    container {
      name   = "retention"
      image  = lookup(var.component_images, "simulator", var.placeholder_job_image)
      cpu    = 0.25
      memory = "0.5Gi"
      env {
        name  = "AZURE_CLIENT_ID"
        value = azurerm_user_assigned_identity.workload["simulator"].client_id
      }
      dynamic "env" {
        for_each = merge(local.parcel_env, { R4T_JOB = "retention" })
        content {
          name  = env.key
          value = env.value
        }
      }
    }
  }
  depends_on = [azurerm_role_assignment.this]
}
