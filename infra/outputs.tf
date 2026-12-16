output "resource_group_id" {
  description = "The ID of the created or reused resource group"
  value       = local.resource_group_id
}

output "resource_group_name" {
  description = "The name of the created or reused resource group"
  value       = local.resource_group_name
}

output "resource_group_location" {
  description = "The location of the created or reused resource group"
  value       = local.resource_group_location
}

output "fabric_capacity_name" {
  description = "The name of the Fabric capacity (suspend it when unused)"
  value       = azurerm_fabric_capacity.this.name
}

output "fabric_workspace_id" {
  description = "The ID of the R4TColisExpress Fabric workspace"
  value       = fabric_workspace.this.id
}

output "fabric_sql_database_id" {
  description = "The ID of the R4TColisExpress Fabric SQL database"
  value       = fabric_sql_database.this.id
}

output "fabric_sql_database_name" {
  description = "The database name to use when connecting to Fabric SQL"
  value       = fabric_sql_database.this.properties.database_name
}

output "fabric_sql_server_fqdn" {
  description = "The Fabric SQL server fully qualified domain name"
  value       = fabric_sql_database.this.properties.server_fqdn
}

output "container_registry_name" {
  description = "The container registry the pipeline pushes the application image to"
  value       = azurerm_container_registry.this.name
}

output "container_registry_login_server" {
  description = "The login server of the container registry"
  value       = azurerm_container_registry.this.login_server
}

output "container_apps" {
  description = "Container apps keyed by persona application (matches src/<key>/Dockerfile)"
  value = merge({ for key, app in azurerm_container_app.this : key => app.name },
  { for key, app in azurerm_container_app.parcel : key => app.name })
}

output "container_app_jobs" {
  description = "Container app jobs keyed by role (matches src/<key>/Dockerfile)"
  value = merge({
    collector = azurerm_container_app_job.collector.name
    simulator = azurerm_container_app_job.simulator.name
    }, var.parcel_enabled ? {
    migrator  = azurerm_container_app_job.migrator[0].name
    retention = azurerm_container_app_job.parcel_retention[0].name
  } : {})
}

output "app_urls" {
  description = "Public URLs of the persona applications"
  value = merge({ for key, app in azurerm_container_app.this : key => format("https://%s", app.ingress[0].fqdn) },
  var.parcel_enabled ? local.parcel_urls : {})
}

output "eventhouse_query_uri" {
  description = "Query URI of the Eventhouse (KQL) holding the truck positions"
  value       = fabric_eventhouse.this.properties.query_service_uri
}

output "eventstream_id" {
  description = "ID of the positions Eventstream (custom endpoint, Entra ID)"
  value       = fabric_eventstream.positions.id
}

output "key_vault_name" {
  description = "The Key Vault holding the incidents API key"
  value       = azurerm_key_vault.this.name
}

output "events_api_key_secret_name" {
  description = "The Key Vault secret name of the incidents API key"
  value       = var.events_api_key_secret_name
}

output "foundry_project_endpoint" {
  description = "The Foundry project endpoint used by the agents"
  value       = local.app_env.api.FOUNDRY_PROJECT_ENDPOINT
}

output "api_gateway_url" {
  description = "Shared APIM base URL; /ai plus optional parcel business APIs"
  value       = var.apim_enabled ? azurerm_api_management.gateway[0].gateway_url : null
}

output "api_backend_url" {
  description = "Backend URL; governed AI routes require APIM identity when the gateway is enabled"
  value       = local.api_backend_url
}

output "apim_principal_id" {
  description = "System-assigned APIM identity accepted by the governed API"
  value       = var.apim_enabled ? azurerm_api_management.gateway[0].identity[0].principal_id : null
}
