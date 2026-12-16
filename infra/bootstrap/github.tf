# Configuration GitHub en code : environnements protégés, variables et secrets lus
# par les workflows, règles de la branche main. Aucun secret Azure : OIDC.
#
# Dépôt public : une variable GitHub apparaît en clair dans les journaux. Les valeurs
# personnelles ou propres au tenant (UPN, adresses, identifiants d'objets, URL de
# l'API d'imprévus) sont donc des secrets GitHub, masqués dans les journaux.
#
# - Niveau dépôt (plan des pull requests) : identité de plan, lecture seule.
# - Environnement (main uniquement) : identité de déploiement. AZURE_CLIENT_ID
#   n'existe jamais au niveau du dépôt.

locals {
  # Paramètres non sensibles, connus au plan. GitHub refuse les valeurs vides : elles
  # sont omises et Terraform garde ses valeurs par défaut.
  config_variables = {
    for env, config in var.environments : env => {
      for name, value in {
        NAME_SUFFIX                           = config.name_suffix
        FABRIC_CAPACITY_NAME                  = config.fabric_capacity_name != "" ? config.fabric_capacity_name : (config.name_suffix == "" ? "" : format("fc%s%s%s%s%s", env, var.region, var.domain, var.workload, config.name_suffix))
        IMPORT_EXISTING_FABRIC_CAPACITY       = config.name_suffix == "" ? "" : "true"
        EXISTING_FABRIC_CAPACITY_ID           = config.existing_fabric_capacity_id
        EXISTING_FABRIC_WORKSPACE_ID          = config.existing_fabric_workspace_id
        EXISTING_FABRIC_SQL_DATABASE_ID       = config.existing_fabric_sql_database_id
        FABRIC_SKIP_CAPACITY_STATE_VALIDATION = tostring(config.fabric_skip_capacity_state_validation)
        API_AUTH_AUDIENCE                     = config.api_auth_audience
        APIM_ENABLED                          = tostring(config.apim_enabled)
        FABRIC_REGISTRY_BACKEND_URL           = config.fabric_registry_backend_url
        FABRIC_REGISTRY_PUBLISHABLE_KEY       = config.fabric_registry_publishable_key
        PARCEL_ENABLED                        = tostring(config.parcel_enabled)
        PARCEL_PASSWORD_AUTH                  = tostring(config.parcel_password_auth)
        PARCEL_PASSWORD_MIRRORING_EXCLUDED    = tostring(config.parcel_password_mirroring_excluded)
        PARCEL_AUTH_AUDIENCE                  = config.parcel_auth_audience
        PARCEL_PORTAL_CLIENT_ID               = config.parcel_portal_client_id
        PARCEL_DELAY_MINUTES                  = tostring(config.parcel_delay_minutes)
        PARCEL_EVENTHUB_NAMESPACE             = config.parcel_eventhub_namespace
        PARCEL_EVENTHUB_NAME                  = config.parcel_eventhub_name
      } : name => value if value != ""
    }
  }

  # Valeurs calculées (connues seulement après création) : toujours présentes.
  environment_variables = {
    for env in keys(var.environments) : env => merge(local.config_variables[env], {
      AZURE_CLIENT_ID     = azurerm_user_assigned_identity.deploy[env].client_id
      RESOURCE_GROUP_NAME = local.environment_resource_groups[env].name
      TFSTATE_CONTAINER   = azurerm_storage_container.tfstate[env].name
    })
  }

  repository_variables = merge(local.config_variables[var.pull_request_environment], {
    AZURE_TENANT_ID         = var.tenant_id
    AZURE_SUBSCRIPTION_ID   = var.subscription_id
    AZURE_PLAN_CLIENT_ID    = azurerm_user_assigned_identity.plan[var.pull_request_environment].client_id
    RESOURCE_GROUP_NAME     = local.environment_resource_groups[var.pull_request_environment].name
    TFSTATE_RESOURCE_GROUP  = local.cicd_resource_group.name
    TFSTATE_STORAGE_ACCOUNT = azurerm_storage_account.tfstate.name
    TFSTATE_CONTAINER       = azurerm_storage_container.tfstate[var.pull_request_environment].name
  })

  # Identifiant de l'application GitHub Actions (github.com), exigé sur chaque contrôle.
  github_actions_app_id = 15368

  # Secrets : la présence de chaque clé ne dépend que des variables d'entrée.
  environment_secrets = {
    for env, config in var.environments : env => merge(
      {
        FABRIC_CAPACITY_ADMINS = jsonencode(concat([azurerm_user_assigned_identity.deploy[env].principal_id], var.fabric_capacity_admin_upns))
      },
      # Adoption : l'identité de déploiement devient administratrice de l'espace de travail existant.
      config.name_suffix == "" ? {} : {
        FABRIC_WORKSPACE_ADMINS = jsonencode([{ id = azurerm_user_assigned_identity.deploy[env].principal_id, type = "ServicePrincipal" }])
      },
      {
        for name, value in {
          TEAM_GROUP_OBJECT_ID  = var.team_group_object_id
          BUDGET_CONTACT_EMAILS = length(var.budget_contact_emails) > 0 ? jsonencode(var.budget_contact_emails) : ""
          APIM_PUBLISHER_EMAIL  = config.apim_publisher_email
          EVENTS_API_URL        = config.events_api_url
        } : name => value if value != ""
      }
    )
  }

  environment_variable_items = merge([
    for env, variables in local.environment_variables : {
      for name, value in variables : "${env}-${name}" => { environment = env, name = name, value = value }
    }
  ]...)

  environment_secret_items = merge([
    for env, secrets in local.environment_secrets : {
      for name, value in secrets : "${env}-${name}" => { environment = env, name = name, value = value }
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

# Les règles de main existent avant la moindre variable ou le moindre secret.
resource "github_actions_variable" "this" {
  for_each = var.manage_github ? local.repository_variables : {}

  repository    = var.github_repository
  variable_name = each.key
  value         = each.value

  depends_on = [github_repository_ruleset.main, github_repository_ruleset.main_checks]
}

resource "github_actions_secret" "this" {
  for_each = var.manage_github ? local.environment_secrets[var.pull_request_environment] : {}

  repository  = var.github_repository
  secret_name = each.key
  value       = each.value

  depends_on = [github_repository_ruleset.main, github_repository_ruleset.main_checks]
}

resource "github_actions_environment_variable" "this" {
  for_each = var.manage_github ? local.environment_variable_items : {}

  repository    = var.github_repository
  environment   = github_repository_environment.this[each.value.environment].environment
  variable_name = each.value.name
  value         = each.value.value

  depends_on = [github_repository_environment_deployment_policy.main, github_repository_ruleset.main, github_repository_ruleset.main_checks]
}

resource "github_actions_environment_secret" "this" {
  for_each = var.manage_github ? local.environment_secret_items : {}

  repository  = var.github_repository
  environment = github_repository_environment.this[each.value.environment].environment
  secret_name = each.value.name
  value       = each.value.value

  depends_on = [github_repository_environment_deployment_policy.main, github_repository_ruleset.main, github_repository_ruleset.main_checks]
}

# Revue : pull request obligatoire, approbation, revue des propriétaires du code
# (.github/CODEOWNERS). Les administrateurs peuvent fusionner sans approbation, mais
# toujours par une pull request.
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
      require_code_owner_review         = true
      dismiss_stale_reviews_on_push     = true
      required_review_thread_resolution = true
    }
  }
}

# Contrôles exigés, sans aucune exemption (pas même les administrateurs). Chaque
# contrôle doit venir de l'application GitHub Actions : un statut posé à la main
# avec le même nom ne suffit pas.
resource "github_repository_ruleset" "main_checks" {
  count = var.manage_github ? 1 : 0

  name        = "main-required-checks"
  repository  = var.github_repository
  target      = "branch"
  enforcement = "active"

  conditions {
    ref_name {
      include = ["~DEFAULT_BRANCH"]
      exclude = []
    }
  }

  rules {
    required_status_checks {
      strict_required_status_checks_policy = true

      dynamic "required_check" {
        for_each = toset(var.required_status_checks)
        content {
          context        = required_check.value
          integration_id = local.github_actions_app_id
        }
      }
    }
  }
}
