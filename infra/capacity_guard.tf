provider "azapi" {
  subscription_id = var.subscription_id
  tenant_id       = var.tenant_id
  use_oidc        = var.use_oidc
  use_cli         = !var.use_oidc
}

# Workspace administrators need not be capacity administrators. When the native
# Fabric capacity listing is unavailable, gate reads on the authoritative ARM state.
data "azapi_resource" "fabric_capacity_health" {
  count = var.fabric_skip_capacity_state_validation ? 1 : 0

  type                   = "Microsoft.Fabric/capacities@2023-11-01"
  resource_id            = azurerm_fabric_capacity.this.id
  response_export_values = ["properties.state"]

  lifecycle {
    postcondition {
      condition     = try(self.output.properties.state == "Active", false)
      error_message = "The adopted Fabric capacity must be Active in ARM before reading or changing its workspace. Stop instead of dropping unavailable items from state."
    }
  }
}
