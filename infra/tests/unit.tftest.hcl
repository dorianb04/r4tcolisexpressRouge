# Tests unitaires de l'infrastructure : fournisseurs simulés, aucun accès au cloud.
# Exécution : terraform -chdir=infra test

# Identifiants simulés au format Azure : les validateurs du fournisseur s'exécutent
# aussi sur les valeurs simulées.
mock_provider "azurerm" {
  mock_data "azurerm_client_config" {
    defaults = {
      subscription_id = "00000000-0000-0000-0000-000000000001"
      tenant_id       = "00000000-0000-0000-0000-000000000002"
      object_id       = "00000000-0000-0000-0000-000000000003"
    }
  }

  mock_resource "azurerm_resource_group" {
    defaults = { id = "/subscriptions/00000000-0000-0000-0000-000000000001/resourceGroups/rg-test" }
  }
  mock_resource "azurerm_log_analytics_workspace" {
    defaults = { id = "/subscriptions/00000000-0000-0000-0000-000000000001/resourceGroups/rg-test/providers/Microsoft.OperationalInsights/workspaces/log" }
  }
  mock_resource "azurerm_application_insights" {
    defaults = {
      id                = "/subscriptions/00000000-0000-0000-0000-000000000001/resourceGroups/rg-test/providers/Microsoft.Insights/components/appi"
      connection_string = "InstrumentationKey=00000000-0000-0000-0000-00000000000e;IngestionEndpoint=https://swedencentral-0.in.applicationinsights.azure.com/"
    }
  }
  mock_resource "azurerm_api_management" {
    defaults = {
      id          = "/subscriptions/00000000-0000-0000-0000-000000000001/resourceGroups/rg-test/providers/Microsoft.ApiManagement/service/apim-test"
      gateway_url = "https://apim-test.azure-api.net"
      identity = {
        principal_id = "00000000-0000-0000-0000-00000000000f"
        tenant_id    = "00000000-0000-0000-0000-000000000002"
      }
    }
  }
  mock_resource "azurerm_api_management_logger" {
    defaults = {
      id = "/subscriptions/00000000-0000-0000-0000-000000000001/resourceGroups/rg-test/providers/Microsoft.ApiManagement/service/apim-test/loggers/r4t-application-insights"
    }
  }
  mock_resource "azurerm_storage_account" {
    defaults = {
      id                    = "/subscriptions/00000000-0000-0000-0000-000000000001/resourceGroups/rg-test/providers/Microsoft.Storage/storageAccounts/st"
      primary_blob_endpoint = "https://st.blob.core.windows.net/"
    }
  }
  mock_resource "azurerm_storage_container" {
    defaults = { id = "/subscriptions/00000000-0000-0000-0000-000000000001/resourceGroups/rg-test/providers/Microsoft.Storage/storageAccounts/st/blobServices/default/containers/preuves" }
  }
  mock_resource "azurerm_key_vault" {
    defaults = {
      id        = "/subscriptions/00000000-0000-0000-0000-000000000001/resourceGroups/rg-test/providers/Microsoft.KeyVault/vaults/kv"
      vault_uri = "https://kv.vault.azure.net/"
    }
  }
  mock_resource "azurerm_key_vault_secret" {
    defaults = {
      id             = "https://kv.vault.azure.net/secrets/demo/00000000000000000000000000000001"
      versionless_id = "https://kv.vault.azure.net/secrets/demo"
    }
  }
  mock_resource "azurerm_container_registry" {
    defaults = {
      id           = "/subscriptions/00000000-0000-0000-0000-000000000001/resourceGroups/rg-test/providers/Microsoft.ContainerRegistry/registries/cr"
      login_server = "cr.azurecr.io"
    }
  }
  mock_resource "azurerm_maps_account" {
    defaults = { id = "/subscriptions/00000000-0000-0000-0000-000000000001/resourceGroups/rg-test/providers/Microsoft.Maps/accounts/map" }
  }
  mock_resource "azurerm_cognitive_account" {
    defaults = {
      id       = "/subscriptions/00000000-0000-0000-0000-000000000001/resourceGroups/rg-test/providers/Microsoft.CognitiveServices/accounts/ais"
      endpoint = "https://ais.cognitiveservices.azure.com/"
    }
  }
  mock_resource "azurerm_cognitive_account_project" {
    defaults = {
      id       = "/subscriptions/00000000-0000-0000-0000-000000000001/resourceGroups/rg-test/providers/Microsoft.CognitiveServices/accounts/ais/projects/proj"
      identity = { principal_id = "00000000-0000-0000-0000-000000000006", tenant_id = "00000000-0000-0000-0000-000000000002" }
    }
  }
  mock_resource "azurerm_search_service" {
    defaults = {
      id       = "/subscriptions/00000000-0000-0000-0000-000000000001/resourceGroups/rg-test/providers/Microsoft.Search/searchServices/srch"
      identity = { principal_id = "00000000-0000-0000-0000-000000000007", tenant_id = "00000000-0000-0000-0000-000000000002" }
    }
  }
  mock_resource "azurerm_user_assigned_identity" {
    defaults = {
      id           = "/subscriptions/00000000-0000-0000-0000-000000000001/resourceGroups/rg-test/providers/Microsoft.ManagedIdentity/userAssignedIdentities/id"
      principal_id = "00000000-0000-0000-0000-000000000008"
      client_id    = "00000000-0000-0000-0000-000000000009"
    }
  }
  mock_resource "azurerm_container_app_environment" {
    defaults = {
      id             = "/subscriptions/00000000-0000-0000-0000-000000000001/resourceGroups/rg-test/providers/Microsoft.App/managedEnvironments/cae"
      default_domain = "test.swedencentral.azurecontainerapps.io"
    }
  }
  mock_resource "azurerm_fabric_capacity" {
    defaults = {
      id = "/subscriptions/00000000-0000-0000-0000-000000000001/resourceGroups/rg-test/providers/Microsoft.Fabric/capacities/fctest"
    }
  }
}

