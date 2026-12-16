# Applications par persona sur Azure Container Apps, un seul environnement :
#   api     : API métier et partenaires, moteur de décisions, optimiseur de tournées ;
#   suivi   : page de suivi publique (destinataires, expéditeurs) ;
#   tour    : tour de contrôle, superviseurs, support ;
#   terrain : application mobile des chauffeurs et des agents de quai.
# Deux tâches : collector (planifiée, FR-010) et simulator (manuelle, FR-028).
# Terraform possède aussi les références d'images immuables de la release.

resource "azurerm_container_app_environment" "this" {
  name                       = local.names.container_env
  resource_group_name        = local.resource_group_name
  location                   = local.container_apps_location
  log_analytics_workspace_id = azurerm_log_analytics_workspace.this.id
  logs_destination           = "log-analytics"
  tags                       = local.tags

  workload_profile {
    name                  = "Consumption"
    workload_profile_type = "Consumption"
  }
}

resource "azurerm_container_app" "this" {
  for_each = local.apps

  name                         = local.app_names[each.key]
  resource_group_name          = local.resource_group_name
  container_app_environment_id = azurerm_container_app_environment.this.id
  revision_mode                = "Single"
  workload_profile_name        = "Consumption"
  tags                         = merge(local.tags, { Personas = each.value.personas, Access = each.value.access })

  identity {
    type         = "UserAssigned"
    identity_ids = [azurerm_user_assigned_identity.workload[each.value.identity].id]
  }

  registry {
    server   = azurerm_container_registry.this.login_server
    identity = azurerm_user_assigned_identity.workload[each.value.identity].id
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
      cpu    = each.key == "api" ? 1 : 0.5
      memory = each.key == "api" ? "2Gi" : "1Gi"

      env {
        name  = "AZURE_CLIENT_ID"
        value = azurerm_user_assigned_identity.workload[each.value.identity].client_id
      }

      dynamic "env" {
        for_each = local.app_env[each.key]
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
      concurrent_requests = "50"
    }
  }

  depends_on = [azurerm_role_assignment.this]
}

resource "azurerm_container_app_job" "collector" {
  name                         = local.job_names.collector
  resource_group_name          = local.resource_group_name
  location                     = local.container_apps_location
  container_app_environment_id = azurerm_container_app_environment.this.id
  workload_profile_name        = "Consumption"
  replica_timeout_in_seconds   = 110
  replica_retry_limit          = 1
  tags                         = local.tags

  schedule_trigger_config {
    cron_expression          = var.collector_cron_expression
    parallelism              = 1
    replica_completion_count = 1
  }

  identity {
    type         = "UserAssigned"
    identity_ids = [azurerm_user_assigned_identity.workload["collector"].id]
  }

  registry {
    server   = azurerm_container_registry.this.login_server
    identity = azurerm_user_assigned_identity.workload["collector"].id
  }

  template {
    container {
      name   = "collector"
      image  = lookup(var.component_images, "collector", var.placeholder_job_image)
      cpu    = 0.25
      memory = "0.5Gi"

      env {
        name  = "AZURE_CLIENT_ID"
        value = azurerm_user_assigned_identity.workload["collector"].client_id
      }

      dynamic "env" {
        for_each = local.job_env.collector
        content {
          name  = env.key
          value = env.value
        }
      }
    }
  }

  depends_on = [azurerm_role_assignment.this]
}

resource "azurerm_container_app_job" "simulator" {
  name                         = local.job_names.simulator
  resource_group_name          = local.resource_group_name
  location                     = local.container_apps_location
  container_app_environment_id = azurerm_container_app_environment.this.id
  workload_profile_name        = "Consumption"
  replica_timeout_in_seconds   = 3600
  replica_retry_limit          = 0
  tags                         = local.tags

  manual_trigger_config {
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
  dynamic "secret" {
    for_each = local.password_auth_enabled ? [1] : []
    content {
      name                = "worker-password"
      identity            = azurerm_user_assigned_identity.workload["simulator"].id
      key_vault_secret_id = azurerm_key_vault_secret.parcel_password["worker"].id
    }
  }

  template {
    container {
      name   = "simulator"
      image  = lookup(var.component_images, "simulator", var.placeholder_job_image)
      cpu    = 0.25
      memory = "0.5Gi"

      env {
        name  = "AZURE_CLIENT_ID"
        value = azurerm_user_assigned_identity.workload["simulator"].client_id
      }
      dynamic "env" {
        for_each = local.password_auth_enabled ? [1] : []
        content {
          name        = "R4T_WORKER_PASSWORD"
          secret_name = "worker-password"
        }
      }

      dynamic "env" {
        for_each = local.job_env.simulator
        content {
          name  = env.key
          value = env.value
        }
      }
    }
  }

  depends_on = [azurerm_role_assignment.this, azurerm_role_assignment.password_reader]
}
