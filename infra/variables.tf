# --- Cible et authentification ------------------------------------------------

variable "subscription_id" {
  description = "The Azure subscription ID to deploy to"
  type        = string
  nullable    = false

  validation {
    condition     = can(regex("^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$", var.subscription_id))
    error_message = "The subscription_id must be a valid Azure subscription UUID."
  }
}

variable "tenant_id" {
  description = "The Microsoft Entra tenant ID, set explicitly so the deployment never relies on the tenant of the signed-in account"
  type        = string
  nullable    = false

  validation {
    condition     = can(regex("^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$", var.tenant_id))
    error_message = "The tenant_id must be a valid Microsoft Entra tenant UUID."
  }
}

variable "api_auth_audience" {
  description = "Audience of the team's Entra API registration; empty keeps the API unconfigured and not ready"
  type        = string
  nullable    = false
  default     = ""

  validation {
    condition     = var.api_auth_audience == "" || can(regex("^(api://)?[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$", var.api_auth_audience))
    error_message = "The API audience must be its Entra client UUID or api://<UUID>, or empty before configuration."
  }
}

variable "use_oidc" {
  description = "Authenticate with GitHub Actions OIDC (true in CI) instead of the Azure CLI (local runs)"
  type        = bool
  default     = false
}

variable "apim_enabled" {
  description = "Deploy the approved Basic v2 gateway; publishing the AI API additionally requires its Entra registration"
  type        = bool
  default     = false
}

variable "apim_publisher_email" {
  description = "Team publisher contact for APIM, supplied by environment configuration"
  type        = string
  nullable    = false
  default     = ""
}

variable "fabric_registry_backend_url" {
  description = "Exact dedicated registry AppBackend HTTPS URL, not its static hosting or parcel SQL endpoint"
  type        = string
  default     = ""

  validation {
    condition     = var.fabric_registry_backend_url == "" || can(regex("^https://[^/]+\\.pbidedicated\\.windows\\.net/", var.fabric_registry_backend_url))
    error_message = "Use the dedicated registry AppBackend URL from Fabric deployment metadata."
  }
}

variable "fabric_registry_publishable_key" {
  description = "Public SDK routing key from the registry deployment, not an authorization credential"
  type        = string
  default     = ""
}

variable "apim_requests_per_minute" {
  description = "Shared AI ingress limit; keep consistent with the downstream Decision quota"
  type        = number
  default     = 10

  validation {
    condition     = var.apim_requests_per_minute >= 1 && var.apim_requests_per_minute == floor(var.apim_requests_per_minute)
    error_message = "The shared request limit must be a positive integer."
  }
}

variable "apim_per_user_requests_per_minute" {
  description = "Per-actor ingress limit, in addition to the shared AI request limit"
  type        = number
  default     = 5

  validation {
    condition     = var.apim_per_user_requests_per_minute >= 1 && var.apim_per_user_requests_per_minute == floor(var.apim_per_user_requests_per_minute)
    error_message = "The per-user limit must be a positive integer."
  }
}

# --- Nommage (CAF) --------------------------------------------------------------

variable "domain" {
  description = "Azure deployment domain"
  type        = string
  default     = "r4t"
}

variable "workload" {
  description = "Azure deployment workload"
  type        = string
  default     = "clxp"
}

variable "environment" {
  description = "The environment deployed"
  type        = string
  default     = "dev"

  validation {
    condition     = contains(["dev", "stg", "pro"], var.environment)
    error_message = "The environment must be exactly dev, stg or pro."
  }
}

variable "location" {
  description = "Azure deployment location"
  type        = string
  default     = "swedencentral"
}

variable "region" {
  description = "Azure deployment region abbreviation used in resource names"
  type        = string
  default     = "swc"
}

variable "tags" {
  description = "The custom tags for all resources"
  type        = map(string)
  default     = {}
}

variable "resource_group_name" {
  description = "An existing resource group to reuse (created by infra/bootstrap); leave empty to create a new group"
  type        = string
  default     = ""
}

variable "name_suffix" {
  description = "Existing 4-character hex suffix to adopt resources deployed by the original template (rg-dev-swc-r4t-clxp-<suffix>); leave empty to generate one"
  type        = string
  default     = ""

  validation {
    condition     = var.name_suffix == "" || can(regex("^[0-9a-f]{4}$", var.name_suffix))
    error_message = "The name_suffix must be empty or 4 lowercase hexadecimal characters."
  }
}