mock_provider "azapi" {
  mock_data "azapi_resource" {
    defaults = {
      output = { properties = { state = "Active" } }
    }
  }
}

mock_provider "fabric" {
  mock_data "fabric_capacity" {
    defaults = { id = "00000000-0000-0000-0000-00000000000a" }
  }

  mock_resource "fabric_workspace" {
    defaults = { id = "00000000-0000-0000-0000-00000000000b" }
  }
  mock_resource "fabric_eventhouse" {
    defaults = {
      id         = "00000000-0000-0000-0000-00000000000c"
      properties = { query_service_uri = "https://test.kusto.fabric.microsoft.com" }
    }
  }
  mock_resource "fabric_kql_database" {
    defaults = { id = "00000000-0000-0000-0000-00000000000d" }
  }
  mock_resource "fabric_sql_database" {
    defaults = {
      properties = {
        server_fqdn   = "sql-test.database.fabric.microsoft.com,1433"
        database_name = "existing-parcels"
      }
    }
  }
}

override_resource {
  target = random_id.resource_group_name_suffix
  values = {
    hex = "a1b2"
  }
}

variables {
  subscription_id        = "00000000-0000-0000-0000-000000000001"
  tenant_id              = "00000000-0000-0000-0000-000000000002"
  fabric_capacity_admins = ["00000000-0000-0000-0000-000000000003"]
}

run "workspace_only_admins_still_require_a_live_capacity" {
  command = apply
  variables {
    fabric_skip_capacity_state_validation = true
  }
  assert {
    condition = (
      fabric_workspace.this.skip_capacity_state_validation &&
      length(data.azapi_resource.fabric_capacity_health) == 1 &&
      data.azapi_resource.fabric_capacity_health[0].output.properties.state == "Active"
    )
    error_message = "Replacing the native capacity-list check must retain an authoritative Active check."
  }
}

run "inactive_capacity_blocks_workspace_reads" {
  command = plan
  variables {
    fabric_skip_capacity_state_validation = true
  }
  override_data {
    target = data.azapi_resource.fabric_capacity_health[0]
    values = {
      output = { properties = { state = "Paused" } }
    }
  }
  expect_failures = [data.azapi_resource.fabric_capacity_health]
}

