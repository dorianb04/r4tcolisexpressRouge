resource "azurerm_api_management" "gateway" {
  count = var.apim_enabled ? 1 : 0

  name                = local.names.api_management
  resource_group_name = local.resource_group_name
  location            = local.resource_group_location
  publisher_name      = "R4T Colis Express"
  publisher_email     = var.apim_publisher_email
  sku_name            = "BasicV2_1"
  tags                = local.tags

  identity {
    type = "SystemAssigned"
  }

  lifecycle {
    precondition {
      condition     = var.apim_per_user_requests_per_minute <= var.apim_requests_per_minute
      error_message = "The per-user limit must not exceed the shared AI request limit."
    }
    precondition {
      condition     = can(regex("^[^@\\s]+@[^@\\s]+\\.[^@\\s]+$", var.apim_publisher_email))
      error_message = "APIM requires the team's publisher email, supplied outside the public tfvars."
    }
  }
}

resource "azurerm_api_management_api" "ai" {
  count = var.apim_enabled ? 1 : 0

  name                  = "r4t-ai"
  api_management_name   = azurerm_api_management.gateway[0].name
  resource_group_name   = local.resource_group_name
  revision              = "1"
  display_name          = "R4T governed AI"
  path                  = "ai"
  protocols             = ["https"]
  service_url           = "${local.api_backend_url}/ai"
  subscription_required = false

  import {
    content_format = "openapi+json"
    content_value  = file("${path.module}/api/ai.openapi.json")
  }

  lifecycle {
    precondition {
      condition     = can(regex("^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$", var.api_auth_audience))
      error_message = "Publishing the AI API requires its registration client UUID and v2 access tokens, not an ARM/Graph audience."
    }
  }
}

resource "azurerm_api_management_api_policy" "ai" {
  count = var.apim_enabled ? 1 : 0

  api_name            = azurerm_api_management_api.ai[0].name
  api_management_name = azurerm_api_management.gateway[0].name
  resource_group_name = local.resource_group_name
  xml_content = templatefile("${path.module}/api/ai-policy.xml.tftpl", {
    tenant_id           = var.tenant_id
    audience            = var.api_auth_audience
    global_call_limit   = var.apim_requests_per_minute
    per_user_call_limit = var.apim_per_user_requests_per_minute
  })
}

resource "azurerm_api_management_logger" "ai" {
  count = var.apim_enabled ? 1 : 0

  name                = "r4t-application-insights"
  api_management_name = azurerm_api_management.gateway[0].name
  resource_group_name = local.resource_group_name
  resource_id         = azurerm_application_insights.this.id

  application_insights {
    connection_string  = azurerm_application_insights.this.connection_string
    identity_client_id = "SystemAssigned"
  }

  depends_on = [azurerm_role_assignment.this]
}

resource "azurerm_api_management_api_diagnostic" "ai" {
  count = var.apim_enabled ? 1 : 0

  identifier               = "applicationinsights"
  resource_group_name      = local.resource_group_name
  api_management_name      = azurerm_api_management.gateway[0].name
  api_name                 = azurerm_api_management_api.ai[0].name
  api_management_logger_id = azurerm_api_management_logger.ai[0].id

  always_log_errors         = true
  log_client_ip             = false
  sampling_percentage       = 20
  verbosity                 = "error"
  operation_name_format     = "Name"
  http_correlation_protocol = "W3C"

  frontend_request {
    body_bytes     = 0
    headers_to_log = []
  }
  frontend_response {
    body_bytes     = 0
    headers_to_log = []
  }
  backend_request {
    body_bytes     = 0
    headers_to_log = []
  }
  backend_response {
    body_bytes     = 0
    headers_to_log = []
  }
}
