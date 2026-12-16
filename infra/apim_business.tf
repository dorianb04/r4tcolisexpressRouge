locals {
  parcel_apis = var.parcel_enabled && var.apim_enabled ? toset(keys(local.parcel_services)) : toset([])
}

resource "azurerm_api_management_api" "parcel" {
  for_each              = local.parcel_apis
  name                  = "r4t-${each.key}"
  api_management_name   = azurerm_api_management.gateway[0].name
  resource_group_name   = local.resource_group_name
  revision              = "1"
  display_name          = "R4T ${each.key}"
  path                  = each.key
  protocols             = ["https"]
  service_url           = "${local.parcel_urls[each.key]}/${each.key}"
  subscription_required = false
  import {
    content_format = "openapi+json"
    content_value  = file("${path.module}/api/${each.key}.openapi.json")
  }
}

resource "azurerm_api_management_api_policy" "parcel" {
  for_each            = local.parcel_apis
  api_name            = azurerm_api_management_api.parcel[each.key].name
  api_management_name = azurerm_api_management.gateway[0].name
  resource_group_name = local.resource_group_name
  xml_content = templatefile("${path.module}/api/${each.key == "identity" ? "identity" : "parcel"}-policy.xml.tftpl", {
    tenant_id     = var.tenant_id
    audience      = var.parcel_auth_audience
    name          = each.key
    origins       = local.parcel_origins
    password_auth = local.password_auth_enabled
    identity_url  = local.password_auth_enabled ? local.parcel_urls.identity : ""
  })
  depends_on = [azurerm_api_management_named_value.parcel_gateway]
}