run "parcel_services_are_isolated_behind_the_existing_gateway" {
  command = apply
  variables {
    apim_enabled            = true
    apim_publisher_email    = "platform@example.test"
    api_auth_audience       = "00000000-0000-0000-0000-000000000010"
    parcel_enabled          = true
    parcel_auth_audience    = "00000000-0000-0000-0000-000000000011"
    parcel_portal_client_id = "00000000-0000-0000-0000-000000000012"
    parcel_delay_minutes    = 22
    container_apps_location = "francecentral"
    component_images = {
      tracking = "cr.azurecr.io/r4t-tracking@sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
    }
  }
  assert {
    condition     = length(azurerm_container_app.parcel) == 3 && length(azurerm_api_management.gateway) == 1
    error_message = "The three business backends must not create another APIM or replace the AI backend."
  }
  assert {
    condition = alltrue([
      for key, api in azurerm_api_management_api.parcel :
      api.service_url == "${local.parcel_urls[key]}/${key}" &&
      api.path == key && api.api_management_name == azurerm_api_management.gateway[0].name
    ])
    error_message = "Each bounded API must route once to its own backend through the existing gateway."
  }
  assert {
    condition     = local.web_env.suivi.R4T_BUSINESS_GATEWAY_URL == "https://apim-test.azure-api.net" && local.web_env.suivi.R4T_PARCEL_AUTH_MODE == "entra"
    error_message = "Cloud portals require Entra and cannot expose local profile switching."
  }
  assert {
    condition     = local.parcel_env.R4T_DELAY_MINUTES == "22" && local.parcel_env.R4T_APIM_PRINCIPAL_ID == "00000000-0000-0000-0000-00000000000f"
    error_message = "Threshold and gateway principal must be configured by Terraform."
  }
  assert {
    condition     = azurerm_container_app.parcel["tracking"].template[0].container[0].image == var.component_images.tracking
    error_message = "Terraform must own the immutable release image rather than ignore application drift."
  }
  assert {
    condition     = fabric_workspace_role_assignment.parcel["tracking"].role == "Viewer" && fabric_workspace_role_assignment.parcel["operations"].role == "Viewer"
    error_message = "Business APIs must not inherit workspace Contributor permissions."
  }
  assert {
    condition     = join(" ", azurerm_container_app_job.migrator[0].template[0].container[0].command) == "python -m parcel_core.manage migrate"
    error_message = "Schema creation must be a separate explicit job, not a web startup side effect."
  }
  assert {
    condition = (
      azurerm_container_app_job.migrator[0].location == azurerm_container_app_environment.this.location &&
      azurerm_container_app_job.parcel_retention[0].location == azurerm_container_app_environment.this.location
    )
    error_message = "Parcel jobs must follow the actual Container Apps environment region, not the resource group region."
  }
}

run "temporary_password_identity_preserves_gateway_and_secret_boundaries" {
  command = apply
  variables {
    environment          = "dev"
    parcel_enabled       = true
    parcel_password_auth = true
    apim_enabled         = true
    apim_publisher_email = "platform@example.test"
    api_auth_audience    = "00000000-0000-0000-0000-000000000010"
  }
  assert {
    condition     = length(azurerm_container_app.parcel) == 4 && contains(keys(azurerm_container_app.parcel), "identity")
    error_message = "Password mode needs its own identity service without replacing the three business APIs."
  }
  assert {
    condition     = local.web_env.suivi.R4T_PARCEL_AUTH_MODE == "password" && local.parcel_env.R4T_PARCEL_AUTH_MODE == "password" && !contains(keys(fabric_workspace_role_assignment.parcel), "identity")
    error_message = "The explicit provider must reach the portals and APIs; identity must not inherit workspace data access."
  }
  assert {
    condition     = strcontains(azurerm_api_management_api_policy.parcel["tracking"].xml_content, "send-request") && !strcontains(azurerm_api_management_api_policy.parcel["tracking"].xml_content, "authentication-managed-identity") && strcontains(azurerm_api_management_api_policy.parcel["identity"].xml_content, "context.Request.IpAddress")
    error_message = "Temporary sessions must be introspected, not interpreted as Entra tokens; login is rate limited."
  }
  assert {
    condition     = endswith(azurerm_role_assignment.password_reader["simulator"].scope, "/secrets/parcel-demo-worker") && !contains(keys(local.password_readers), "collector") && azurerm_key_vault.parcel_password[0].name != azurerm_key_vault.this.name
    error_message = "Passwords require an isolated vault and secret-scoped readers; collector must not obtain bootstrap credentials."
  }
  assert {
    condition     = length(azurerm_role_assignment.migrator_proofs) == 0
    error_message = "Normal migrations must not grant the migrator access to private photographs."
  }
}

