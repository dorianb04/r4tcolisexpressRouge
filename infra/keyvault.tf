# Sécurité : coffre en mode RBAC, sans politique d'accès. Il ne contient que la clé
# de l'API d'imprévus, posée par le pipeline depuis un secret GitHub : aucune
# valeur secrète ne transite par l'état Terraform.

resource "azurerm_key_vault" "this" {
  name                       = local.names.key_vault
  resource_group_name        = local.resource_group_name
  location                   = local.resource_group_location
  tenant_id                  = var.tenant_id
  sku_name                   = "standard"
  rbac_authorization_enabled = true
  purge_protection_enabled   = var.key_vault_purge_protection_enabled
  soft_delete_retention_days = 7
  tags                       = local.tags
}
