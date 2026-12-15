# Microsoft Foundry : une ressource AI Services avec un projet (agents gérés,
# configuration de base), les déploiements de modèles et, pour Foundry IQ,
# Azure AI Search. Authentification par Entra ID uniquement.

resource "azurerm_cognitive_account" "foundry" {
  name                          = local.names.ai_services
  resource_group_name           = local.resource_group_name
  location                      = local.ai_location
  kind                          = "AIServices"
  sku_name                      = "S0"
  custom_subdomain_name         = local.names.ai_services
  local_auth_enabled            = false
  project_management_enabled    = true
  public_network_access_enabled = true
  tags                          = local.tags

  identity {
    type = "SystemAssigned"
  }
}

resource "azurerm_cognitive_account_project" "this" {
  name                 = local.names.ai_project
  cognitive_account_id = azurerm_cognitive_account.foundry.id
  location             = local.ai_location
  display_name         = "Tour de contrôle R4T"
  description          = "Agents Tour de contrôle et Support, modèles de décision"
  tags                 = local.tags

  identity {
    type = "SystemAssigned"
  }
}

resource "azurerm_cognitive_deployment" "this" {
  for_each = var.model_deployments

  name                 = each.key
  cognitive_account_id = azurerm_cognitive_account.foundry.id

  model {
    format  = each.value.model_format
    name    = each.value.model_name
    version = each.value.model_version
  }

  sku {
    name     = each.value.sku_name
    capacity = each.value.capacity
  }
}

resource "azurerm_search_service" "this" {
  count = var.ai_search_enabled ? 1 : 0

  name                          = local.names.search_service
  resource_group_name           = local.resource_group_name
  location                      = local.resource_group_location
  sku                           = "basic"
  replica_count                 = 1
  partition_count               = 1
  semantic_search_sku           = "free"
  local_authentication_enabled  = false
  public_network_access_enabled = true
  tags                          = local.tags

  identity {
    type = "SystemAssigned"
  }
}