run "global_seed_temporarily_grants_only_its_managed_identity_proof_access" {
  command = apply
  variables {
    environment              = "dev"
    parcel_enabled           = true
    parcel_password_auth     = true
    parcel_migration_command = "seed-global"
    apim_enabled             = true
    apim_publisher_email     = "platform@example.test"
    api_auth_audience        = "00000000-0000-0000-0000-000000000010"
  }
  assert {
    condition = (
      length(azurerm_role_assignment.migrator_proofs) == 1 &&
      azurerm_role_assignment.migrator_proofs[0].scope == azurerm_storage_container.proofs.id &&
      azurerm_role_assignment.migrator_proofs[0].principal_id == azurerm_user_assigned_identity.parcel["migrator"].principal_id
    )
    error_message = "Only the seed job identity may receive a proof-container-scoped role."
  }
  assert {
    condition     = contains([for value in azurerm_container_app_job.migrator[0].template[0].container[0].env : value.value if value.name == "PROOFS_BLOB_ENDPOINT"], azurerm_storage_account.proofs.primary_blob_endpoint)
    error_message = "The explicit seed job must use the existing private proof storage."
  }
}

run "temporary_password_identity_is_forbidden_in_production" {
  command = plan
  variables {
    environment          = "pro"
    parcel_password_auth = true
  }
  expect_failures = [var.parcel_password_auth]
}

run "governed_ai_gateway_preserves_backend_boundary" {
  command = apply

  variables {
    apim_enabled                    = true
    apim_publisher_email            = "platform@example.test"
    api_auth_audience               = "00000000-0000-0000-0000-000000000010"
    fabric_registry_backend_url     = "https://swedencentral.pbidedicated.windows.net/v1/tenants/registry/BaaSService/"
    fabric_registry_publishable_key = "public-test-routing-key"
  }

  assert {
    condition     = azurerm_api_management_api.ai[0].service_url == "${local.api_backend_url}/ai" && azurerm_api_management_api.ai[0].path == "ai"
    error_message = "The AI prefix must be applied once, without routing the gateway back to itself."
  }
  assert {
    condition     = local.api_url == local.api_backend_url && output.api_gateway_url == "https://apim-test.azure-api.net"
    error_message = "Publishing Nora's AI routes must not reroute the other teams' business/tracking API."
  }
  assert {
    condition = alltrue([
      for expected in [
        { name = "R4T_REQUIRE_APIM", value = "true" },
        { name = "R4T_APIM_PRINCIPAL_ID", value = "00000000-0000-0000-0000-00000000000f" },
        { name = "R4T_OBO_CLIENT_ID", value = "00000000-0000-0000-0000-000000000010" },
        { name = "R4T_FABRIC_PUBLISHABLE_KEY", value = "public-test-routing-key" },
      ] : anytrue([for env in azurerm_container_app.this["api"].template[0].container[0].env : env.name == expected.name && env.value == expected.value])
    ])
    error_message = "ACA must receive the gateway trust anchor and delegated Fabric configuration."
  }
  assert {
    condition     = azurerm_role_assignment.this["apim-metrics-publisher"].scope == azurerm_application_insights.this.id && azurerm_api_management_logger.ai[0].application_insights[0].identity_client_id == "SystemAssigned"
    error_message = "Gateway telemetry must use its identity and a resource-scoped ingestion role."
  }
}

run "rejects_unconfigured_gateway" {
  command = plan

  variables {
    apim_enabled      = true
    api_auth_audience = "00000000-0000-0000-0000-000000000010"
  }

  expect_failures = [azurerm_api_management.gateway]
}

run "gateway_platform_precedes_api_registration" {
  command = plan

  plan_options {
    target = [azurerm_api_management.gateway]
  }

  variables {
    apim_enabled         = true
    apim_publisher_email = "platform@example.test"
    api_auth_audience    = ""
  }

  assert {
    condition     = azurerm_api_management.gateway[0].sku_name == "BasicV2_1"
    error_message = "The gateway platform must be deployable before publishing authenticated APIs."
  }
}

