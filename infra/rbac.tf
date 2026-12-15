# Moindre privilège : chaque identité ne reçoit que les rôles de plan de données
# dont elle a besoin, au plus petit périmètre possible. Aucune clé d'accès.
# Les accès aux données Fabric passent par les rôles de l'espace de travail (fabric.tf).

locals {
  team_enabled = var.team_group_object_id != ""

  role_assignments = merge(
    {
      for identity in local.identities : "${identity}-acr-pull" => {
        scope          = azurerm_container_registry.this.id
        role           = "AcrPull"
        principal_id   = azurerm_user_assigned_identity.workload[identity].principal_id
        principal_type = "ServicePrincipal"
      }
    },
    {
      "api-proofs-contributor" = {
        scope          = azurerm_storage_container.proofs.id
        role           = "Storage Blob Data Contributor"
        principal_id   = azurerm_user_assigned_identity.workload["api"].principal_id
        principal_type = "ServicePrincipal"
      }
      "api-ai-audit-contributor" = {
        scope          = azurerm_storage_container.ai_audit.id
        role           = "Storage Blob Data Contributor"
        principal_id   = azurerm_user_assigned_identity.workload["api"].principal_id
        principal_type = "ServicePrincipal"
      }
      "api-maps-reader" = {
        scope          = azurerm_maps_account.this.id
        role           = "Azure Maps Data Reader"
        principal_id   = azurerm_user_assigned_identity.workload["api"].principal_id
        principal_type = "ServicePrincipal"
      }
      "api-foundry-user" = {
        scope          = azurerm_cognitive_account.foundry.id
        role           = "Foundry User"
        principal_id   = azurerm_user_assigned_identity.workload["api"].principal_id
        principal_type = "ServicePrincipal"
      }
      "project-foundry-user" = {
        scope          = azurerm_cognitive_account.foundry.id
        role           = "Foundry User"
        principal_id   = azurerm_cognitive_account_project.this.identity[0].principal_id
        principal_type = "ServicePrincipal"
      }
      "collector-secrets-user" = {
        scope          = azurerm_key_vault.this.id
        role           = "Key Vault Secrets User"
        principal_id   = azurerm_user_assigned_identity.workload["collector"].principal_id
        principal_type = "ServicePrincipal"
      }
    },
    var.apim_enabled ? {
      "apim-metrics-publisher" = {
        scope          = azurerm_application_insights.this.id
        role           = "Monitoring Metrics Publisher"
        principal_id   = azurerm_api_management.gateway[0].identity[0].principal_id
        principal_type = "ServicePrincipal"
      }
    } : {},
    var.ai_search_enabled ? {
      "api-search-reader" = {
        scope          = azurerm_search_service.this[0].id
        role           = "Search Index Data Reader"
        principal_id   = azurerm_user_assigned_identity.workload["api"].principal_id
        principal_type = "ServicePrincipal"
      }
      "project-search-index-contributor" = {
        scope          = azurerm_search_service.this[0].id
        role           = "Search Index Data Contributor"
        principal_id   = azurerm_cognitive_account_project.this.identity[0].principal_id
        principal_type = "ServicePrincipal"
      }
      "project-search-service-contributor" = {
        scope          = azurerm_search_service.this[0].id
        role           = "Search Service Contributor"
        principal_id   = azurerm_cognitive_account_project.this.identity[0].principal_id
        principal_type = "ServicePrincipal"
      }
      "search-foundry-openai-user" = {
        scope          = azurerm_cognitive_account.foundry.id
        role           = "Cognitive Services OpenAI User"
        principal_id   = azurerm_search_service.this[0].identity[0].principal_id
        principal_type = "ServicePrincipal"
      }
    } : {},
    local.team_enabled ? {
      "team-foundry-user" = {
        scope          = azurerm_cognitive_account.foundry.id
        role           = "Foundry User"
        principal_id   = var.team_group_object_id
        principal_type = "Group"
      }
      "team-secrets-officer" = {
        scope          = azurerm_key_vault.this.id
        role           = "Key Vault Secrets Officer"
        principal_id   = var.team_group_object_id
        principal_type = "Group"
      }
      "team-proofs-reader" = {
        scope          = azurerm_storage_account.proofs.id
        role           = "Storage Blob Data Reader"
        principal_id   = var.team_group_object_id
        principal_type = "Group"
      }
    } : {},
    local.team_enabled && var.ai_search_enabled ? {
      "team-search-index-contributor" = {
        scope          = azurerm_search_service.this[0].id
        role           = "Search Index Data Contributor"
        principal_id   = var.team_group_object_id
        principal_type = "Group"
      }
    } : {}
  )
}

resource "azurerm_role_assignment" "this" {
  for_each = local.role_assignments

  scope                = each.value.scope
  role_definition_name = each.value.role
  principal_id         = each.value.principal_id
  principal_type       = each.value.principal_type
}
