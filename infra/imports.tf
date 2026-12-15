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
