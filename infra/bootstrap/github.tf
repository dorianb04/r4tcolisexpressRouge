# Configuration GitHub en code : environnements protégés, variables lues par les
# workflows et règles de la branche main. Aucun secret : l'authentification Azure
# passe par OIDC.

locals {
  shared_variables = {
    AZURE_TENANT_ID         = var.tenant_id
    AZURE_SUBSCRIPTION_ID   = var.subscription_id
    TFSTATE_RESOURCE_GROUP  = local.cicd_resource_group.name
    TFSTATE_STORAGE_ACCOUNT = azurerm_storage_account.tfstate.name
    TFSTATE_CONTAINER       = azurerm_storage_container.tfstate.name
  }

  environment_variables = {
    for env, config in var.environments : env => merge(
      {
        AZURE_CLIENT_ID                       = azurerm_user_assigned_identity.deploy[env].client_id
        RESOURCE_GROUP_NAME                   = local.environment_resource_groups[env].name
        FABRIC_CAPACITY_ADMINS                = jsonencode(concat([azurerm_user_assigned_identity.deploy[env].principal_id], var.fabric_capacity_admin_upns))
        TEAM_GROUP_OBJECT_ID                  = var.team_group_object_id
        API_AUTH_AUDIENCE                     = config.api_auth_audience
        APIM_ENABLED                          = tostring(config.apim_enabled)
        APIM_PUBLISHER_EMAIL                  = config.apim_publisher_email
        FABRIC_REGISTRY_BACKEND_URL           = config.fabric_registry_backend_url
        FABRIC_REGISTRY_PUBLISHABLE_KEY       = config.fabric_registry_publishable_key
        FABRIC_SKIP_CAPACITY_STATE_VALIDATION = tostring(config.fabric_skip_capacity_state_validation)
        PARCEL_ENABLED                        = tostring(config.parcel_enabled)
        PARCEL_AUTH_AUDIENCE                  = config.parcel_auth_audience
        PARCEL_PORTAL_CLIENT_ID               = config.parcel_portal_client_id
        PARCEL_DELAY_MINUTES                  = tostring(config.parcel_delay_minutes)
        PARCEL_EVENTHUB_NAMESPACE             = config.parcel_eventhub_namespace
        PARCEL_EVENTHUB_NAME                  = config.parcel_eventhub_name
      },
      # Adoption : la capacité, l'espace de travail et la base existants sont importés,
      # et l'identité de déploiement devient administratrice de l'espace de travail.
      config.name_suffix == "" ? {} : {
        NAME_SUFFIX                     = config.name_suffix
        IMPORT_EXISTING_FABRIC_CAPACITY = "true"
        EXISTING_FABRIC_CAPACITY_ID     = config.existing_fabric_capacity_id
        EXISTING_FABRIC_WORKSPACE_ID    = config.existing_fabric_workspace_id
        EXISTING_FABRIC_SQL_DATABASE_ID = config.existing_fabric_sql_database_id
        FABRIC_WORKSPACE_ADMINS         = jsonencode([{ id = azurerm_user_assigned_identity.deploy[env].principal_id, type = "ServicePrincipal" }])
      }
    )
  }

  # Les jobs de pull request n'ont pas d'environnement GitHub : ils lisent les
  # variables du dépôt, alignées sur l'environnement planifié. GitHub refuse les
  # valeurs vides : elles sont omises et Terraform garde ses valeurs par défaut.
  repository_variables = {
    for name, value in merge(local.shared_variables, local.environment_variables[var.pull_request_environment]) : name => value if value != ""
  }

  environment_variable_items = merge([
    for env, variables in local.environment_variables : {
      for name, value in variables : "${env}-${name}" => {
        environment = env
        name        = name
        value       = value
      } if value != ""
    }
  ]...)
}

resource "github_repository_environment" "this" {
  for_each = var.manage_github ? var.environments : {}

  repository  = var.github_repository
  environment = each.key

  deployment_branch_policy {
    protected_branches     = false
    custom_branch_policies = true
  }
}

resource "github_repository_environment_deployment_policy" "main" {
  for_each = var.manage_github ? var.environments : {}

  repository     = var.github_repository
  environment    = github_repository_environment.this[each.key].environment
  branch_pattern = "main"
}

resource "github_actions_variable" "this" {
  for_each = var.manage_github ? local.repository_variables : {}

  repository    = var.github_repository
  variable_name = each.key
  value         = each.value
}

resource "github_actions_environment_variable" "this" {
  for_each = var.manage_github ? local.environment_variable_items : {}

  repository    = var.github_repository
  environment   = github_repository_environment.this[each.value.environment].environment
  variable_name = each.value.name
  value         = each.value.value
}

resource "github_repository_ruleset" "main" {
  count = var.manage_github ? 1 : 0

  name        = "main"
  repository  = var.github_repository
  target      = "branch"
  enforcement = "active"

  conditions {
    ref_name {
      include = ["~DEFAULT_BRANCH"]
      exclude = []
    }
  }

  # Les administrateurs peuvent fusionner sans approbation, mais toujours par PR.
  bypass_actors {
    actor_id    = 5
    actor_type  = "RepositoryRole"
    bypass_mode = "pull_request"
  }

  rules {
    deletion         = true
    non_fast_forward = true

    pull_request {
      required_approving_review_count   = var.required_approving_review_count
      dismiss_stale_reviews_on_push     = true
      required_review_thread_resolution = true
    }

    required_status_checks {
      strict_required_status_checks_policy = true

      dynamic "required_check" {
        for_each = toset(var.required_status_checks)
        content {
          context = required_check.value
        }
      }
    }
  }
}
