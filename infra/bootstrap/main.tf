locals {
  suffix = random_id.this.hex
  tags = {
    ProjectName      = "r4tcolisexpress"
    Domain           = var.domain
    Workload         = var.workload
    TypeOfDeployment = "terraform-bootstrap"
  }

  # Fournisseurs de ressources utilisés par infra/ (l'infrastructure ne les
  # enregistre pas elle-même : resource_provider_registrations = "none").
  resource_providers = [
    "Microsoft.ApiManagement",
    "Microsoft.App",
    "Microsoft.CognitiveServices",
    "Microsoft.Consumption",
    "Microsoft.ContainerRegistry",
    "Microsoft.EventHub",
    "Microsoft.Fabric",
    "Microsoft.Insights",
    "Microsoft.KeyVault",
    "Microsoft.ManagedIdentity",
    "Microsoft.Maps",
    "Microsoft.OperationalInsights",
    "Microsoft.Search",
    "Microsoft.Storage",
  ]

  github_subject_prefix = format("repo:%s/%s", var.github_owner, var.github_repository)

  # Rôles de l'identité de déploiement, limités au groupe de ressources de son environnement.
  deploy_roles = ["Contributor", "AcrPush", "Key Vault Secrets Officer"]

  # Rôles que l'identité de déploiement ne peut jamais attribuer : propriétaire,
  # administrateur de l'accès utilisateur et administrateur RBAC.
  privileged_role_ids = "8e3af657-a8ff-443c-a75c-2fe8c4bcb635, 18d7d88d-d35e-4fb5-a5c3-7773c20a72d9, f58310d9-a9f6-439a-9e8d-f62e7b41a168"
  rbac_condition      = <<-EOT
    (
     (
      !(ActionMatches{'Microsoft.Authorization/roleAssignments/write'})
     )
     OR
     (
      @Request[Microsoft.Authorization/roleAssignments:RoleDefinitionId] ForAnyOfAllValues:GuidNotEquals {${local.privileged_role_ids}}
     )
    )
    AND
    (
     (
      !(ActionMatches{'Microsoft.Authorization/roleAssignments/delete'})
     )
     OR
     (
      @Resource[Microsoft.Authorization/roleAssignments:RoleDefinitionId] ForAnyOfAllValues:GuidNotEquals {${local.privileged_role_ids}}
     )
    )
  EOT

  deploy_role_assignments = merge([
    for env in keys(var.environments) : {
      for role in local.deploy_roles : "${env}-${role}" => {
        environment = env
        role        = role
      }
    }
  ]...)
}

resource "random_id" "this" {
  keepers = {
    subscription_id = var.subscription_id
  }
  byte_length = 2
}

resource "azapi_resource_action" "register_provider" {
  for_each = var.register_resource_providers ? toset(local.resource_providers) : toset([])

  type        = "Microsoft.Resources/providers@2021-04-01"
  resource_id = format("/subscriptions/%s/providers/%s", var.subscription_id, each.value)
  action      = "register"
  method      = "POST"
}

# --- Plateforme CI/CD : état Terraform et identités GitHub ----------------------

resource "azurerm_resource_group" "cicd" {
  count = var.cicd_resource_group_name == "" ? 1 : 0

  name     = format("rg-cicd-%s-%s-%s-%s", var.region, var.domain, var.workload, local.suffix)
  location = var.location
  tags     = local.tags
}

data "azurerm_resource_group" "cicd" {
  count = var.cicd_resource_group_name != "" ? 1 : 0

  name = var.cicd_resource_group_name
}

locals {
  cicd_resource_group = var.cicd_resource_group_name != "" ? {
    name     = data.azurerm_resource_group.cicd[0].name
    location = data.azurerm_resource_group.cicd[0].location
    } : {
    name     = azurerm_resource_group.cicd[0].name
    location = azurerm_resource_group.cicd[0].location
  }
}
resource "azurerm_storage_account" "tfstate" {
  name                            = format("sttfstate%s%s%s%s", var.region, var.domain, var.workload, local.suffix)
  resource_group_name             = local.cicd_resource_group.name
  location                        = local.cicd_resource_group.location
  account_kind                    = "StorageV2"
  account_tier                    = "Standard"
  account_replication_type        = "ZRS"
  min_tls_version                 = "TLS1_2"
  shared_access_key_enabled       = false
  default_to_oauth_authentication = true
  allow_nested_items_to_be_public = false
  tags                            = local.tags

  blob_properties {
    versioning_enabled = true

    delete_retention_policy {
      days = 30
    }

    container_delete_retention_policy {
      days = 30
    }
  }

  lifecycle {
    prevent_destroy = true
  }
}

