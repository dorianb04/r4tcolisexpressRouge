resource "azurerm_user_assigned_identity" "workload" {
  for_each = local.identities

  name                = format("id-%s-%s", each.key, local.resource_suffix_kebabcase)
  resource_group_name = local.resource_group_name
  location            = local.resource_group_location
  tags                = local.tags
}