run "rejects_unconfigured_ai_api" {
  command = plan

  variables {
    apim_enabled         = true
    apim_publisher_email = "platform@example.test"
    api_auth_audience    = ""
  }

  expect_failures = [azurerm_api_management_api.ai]
}

run "rejects_inconsistent_gateway_limits" {
  command = plan

  variables {
    apim_enabled                      = true
    apim_publisher_email              = "platform@example.test"
    api_auth_audience                 = "00000000-0000-0000-0000-000000000010"
    apim_requests_per_minute          = 5
    apim_per_user_requests_per_minute = 6
  }

  expect_failures = [azurerm_api_management.gateway]
}

run "naming_follows_caf_and_azure_limits" {
  command = apply

  assert {
    condition     = azurerm_resource_group.this[0].name == "rg-dev-swc-r4t-clxp-a1b2"
    error_message = "The resource group name must keep the existing convention."
  }

  assert {
    condition     = length(azurerm_key_vault.this.name) <= 24 && can(regex("^[a-z0-9]+$", azurerm_key_vault.this.name))
    error_message = "Key Vault names are limited to 24 characters."
  }

  assert {
    condition     = length(azurerm_storage_account.proofs.name) <= 24 && can(regex("^[a-z0-9]+$", azurerm_storage_account.proofs.name))
    error_message = "Storage account names are limited to 24 lowercase alphanumeric characters."
  }

  assert {
    condition     = can(regex("^[a-z0-9]{5,50}$", azurerm_container_registry.this.name))
    error_message = "Container registry names are 5 to 50 lowercase alphanumeric characters."
  }

  assert {
    condition = alltrue([
      for name in concat([for app in azurerm_container_app.this : app.name], [azurerm_container_app_job.collector.name, azurerm_container_app_job.simulator.name]) :
      length(name) <= 32 && can(regex("^[a-z][a-z0-9-]*[a-z0-9]$", name))
    ])
    error_message = "Container Apps names are limited to 32 lowercase characters."
  }

  assert {
    condition     = alltrue([for app in azurerm_container_app.this : alltrue([for key in ["Environment", "ProjectName", "Workload", "Personas"] : contains(keys(app.tags), key)])])
    error_message = "Every application carries the governance tags and its personas."
  }
}

run "one_application_per_persona_group" {
  command = apply

  assert {
    condition     = toset(keys(azurerm_container_app.this)) == toset(["api", "suivi", "tour", "terrain"])
    error_message = "One application per trust boundary: api, suivi, tour, terrain."
  }

  assert {
    condition     = anytrue([for env in azurerm_container_app.this["tour"].template[0].container[0].env : env.name == "R4T_API_URL" && env.value == "https://ca-api-clxp-dev-a1b2.test.swedencentral.azurecontainerapps.io"])
    error_message = "Web applications call the API through its environment URL."
  }

  assert {
    condition     = length([for key in keys(azurerm_role_assignment.this) : key if startswith(key, "web-") && !endswith(key, "-acr-pull")]) == 0
    error_message = "Web applications hold no data-plane role: they only call the API."
  }
}

run "security_baseline_without_keys" {
  command = apply

  assert {
    condition     = azurerm_storage_account.proofs.shared_access_key_enabled == false && azurerm_storage_account.proofs.allow_nested_items_to_be_public == false && azurerm_storage_account.proofs.min_tls_version == "TLS1_2"
    error_message = "Proof storage must be Entra ID only, private, TLS 1.2."
  }

  assert {
    condition     = azurerm_key_vault.this.rbac_authorization_enabled && azurerm_key_vault.this.purge_protection_enabled
    error_message = "Key Vault must use RBAC and purge protection."
  }

  assert {
    condition     = azurerm_container_registry.this.admin_enabled == false && azurerm_container_registry.this.anonymous_pull_enabled == false
    error_message = "The registry must be pulled with managed identities only."
  }

  assert {
    condition     = azurerm_cognitive_account.foundry.local_auth_enabled == false && azurerm_maps_account.this.local_authentication_enabled == false && azurerm_search_service.this[0].local_authentication_enabled == false
    error_message = "Foundry, Maps and AI Search must use Entra ID only."
  }

  assert {
    condition     = azurerm_role_assignment.this["project-foundry-user"].principal_id == azurerm_cognitive_account_project.this.identity[0].principal_id && azurerm_role_assignment.this["project-foundry-user"].scope == azurerm_cognitive_account.foundry.id
    error_message = "The project identity must be authorized on its parent Foundry account to call its models."
  }

  assert {
    condition     = alltrue([for app in azurerm_container_app.this : app.ingress[0].allow_insecure_connections == false])
    error_message = "Every application is served over HTTPS only."
  }

  assert {
    condition     = length(azurerm_user_assigned_identity.workload) == 4
    error_message = "Each technical role (api, web, collector, simulator) has its own managed identity."
  }

}

