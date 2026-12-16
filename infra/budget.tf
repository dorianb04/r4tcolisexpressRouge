# Optimisation des coûts : alerte budgétaire sur le groupe de ressources.
# La capacité Fabric se suspend en dehors des heures de travail
# (workflow « Fabric capacity »).

resource "azurerm_consumption_budget_resource_group" "this" {
  count = length(var.budget_contact_emails) > 0 ? 1 : 0

  name              = format("budget-%s", local.resource_suffix_kebabcase)
  resource_group_id = local.resource_group_id
  amount            = var.budget_amount
  time_grain        = "Monthly"

  time_period {
    start_date = var.budget_start_date
  }

  # Un événement de 24 heures : une alerte dès la moitié du budget dépensée.
  notification {
    enabled        = true
    operator       = "GreaterThan"
    threshold      = 50
    threshold_type = "Actual"
    contact_emails = var.budget_contact_emails
  }

  notification {
    enabled        = true
    operator       = "GreaterThan"
    threshold      = 80
    threshold_type = "Forecasted"
    contact_emails = var.budget_contact_emails
  }

  notification {
    enabled        = true
    operator       = "GreaterThan"
    threshold      = 100
    threshold_type = "Actual"
    contact_emails = var.budget_contact_emails
  }
}
