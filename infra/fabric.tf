resource "azurerm_fabric_capacity" "this" {
  name                = local.names.fabric_capacity
  resource_group_name = local.resource_group_name
  location            = local.resource_group_location

  administration_members = var.fabric_capacity_admins

  sku {
    name = var.fabric_sku
    tier = "Fabric"
  }

  tags = local.tags
}

data "fabric_capacity" "this" {
  count = var.existing_fabric_capacity_id == "" ? 1 : 0

  display_name = azurerm_fabric_capacity.this.name

  depends_on = [azurerm_fabric_capacity.this]
}

resource "fabric_workspace" "this" {
  display_name                   = var.fabric_workspace_name
  capacity_id                    = var.existing_fabric_capacity_id != "" ? var.existing_fabric_capacity_id : data.fabric_capacity.this[0].id
  skip_capacity_state_validation = var.fabric_skip_capacity_state_validation

  depends_on = [data.azapi_resource.fabric_capacity_health]

  # Contient aussi des éléments créés par l'équipe hors Terraform.
  lifecycle {
    prevent_destroy = true
  }
}

# Système de référence (CON-007) : le schéma et les données sont chargés depuis le
# bacpac du hackathon (README, étape 3), puis enrichis par migrations versionnées.
resource "fabric_sql_database" "this" {
  display_name = var.fabric_workspace_name
  workspace_id = fabric_workspace.this.id

  lifecycle {
    prevent_destroy = true
  }
}

locals {
  fabric_role_assignments = merge(
    {
      # Écriture dans la base SQL, lecture de l'Eventhouse (KQL).
      api = {
        principal_id   = azurerm_user_assigned_identity.workload["api"].principal_id
        principal_type = "ServicePrincipal"
        role           = "Contributor"
      }
      # Écriture des imprévus dans la base SQL.
      collector = {
        principal_id   = azurerm_user_assigned_identity.workload["collector"].principal_id
        principal_type = "ServicePrincipal"
        role           = "Contributor"
      }
      # Envoi des positions au point de terminaison Entra ID de l'Eventstream.
      simulator = {
        principal_id   = azurerm_user_assigned_identity.workload["simulator"].principal_id
        principal_type = "ServicePrincipal"
        role           = "Contributor"
      }
    },
    local.team_enabled ? {
      team = {
        principal_id   = var.team_group_object_id
        principal_type = "Group"
        role           = "Admin"
      }
    } : {},
    {
      for admin in var.fabric_workspace_admins : "admin-${admin.id}" => {
        principal_id   = admin.id
        principal_type = admin.type
        role           = "Admin"
      }
    }
  )
}

resource "fabric_workspace_role_assignment" "this" {
  for_each = local.fabric_role_assignments

  workspace_id = fabric_workspace.this.id
  role         = each.value.role

  principal = {
    id   = each.value.principal_id
    type = each.value.principal_type
  }
}