run "specification_requirements" {
  command = apply

  assert {
    condition     = azurerm_container_app_job.collector.schedule_trigger_config[0].cron_expression == "*/2 * * * *"
    error_message = "FR-010: the incidents API is polled every 2 minutes."
  }

  assert {
    condition     = fabric_kql_database.positions.definition["DatabaseProperties.json"].tokens.RetentionPeriod == "P1D"
    error_message = "NFR-015: truck positions are not kept after the tour."
  }

  assert {
    condition     = anytrue([for env in azurerm_container_app_job.simulator.template[0].container[0].env : env.name == "POSITIONS_SIMULATED" && env.value == "true"])
    error_message = "AC-033: simulated positions are flagged as simulated."
  }

  assert {
    condition     = fabric_workspace_role_assignment.this["simulator"].role == "Contributor"
    error_message = "FR-024: the simulator sends positions to the Eventstream with its managed identity."
  }

  assert {
    condition     = alltrue([for app in azurerm_container_app.this : app.template[0].min_replicas >= 1])
    error_message = "Applications keep one warm replica (no cold start during the demo)."
  }

  assert {
    condition     = fabric_sql_database.this.display_name == "R4TColisExpress"
    error_message = "CON-007: the Fabric SQL database stays the system of record."
  }
}

run "team_access_is_optional" {
  command = apply

  assert {
    condition     = length([for key in keys(azurerm_role_assignment.this) : key if startswith(key, "team-")]) == 0
    error_message = "No team role is assigned without a team group."
  }

  assert {
    condition     = !contains(keys(fabric_workspace_role_assignment.this), "team")
    error_message = "No team workspace role is assigned without a team group."
  }
}

run "team_access_when_group_is_set" {
  command = apply

  variables {
    team_group_object_id = "00000000-0000-0000-0000-000000000004"
  }

  assert {
    condition     = fabric_workspace_role_assignment.this["team"].role == "Admin"
    error_message = "The team group administers the Fabric workspace (README step 2, automated)."
  }

  assert {
    condition     = azurerm_role_assignment.this["team-secrets-officer"].principal_type == "Group"
    error_message = "The team manages the incidents API key through its group."
  }
}

run "adopts_the_existing_environment" {
  command = apply

  variables {
    name_suffix                 = "0f36"
    resource_group_name         = "rg-dev-swc-r4t-clxp-0f36"
    existing_fabric_capacity_id = "00000000-0000-0000-0000-0000000000ff"
    fabric_workspace_admins     = [{ id = "00000000-0000-0000-0000-000000000010", type = "ServicePrincipal" }]
  }

  assert {
    condition     = azurerm_fabric_capacity.this.name == "fcdevswcr4tclxp0f36"
    error_message = "The adopted capacity keeps the name of the original deployment."
  }

  assert {
    condition     = length(random_id.resource_group_name_suffix) == 0 && length(azurerm_resource_group.this) == 0
    error_message = "Adoption neither generates a suffix nor creates a resource group."
  }

  assert {
    condition     = fabric_workspace.this.capacity_id == "00000000-0000-0000-0000-0000000000ff" && length(data.fabric_capacity.this) == 0
    error_message = "The adopted workspace keeps its capacity without a lookup by name."
  }

  assert {
    condition     = fabric_workspace_role_assignment.this["admin-00000000-0000-0000-0000-000000000010"].role == "Admin"
    error_message = "The deployment identity administers the adopted workspace."
  }
}

run "budget_only_with_contacts" {
  command = apply

  variables {
    budget_contact_emails = ["equipe-rouge@example.com"]
  }

  assert {
    condition     = length(azurerm_consumption_budget_resource_group.this) == 1
    error_message = "A budget is created when contacts are provided."
  }
}

