terraform {
  required_version = ">= 1.8.0, < 2.0.0"

  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "= 5.15.0"
    }

    azapi = {
      source  = "Azure/azapi"
      version = "= 2.14.0"
    }

    random = {
      source  = "hashicorp/random"
      version = "= 3.9.1"
    }

    github = {
      source  = "integrations/github"
      version = "= 6.13.0"
    }
  }

  # Exécuté une seule fois par un administrateur : l'état reste local (ignoré par
  # git). Il peut ensuite être migré dans le compte de stockage qu'il a créé.
  backend "local" {}
}

provider "azurerm" {
  subscription_id                 = var.subscription_id
  tenant_id                       = var.tenant_id
  use_cli                         = true
  resource_provider_registrations = "none"
  storage_use_azuread             = true

  features {
    storage {
      data_plane_available = false
    }
  }
}

provider "azapi" {
  subscription_id = var.subscription_id
  tenant_id       = var.tenant_id
  use_cli         = true
}

# Jeton lu dans GITHUB_TOKEN (par exemple : export GITHUB_TOKEN="$(gh auth token)").
provider "github" {
  owner = var.github_owner
}