resource "azurerm_storage_container" "tfstate" {
  name                  = "tfstate"
  storage_account_id    = azurerm_storage_account.tfstate.id
  container_access_type = "private"

  lifecycle {
    prevent_destroy = true
  }
}

resource "azurerm_user_assigned_identity" "deploy" {
  for_each = var.environments

  name                = format("id-github-%s-%s-%s-%s", each.key, var.domain, var.workload, local.suffix)
  resource_group_name = local.cicd_resource_group.name
  location            = local.cicd_resource_group.location
  tags                = merge(local.tags, { Environment = each.key })
}

# Déploiement : uniquement depuis l'environnement GitHub protégé (branche main).
resource "azurerm_federated_identity_credential" "environment" {
  for_each = var.environments

  name                      = format("github-environment-%s", each.key)
  user_assigned_identity_id = azurerm_user_assigned_identity.deploy[each.key].id
  issuer                    = "https://token.actions.githubusercontent.com"
  audience                  = ["api://AzureADTokenExchange"]
  subject                   = format("%s:environment:%s", local.github_subject_prefix, each.key)
}

# Plan sur les pull requests du dépôt (les forks ne reçoivent pas de jeton OIDC).
resource "azurerm_federated_identity_credential" "pull_request" {
  name                      = "github-pull-request"
  user_assigned_identity_id = azurerm_user_assigned_identity.deploy[var.pull_request_environment].id
  issuer                    = "https://token.actions.githubusercontent.com"
  audience                  = ["api://AzureADTokenExchange"]
  subject                   = format("%s:pull_request", local.github_subject_prefix)
}

# --- Groupes de ressources des environnements -----------------------------------

resource "azurerm_resource_group" "environment" {
  for_each = { for name, env in var.environments : name => env if env.resource_group_name == "" }

  name     = format("rg-%s-%s-%s-%s-%s", each.key, var.region, var.domain, var.workload, local.suffix)
  location = var.location
  tags     = merge(local.tags, { Environment = each.key })
}

data "azurerm_resource_group" "existing" {
  for_each = { for name, env in var.environments : name => env if env.resource_group_name != "" }

  name = each.value.resource_group_name
}

locals {
  environment_resource_groups = merge(
    { for name, rg in azurerm_resource_group.environment : name => { id = rg.id, name = rg.name } },
    { for name, rg in data.azurerm_resource_group.existing : name => { id = rg.id, name = rg.name } },
  )
}

resource "azurerm_role_assignment" "deploy" {
  for_each = local.deploy_role_assignments

  scope                = local.environment_resource_groups[each.value.environment].id
  role_definition_name = each.value.role
  principal_id         = azurerm_user_assigned_identity.deploy[each.value.environment].principal_id
  principal_type       = "ServicePrincipal"
}

# L'infrastructure attribue des rôles à ses identités managées, jamais de rôle privilégié.
resource "azurerm_role_assignment" "deploy_rbac_admin" {
  for_each = var.environments

  scope                = local.environment_resource_groups[each.key].id
  role_definition_name = "Role Based Access Control Administrator"
  principal_id         = azurerm_user_assigned_identity.deploy[each.key].principal_id
  principal_type       = "ServicePrincipal"
  condition_version    = "2.0"
  condition            = local.rbac_condition
}

resource "azurerm_role_assignment" "deploy_state" {
  for_each = var.environments

  scope                = azurerm_storage_container.tfstate.id
  role_definition_name = "Storage Blob Data Contributor"
  principal_id         = azurerm_user_assigned_identity.deploy[each.key].principal_id
  principal_type       = "ServicePrincipal"
}

resource "azurerm_role_assignment" "state_contributors" {
  for_each = toset(var.state_contributor_object_ids)

  scope                = azurerm_storage_container.tfstate.id
  role_definition_name = "Storage Blob Data Contributor"
  principal_id         = each.value
}
