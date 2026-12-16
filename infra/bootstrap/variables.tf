variable "subscription_id" {
  description = "The Azure subscription that hosts the state and the workload"
  type        = string
  nullable    = false

  validation {
    condition     = can(regex("^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$", var.subscription_id))
    error_message = "The subscription_id must be a valid Azure subscription UUID."
  }
}

variable "tenant_id" {
  description = "The Microsoft Entra tenant of the hackathon"
  type        = string
  nullable    = false

  validation {
    condition     = can(regex("^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$", var.tenant_id))
    error_message = "The tenant_id must be a valid Microsoft Entra tenant UUID."
  }
}

variable "location" {
  description = "Azure location of the state and of the CI/CD identities"
  type        = string
  default     = "swedencentral"
}

variable "region" {
  description = "Region abbreviation used in names"
  type        = string
  default     = "swc"
}

variable "domain" {
  description = "Domain used in names"
  type        = string
  default     = "r4t"
}

variable "workload" {
  description = "Workload used in names"
  type        = string
  default     = "clxp"
}

variable "github_owner" {
  description = "GitHub owner (user or organization) of the repository"
  type        = string
  default     = "dorianb04"
}

variable "github_repository" {
  description = "GitHub repository name"
  type        = string
  default     = "r4tcolisexpressRouge"
}

variable "manage_github" {
  description = "Create the GitHub environments, variables and the main branch ruleset"
  type        = bool
  default     = true
}

variable "cicd_resource_group_name" {
  description = "Existing resource group for the Terraform state and the CI/CD identities; leave empty (recommended) to create a dedicated rg-cicd-* group where the CI/CD identities hold no role. Never use a workload resource group."
  type        = string
  default     = ""
}

variable "register_resource_providers" {
  description = "Register the resource providers used by infra/ (requires subscription-level rights)"
  type        = bool
  default     = true
}

variable "environments" {
  description = <<-EOT
    Deployment environments. To adopt an environment created by the original template,
    set resource_group_name and name_suffix (rg-dev-swc-r4t-clxp-<suffix>) and the IDs
    of the existing Fabric workspace and SQL database: they are imported, not recreated.
  EOT
  type = map(object({
    resource_group_name                   = optional(string, "")
    name_suffix                           = optional(string, "")
    existing_fabric_capacity_id           = optional(string, "")
    existing_fabric_workspace_id          = optional(string, "")
    existing_fabric_sql_database_id       = optional(string, "")
    fabric_skip_capacity_state_validation = optional(bool, false)
    api_auth_audience                     = optional(string, "")
    apim_enabled                          = optional(bool, false)
    apim_publisher_email                  = optional(string, "")
    fabric_registry_backend_url           = optional(string, "")
    fabric_registry_publishable_key       = optional(string, "")
    parcel_enabled                        = optional(bool, false)
    parcel_password_auth                  = optional(bool, false)
    parcel_password_mirroring_excluded    = optional(bool, false)
    parcel_auth_audience                  = optional(string, "")
    parcel_portal_client_id               = optional(string, "")
    parcel_delay_minutes                  = optional(number, 15)
    parcel_eventhub_namespace             = optional(string, "")
    parcel_eventhub_name                  = optional(string, "")
    fabric_capacity_name                  = optional(string, "")
    events_api_url                        = optional(string, "")
  }))
  default = {
    dev = {}
  }

  validation {
    condition     = alltrue([for name in keys(var.environments) : contains(["dev", "stg", "pro"], name)])
    error_message = "Environment names must be dev, stg or pro."
  }

  validation {
    condition     = alltrue([for name, config in var.environments : !config.parcel_password_auth || name == "dev"])
    error_message = "Temporary parcel password authentication is restricted to dev."
  }

  validation {
    condition     = alltrue([for env in values(var.environments) : (env.name_suffix == "") == (env.resource_group_name == "")])
    error_message = "Adopting an environment requires both resource_group_name and name_suffix."
  }
}

variable "pull_request_environment" {
  description = "Environment planned on every pull request (read-only plan identity)"
  type        = string
  default     = "dev"
}

variable "fabric_capacity_admin_upns" {
  description = "People administering the Fabric capacity (user principal names); the deployment identity is added automatically"
  type        = list(string)
  default     = []
}

variable "team_group_object_id" {
  description = "Object ID of the team's Microsoft Entra group, passed to infra/ (Fabric workspace Admin, data-plane roles); published as a GitHub secret; leave empty to skip"
  type        = string
  default     = ""
}

variable "budget_contact_emails" {
  description = "Recipients of the budget alerts of every environment, published as the GitHub secret BUDGET_CONTACT_EMAILS (personal data: never a variable); leave empty to skip the budget"
  type        = list(string)
  default     = []
}

variable "state_contributor_object_ids" {
  description = "People or groups allowed to run Terraform locally against the remote state"
  type        = list(string)
  default     = []
}

variable "required_status_checks" {
  description = "CI jobs that must pass before merging into main"
  type        = list(string)
  default     = ["terraform-static", "iac-security", "app-tests"]
}

variable "required_approving_review_count" {
  description = "Human approvals required on every pull request (FAB-007)"
  type        = number
  default     = 1
}
