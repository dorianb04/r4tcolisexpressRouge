# Stockage des preuves de passage (photos, signatures) : accès par Entra ID
# uniquement, clés partagées désactivées, versions et suppression réversible.

resource "azurerm_storage_account" "proofs" {
  name                             = local.names.storage_account
  resource_group_name              = local.resource_group_name
  location                         = local.resource_group_location
  account_kind                     = "StorageV2"
  account_tier                     = "Standard"
  account_replication_type         = var.storage_replication_type
  min_tls_version                  = "TLS1_2"
  https_traffic_only_enabled       = true
  shared_access_key_enabled        = false
  default_to_oauth_authentication  = true
  allow_nested_items_to_be_public  = false
  cross_tenant_replication_enabled = false
  local_user_enabled               = false
  tags                             = local.tags

  blob_properties {
    versioning_enabled = true

    delete_retention_policy {
      days = 7
    }

    container_delete_retention_policy {
      days = 7
    }
  }
}

resource "azurerm_storage_container" "proofs" {
  name                  = "preuves"
  storage_account_id    = azurerm_storage_account.proofs.id
  container_access_type = "private"
}

resource "azurerm_storage_container" "ai_audit" {
  name                  = "audit-ia"
  storage_account_id    = azurerm_storage_account.proofs.id
  container_access_type = "private"
}