run "rejects_invalid_inputs" {
  command = plan

  variables {
    environment                 = "prod"
    fabric_capacity_admins      = []
    name_suffix                 = "XYZ"
    positions_retention_in_days = 30
  }

  expect_failures = [
    var.environment,
    var.fabric_capacity_admins,
    var.name_suffix,
    var.positions_retention_in_days,
  ]
}

run "loading_is_opt_in" {
  command = plan

  assert {
    condition     = length(azurerm_container_app.loading_api) == 0 && length(azurerm_container_app.loading_web) == 0 && length(azurerm_user_assigned_identity.loading) == 0
    error_message = "The workshop must not create resources before explicit opt-in."
  }
}

run "loading_reuses_shared_services_and_keeps_the_api_internal" {
  command = plan
  variables {
    loading_enabled      = true
    parcel_enabled       = true
    parcel_password_auth = true
    apim_enabled         = true
    apim_publisher_email = "platform@example.test"
    api_auth_audience    = "00000000-0000-0000-0000-000000000010"
    component_images = {
      loading-api = "cr.azurecr.io/r4t-loading-api@sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
      loading-web = "cr.azurecr.io/r4t-loading-web@sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
    }
  }
  assert {
    condition     = !azurerm_container_app.loading_api[0].ingress[0].external_enabled && azurerm_container_app.loading_web[0].ingress[0].external_enabled
    error_message = "Only the workshop frontend is public; the API stays inside the existing ACA environment."
  }
  assert {
    condition = (
      [for env in azurerm_container_app.loading_api[0].template[0].container[0].env : env.value if env.name == "R4T_AUTH_MODE"][0] == "password" &&
      [for env in azurerm_container_app.loading_api[0].template[0].container[0].env : env.value if env.name == "R4T_SIMULATION_ORDERS_SOURCE"][0] == "fabric" &&
      [for env in azurerm_container_app.loading_api[0].template[0].container[0].env : env.value if env.name == "R4T_SIMULATION_LOCAL_PROFILE_SWITCHER"][0] == "0"
    )
    error_message = "Cloud must use shared password sessions and Fabric, never local profiles or generated fallback data."
  }
  assert {
    condition     = azurerm_container_app.loading_api[0].template[0].container[0].readiness_probe[0].path == "/readyz" && azurerm_role_assignment.loading_maps[0].role_definition_name == "Azure Maps Data Reader"
    error_message = "The API must check SQL readiness and use a read-only Maps role."
  }
  assert {
    condition     = strcontains(local.loading_sql_url, urlencode("Server=tcp:sql-test.database.fabric.microsoft.com,1433;Database=existing-parcels;"))
    error_message = "The provider already returns the SQL port; the connection must not append it again."
  }
}

run "loading_rejects_missing_shared_authentication" {
  command = plan
  variables {
    loading_enabled = true
    component_images = {
      loading-api = "cr.azurecr.io/r4t-loading-api@sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
      loading-web = "cr.azurecr.io/r4t-loading-web@sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
    }
  }
  expect_failures = [var.loading_enabled]
}

run "loading_rejects_a_mutable_api_image" {
  command = plan
  variables {
    loading_enabled      = true
    parcel_enabled       = true
    parcel_password_auth = true
    apim_enabled         = true
    apim_publisher_email = "platform@example.test"
    api_auth_audience    = "00000000-0000-0000-0000-000000000010"
    component_images = {
      loading-api = "cr.azurecr.io/r4t-loading-api:latest"
      loading-web = "cr.azurecr.io/r4t-loading-web:latest"
    }
  }
  expect_failures = [azurerm_container_app.loading_api[0]]
}

run "loading_rejects_a_mutable_web_image" {
  command = plan
  variables {
    loading_enabled      = true
    parcel_enabled       = true
    parcel_password_auth = true
    apim_enabled         = true
    apim_publisher_email = "platform@example.test"
    api_auth_audience    = "00000000-0000-0000-0000-000000000010"
    component_images = {
      loading-api = "cr.azurecr.io/r4t-loading-api@sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
      loading-web = "cr.azurecr.io/r4t-loading-web:latest"
    }
  }
  expect_failures = [azurerm_container_app.loading_web[0]]
}
