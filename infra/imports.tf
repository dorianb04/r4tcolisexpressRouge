# Adoption de l'environnement créé par le Terraform d'origine (état local perdu ou
# resté sur un poste) : ces blocs importent les éléments existants au premier
# `apply`, puis deviennent sans effet. Les données Fabric sont conservées.

import {
  for_each = var.import_existing_fabric_capacity ? toset([local.names.fabric_capacity]) : toset([])

  to = azurerm_fabric_capacity.this
  id = format("%s/providers/Microsoft.Fabric/capacities/%s", local.resource_group_id, each.value)
}

import {
  for_each = var.existing_fabric_workspace_id != "" ? toset([var.existing_fabric_workspace_id]) : toset([])

  to = fabric_workspace.this
  id = each.value
}

import {
  for_each = var.existing_fabric_sql_database_id != "" ? toset([var.existing_fabric_sql_database_id]) : toset([])

  to = fabric_sql_database.this
  id = format("%s/%s", var.existing_fabric_workspace_id, each.value)
}

# Ressources IA créées à la main avant le code (tag « arm-bootstrap », 15/12/2026) :
# importées au lieu d'être recréées. Les identifiants découlent du nommage CAF.
import {
  for_each = var.import_existing_ai_resources ? toset([local.names.ai_services]) : toset([])

  to = azurerm_cognitive_account.foundry
  id = format("%s/providers/Microsoft.CognitiveServices/accounts/%s", local.resource_group_id, each.value)
}

import {
  for_each = var.import_existing_ai_resources ? var.model_deployments : {}

  to = azurerm_cognitive_deployment.this[each.key]
  id = format("%s/providers/Microsoft.CognitiveServices/accounts/%s/deployments/%s", local.resource_group_id, local.names.ai_services, each.key)
}

import {
  for_each = var.import_existing_ai_resources && var.ai_search_enabled ? toset([local.names.search_service]) : toset([])

  to = azurerm_search_service.this[0]
  id = format("%s/providers/Microsoft.Search/searchServices/%s", local.resource_group_id, each.value)
}

import {
  for_each = var.import_existing_ai_resources ? toset([local.names.ai_project]) : toset([])

  to = azurerm_cognitive_account_project.this
  id = format("%s/providers/Microsoft.CognitiveServices/accounts/%s/projects/%s", local.resource_group_id, local.names.ai_services, each.value)
}

import {
  for_each = var.existing_role_assignment_ids

  to = azurerm_role_assignment.this[each.key]
  id = each.value
}