# --- Adoption de l'environnement existant ----------------------------------------
# L'environnement du hackathon a été créé par le Terraform d'origine (état local).
# Ces identifiants déclenchent l'import des éléments Fabric au lieu de leur création :
# les données chargées depuis le bacpac sont conservées.

variable "existing_fabric_workspace_id" {
  description = "ID of an existing Fabric workspace to import; leave empty to create it"
  type        = string
  default     = ""
}

variable "existing_fabric_sql_database_id" {
  description = "ID of an existing Fabric SQL database to import (requires existing_fabric_workspace_id); leave empty to create it"
  type        = string
  default     = ""
}

variable "import_existing_fabric_capacity" {
  description = "Import the Fabric capacity named after the suffix instead of creating it"
  type        = bool
  default     = false
}

variable "import_existing_ai_resources" {
  description = "Import the Foundry account, its model deployments and AI Search already created by hand under the CAF names"
  type        = bool
  default     = false
}

variable "existing_fabric_capacity_id" {
  description = "Fabric ID (GUID) of the adopted capacity; avoids the lookup by name, which only works for capacity administrators"
  type        = string
  default     = ""
}

variable "fabric_skip_capacity_state_validation" {
  description = "Skip the capacity state check when the caller is not a capacity administrator (local read-only plans only: a suspended capacity could then drop Fabric items from the state)"
  type        = bool
  default     = false
}

# --- Accès de l'équipe ----------------------------------------------------------

variable "team_group_object_id" {
  description = "Object ID of the team's Microsoft Entra group: Fabric workspace Admin and data-plane roles for the hackathon tooling; leave empty to skip"
  type        = string
  default     = ""
}

# --- Microsoft Fabric -----------------------------------------------------------

variable "fabric_sku" {
  description = "Fabric capacity SKU"
  type        = string
  default     = "F4"

  validation {
    condition     = can(regex("^F(2|4|8|16|32|64|128|256|512|1024|2048)$", var.fabric_sku))
    error_message = "The fabric_sku must be a valid Fabric F SKU (F2 to F2048)."
  }
}

variable "fabric_capacity_admins" {
  description = "Fabric capacity administrators: user principal names for people, object IDs for service principals (the deployment identity must be listed)"
  type        = list(string)
  nullable    = false

  validation {
    condition     = length(var.fabric_capacity_admins) > 0
    error_message = "At least one Fabric capacity administrator is required."
  }
}

variable "fabric_workspace_name" {
  description = "Display name of the Fabric workspace and SQL database"
  type        = string
  default     = "R4TColisExpress"
}

variable "fabric_map_enabled" {
  description = "Create the Fabric Maps item of the control tower (enables the provider preview mode)"
  type        = bool
  default     = true
}

variable "fabric_workspace_admins" {
  description = "Principals added as workspace Admin besides its creator (for an adopted workspace, include the deployment identity)"
  type = list(object({
    id   = string
    type = string
  }))
  default = []

  validation {
    condition     = alltrue([for admin in var.fabric_workspace_admins : contains(["User", "Group", "ServicePrincipal"], admin.type)])
    error_message = "Each workspace admin type must be User, Group or ServicePrincipal."
  }
}

# --- Application (Container Apps) -----------------------------------------------

variable "app_port" {
  description = "Port the application container listens on"
  type        = number
  default     = 8080
}

variable "app_min_replicas" {
  description = "Minimum replicas of the web application (1 avoids cold starts during the demo)"
  type        = number
  default     = 1
}

variable "app_max_replicas" {
  description = "Maximum replicas of the web application"
  type        = number
  default     = 3
}

# Interface déjà transmise par la CI/CD pour le simulateur de chargement
# (docs/simulateur-chargement.md) ; son application Container Apps n'est pas encore
# câblée dans infra/, d'où l'exception TFLint ciblée.
# tflint-ignore: terraform_unused_declarations
variable "simulation_api_client_id" {
  description = "Entra application ID of the simulation API (v2 tokens, delegated Simulation.Access scope, Simulation.Supervisor role); empty refuses application startup"
  type        = string
  default     = ""

  validation {
    condition     = var.simulation_api_client_id == "" || can(regex("^[0-9a-fA-F-]{36}$", var.simulation_api_client_id))
    error_message = "The API client ID must be an Entra application UUID."
  }
}

