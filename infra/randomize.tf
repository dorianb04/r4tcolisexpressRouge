resource "random_id" "resource_group_name_suffix" {
  count = var.name_suffix == "" ? 1 : 0

  keepers = {
    first = data.azurerm_client_config.current.subscription_id
  }
  byte_length = 2
}
