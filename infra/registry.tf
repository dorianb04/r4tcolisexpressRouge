resource "azurerm_container_registry" "this" {
  name                   = local.names.container_registry
  resource_group_name    = local.resource_group_name
  location               = local.resource_group_location
  sku                    = "Basic"
  admin_enabled          = false
  anonymous_pull_enabled = false
  tags                   = local.tags
}