# tflint-ignore: terraform_unused_declarations
variable "simulation_spa_client_id" {
  description = "Entra public SPA application ID with the terrain HTTPS origin as redirect URI; no client secret"
  type        = string
  default     = ""

  validation {
    condition     = var.simulation_spa_client_id == "" || can(regex("^[0-9a-fA-F-]{36}$", var.simulation_spa_client_id))
    error_message = "The SPA client ID must be an Entra application UUID."
  }
}

variable "placeholder_app_image" {
  description = "Image used until the pipeline deploys the first application image (must listen on app_port)"
  type        = string
  default     = "mcr.microsoft.com/dotnet/samples:aspnetapp"
}

variable "placeholder_job_image" {
  description = "Image used for jobs until the pipeline deploys the first application image"
  type        = string
  default     = "mcr.microsoft.com/k8se/quickstart-jobs:latest"
}

variable "events_api_url" {
  description = "Base URL of the hackathon incidents API (GET /events), communicated on day one"
  type        = string
  default     = ""
}

variable "events_api_key_secret_name" {
  description = "Name of the Key Vault secret holding the incidents API key (x-functions-key)"
  type        = string
  default     = "events-api-key"
}

variable "collector_cron_expression" {
  description = "Schedule of the incidents collector (FR-010: every 2 minutes)"
  type        = string
  default     = "*/2 * * * *"
}

# --- Données et télémétrie ------------------------------------------------------

variable "storage_replication_type" {
  description = "Replication of the proof storage account (LRS for dev, ZRS or GZRS for production)"
  type        = string
  default     = "LRS"
}

variable "key_vault_purge_protection_enabled" {
  description = "Enable Key Vault purge protection (cannot be disabled once enabled)"
  type        = bool
  default     = true
}

variable "positions_retention_in_days" {
  description = "Retention of truck positions in the Eventhouse (NFR-015: positions are not kept after the tour)"
  type        = number
  default     = 1

  validation {
    condition     = var.positions_retention_in_days >= 1 && var.positions_retention_in_days <= 7
    error_message = "NFR-015: positions are kept between 1 and 7 days."
  }
}

variable "log_retention_in_days" {
  description = "Log Analytics retention"
  type        = number
  default     = 30
}

variable "log_daily_quota_gb" {
  description = "Log Analytics daily ingestion cap in GB (-1 for unlimited)"
  type        = number
  default     = 2
}

# --- IA (Foundry, AI Search, Maps) ----------------------------------------------

variable "ai_location" {
  description = "Location of the Foundry resource; empty means the deployment location"
  type        = string
  default     = ""
}

variable "model_deployments" {
  description = "Model deployments in the Foundry resource, keyed by deployment name"
  type = map(object({
    model_name    = string
    model_version = optional(string)
    model_format  = string
    sku_name      = optional(string, "GlobalStandard")
    capacity      = optional(number, 10)
  }))
  default = {}
}

variable "ai_search_enabled" {
  description = "Deploy Azure AI Search for Foundry IQ knowledge bases"
  type        = bool
  default     = true
}

variable "maps_location" {
  description = "Location of the Azure Maps account used for routing and ETAs (Azure Maps is a geographic service; westeurope no longer accepts new accounts)"
  type        = string
  default     = "northeurope"
}

variable "container_apps_location" {
  description = "Location of the Container Apps environment and jobs; empty means the deployment location (swedencentral was out of capacity on 2026-12-15)"
  type        = string
  default     = ""
}

# --- Coûts ----------------------------------------------------------------------

variable "budget_amount" {
  description = "Monthly budget of the resource group, in the billing currency (sized for a 24-hour event: alerts at 50 % actual, 80 % forecasted, 100 % actual)"
  type        = number
  default     = 100
}

variable "budget_contact_emails" {
  description = "Recipients of budget alerts (GitHub secret BUDGET_CONTACT_EMAILS, personal data); leave empty to skip the budget"
  type        = list(string)
  default     = []
}

variable "budget_start_date" {
  description = "First day of the first budget month (RFC 3339)"
  type        = string
  default     = "2026-12-01T00:00:00Z"
}

variable "existing_role_assignment_ids" {
  description = "Role assignments created outside Terraform, keyed like local.role_assignments, imported instead of recreated"
  type        = map(string)
  default     = {}
}
