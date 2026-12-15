config {
  call_module_type = "local"
}

plugin "terraform" {
  enabled = true
  preset  = "recommended"
}

plugin "azurerm" {
  enabled = true
  version = "0.33.0"
  source  = "github.com/terraform-linters/tflint-ruleset-azurerm"
}

# L'environnement dev ne contient que des données fictives (CON-003) et doit pouvoir
# être détruit à la fin du hackathon (coût). Les données restent protégées par la
# suppression réversible et les versions. L'état Terraform (bootstrap) garde
# prevent_destroy.
rule "azurerm_resources_missing_prevent_destroy" {
  enabled = false
}
