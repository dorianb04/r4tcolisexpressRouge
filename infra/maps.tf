# Itinéraires et heures d'arrivée (DEC-013). Authentification Entra ID uniquement :
# l'application obtient un jeton avec son identité et le transmet au navigateur.

resource "azurerm_maps_account" "this" {
  name                         = local.names.maps_account
  resource_group_name          = local.resource_group_name
  location                     = var.maps_location
  sku_name                     = "G2"
  local_authentication_enabled = false
  tags                         = local.tags
}
