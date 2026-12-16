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

  # Liste blanche (ABAC) : les seuls rôles intégrés que infra/ attribue (rbac.tf,
  # parcel.tf), donc les seuls que l'identité de déploiement peut attribuer ou
  # retirer, et seulement à des principaux de service ou à des groupes (jamais à un
  # utilisateur ni à un invité). GUID vérifiés le 16/12/2026 avec
  # `az role definition list --name "<rôle>" --query "[0].name"`.
  # Un nouveau rôle dans infra/ doit être ajouté ici, sinon l'apply échoue en 403.
  assignable_role_ids = {
    "AcrPull"                        = "7f951dda-4ed3-4680-a7ca-43fe172d538d"
    "Azure Maps Data Reader"         = "423170ca-a8f6-4b0f-8487-9e4eb8f49bfa"
    "Cognitive Services OpenAI User" = "5e0bd9bd-7b93-4f28-af87-19fc36ad61bd"
    "Foundry User"                   = "53ca6127-db72-4b80-b1b0-d745d6d5456d"
    "Key Vault Secrets Officer"      = "b86a8fe4-44ce-4948-aee5-eccb2c155cd7"
    "Key Vault Secrets User"         = "4633458b-17de-408a-b874-0445c86b69e6"
    "Monitoring Metrics Publisher"   = "3913510d-42f4-4e42-8a64-420c390055eb"
    "Search Index Data Contributor"  = "8ebe5a00-799e-43f5-93ac-243d3dce84a7"
    "Search Index Data Reader"       = "1407120a-92aa-4202-b7e9-c0e197c71c8f"
    "Search Service Contributor"     = "7ca78c08-252a-4471-8644-bb5ff32d4ba0"
    "Storage Blob Data Contributor"  = "ba92f5b4-2d11-453d-a403-e96b0029c9fe"
    "Storage Blob Data Reader"       = "2a2b9908-6ea1-4ae2-8e65-a410df84e7d1"
  }
  assignable_role_list = join(", ", values(local.assignable_role_ids))

  rbac_condition = <<-EOT
    (
     (
      !(ActionMatches{'Microsoft.Authorization/roleAssignments/write'})
     )
     OR
     (
      @Request[Microsoft.Authorization/roleAssignments:RoleDefinitionId] ForAnyOfAnyValues:GuidEquals {${local.assignable_role_list}}
      AND
      @Request[Microsoft.Authorization/roleAssignments:PrincipalType] ForAnyOfAnyValues:StringEqualsIgnoreCase {'ServicePrincipal', 'Group'}
     )
    )
    AND
    (
     (
      !(ActionMatches{'Microsoft.Authorization/roleAssignments/delete'})
     )
     OR
     (
      @Resource[Microsoft.Authorization/roleAssignments:RoleDefinitionId] ForAnyOfAnyValues:GuidEquals {${local.assignable_role_list}}
      AND
      @Resource[Microsoft.Authorization/roleAssignments:PrincipalType] ForAnyOfAnyValues:StringEqualsIgnoreCase {'ServicePrincipal', 'Group'}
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
  # Même exemption que le groupe de la charge de travail : sans elle, la stratégie de
  # gouvernance du tenant force le compte d'état en accès privé, et les runners GitHub
  # hébergés ne peuvent plus lire l'état. L'accès reste Entra ID seulement (clés
  # partagées désactivées) et le compte est verrouillé contre la suppression.
  tags = merge(local.tags, { SecurityControl = "Ignore" })
}

data "azurerm_resource_group" "cicd" {
  count = var.cicd_resource_group_name != "" ? 1 : 0

  name = var.cicd_resource_group_name

  lifecycle {
    precondition {
      condition     = !contains([for env in values(var.environments) : env.resource_group_name], var.cicd_resource_group_name)
      error_message = "The CI/CD resource group must not be a workload resource group: the deployment identity is Contributor there."
    }
  }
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

# Les identités CI/CD n'ont aucun rôle sur ce groupe (C2) : l'identité de déploiement
# ne peut ni modifier ses propres identifiants fédérés, ni toucher au compte d'état.
resource "azurerm_storage_account" "tfstate" {
  #checkov:skip=CKV2_AZURE_1:Microsoft-managed keys are sufficient for the state of a 24-hour dev environment with fictitious data.
  #checkov:skip=CKV2_AZURE_33:No private endpoint: GitHub-hosted runners reach the state over the public endpoint, Entra ID only.
  #checkov:skip=CKV_AZURE_59:Public network access is required by GitHub-hosted runners; shared keys are disabled.
  #checkov:skip=CKV_AZURE_35:Same as CKV_AZURE_59 (no network deny-by-default for GitHub-hosted runners).
  #checkov:skip=CKV_AZURE_33:The state account has no queue service in use.
  #checkov:skip=CKV_AZURE_206:ZRS is enough for the state of a dev environment; versioning and soft delete cover mistakes.
  #checkov:skip=CKV2_AZURE_41:Shared keys are disabled, so no account-key SAS can be issued.
  name                            = format("sttfstate%s%s%s%s", var.region, var.domain, var.workload, local.suffix)
  resource_group_name             = local.cicd_resource_group.name
  location                        = local.cicd_resource_group.location
  account_kind                    = "StorageV2"
  account_tier                    = "Standard"
  account_replication_type        = "ZRS"
  min_tls_version                 = "TLS1_2"
  https_traffic_only_enabled      = true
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

# Un conteneur par environnement : l'identité d'un environnement ne peut lire ni
# réécrire l'état d'un autre.
resource "azurerm_storage_container" "tfstate" {
  #checkov:skip=CKV2_AZURE_21:Blob read logging deferred; access is limited to the CI/CD identities and the operator.
  for_each = var.environments

  name                  = format("tfstate-%s", each.key)
  storage_account_id    = azurerm_storage_account.tfstate.id
  container_access_type = "private"

  lifecycle {
    prevent_destroy = true
  }
}

# Identité de déploiement : uniquement depuis l'environnement GitHub protégé (main).
resource "azurerm_user_assigned_identity" "deploy" {
  for_each = var.environments

  name                = format("id-github-%s-%s-%s-%s", each.key, var.domain, var.workload, local.suffix)
  resource_group_name = local.cicd_resource_group.name
  location            = local.cicd_resource_group.location
  tags                = merge(local.tags, { Environment = each.key, Usage = "deploy" })
}

resource "azurerm_federated_identity_credential" "environment" {
  for_each = var.environments

  name                      = format("github-environment-%s", each.key)
  user_assigned_identity_id = azurerm_user_assigned_identity.deploy[each.key].id
  issuer                    = "https://token.actions.githubusercontent.com"
  audience                  = ["api://AzureADTokenExchange"]
  subject                   = format("%s:environment:%s", local.github_subject_prefix, each.key)
}

# Identité de plan (C1) : lecture seule, utilisée par les pull requests. Le code
# d'une pull request s'exécute avec cette identité : elle ne peut rien modifier.
resource "azurerm_user_assigned_identity" "plan" {
  for_each = var.environments

  name                = format("id-github-plan-%s-%s-%s-%s", each.key, var.domain, var.workload, local.suffix)
  resource_group_name = local.cicd_resource_group.name
  location            = local.cicd_resource_group.location
  tags                = merge(local.tags, { Environment = each.key, Usage = "plan" })
}

# Plan sur les pull requests du dépôt (les forks ne reçoivent pas de jeton OIDC).
resource "azurerm_federated_identity_credential" "pull_request" {
  name                      = "github-pull-request"
  user_assigned_identity_id = azurerm_user_assigned_identity.plan[var.pull_request_environment].id
  issuer                    = "https://token.actions.githubusercontent.com"
  audience                  = ["api://AzureADTokenExchange"]
  subject                   = format("%s:pull_request", local.github_subject_prefix)
}

# Verrous posés par l'opérateur (C2). Aucune identité CI/CD n'a `Microsoft.Authorization/locks/*` :
# elles ne peuvent pas les lever. Pour modifier une identité (identifiants fédérés,
# étiquettes), l'opérateur retire d'abord son verrou.
resource "azurerm_management_lock" "tfstate" {
  name       = "lock-tfstate-cannot-delete"
  scope      = azurerm_storage_account.tfstate.id
  lock_level = "CanNotDelete"
  notes      = "Terraform state of every environment (infra/bootstrap)."

  depends_on = [azurerm_storage_container.tfstate]
}

resource "azurerm_management_lock" "deploy_identity" {
  for_each = var.environments

  name       = "lock-identity-read-only"
  scope      = azurerm_user_assigned_identity.deploy[each.key].id
  lock_level = "ReadOnly"
  notes      = "GitHub deployment identity: federated credentials are managed by infra/bootstrap only."

  depends_on = [azurerm_federated_identity_credential.environment]
}

resource "azurerm_management_lock" "plan_identity" {
  for_each = var.environments

  name       = "lock-identity-read-only"
  scope      = azurerm_user_assigned_identity.plan[each.key].id
  lock_level = "ReadOnly"
  notes      = "GitHub plan identity: federated credentials are managed by infra/bootstrap only."

  depends_on = [azurerm_federated_identity_credential.pull_request]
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

  scope                = azurerm_storage_container.tfstate[each.key].id
  role_definition_name = "Storage Blob Data Contributor"
  principal_id         = azurerm_user_assigned_identity.deploy[each.key].principal_id
  principal_type       = "ServicePrincipal"
}

# Identité de plan : lecture du groupe de ressources et de l'état de son seul
# environnement. Le plan des pull requests s'exécute avec -lock=false.
resource "azurerm_role_assignment" "plan_reader" {
  for_each = var.environments

  scope                = local.environment_resource_groups[each.key].id
  role_definition_name = "Reader"
  principal_id         = azurerm_user_assigned_identity.plan[each.key].principal_id
  principal_type       = "ServicePrincipal"
}

resource "azurerm_role_assignment" "plan_state" {
  for_each = var.environments

  scope                = azurerm_storage_container.tfstate[each.key].id
  role_definition_name = "Storage Blob Data Reader"
  principal_id         = azurerm_user_assigned_identity.plan[each.key].principal_id
  principal_type       = "ServicePrincipal"
}

# Personnes ou groupes qui exécutent Terraform depuis un poste (adoption, migration
# de l'état) : tous les conteneurs d'état.
resource "azurerm_role_assignment" "state_contributors" {
  for_each = toset(var.state_contributor_object_ids)

  scope                = azurerm_storage_account.tfstate.id
  role_definition_name = "Storage Blob Data Contributor"
  principal_id         = each.value
}
