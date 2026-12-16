terraform {
  required_version = ">= 1.9.0, < 2.0.0"

  required_providers {
    azapi = {
      source  = "Azure/azapi"
      version = "= 2.14.0"
    }

    azurerm = {
      source  = "hashicorp/azurerm"
      version = "= 5.15.0"
    }

    random = {
      source  = "hashicorp/random"
      version = "= 3.9.1"
    }

    time = {
      source  = "hashicorp/time"
      version = "= 0.13.1"
    }

    fabric = {
      source  = "microsoft/fabric"
      version = "= 1.15.1"
    }
  }

  # Configuration partielle : compte de stockage, conteneur et clé sont fournis
  # à `terraform init -backend-config=...` (voir docs/deploiement.md).
  backend "azurerm" {}
}

provider "azurerm" {
  subscription_id                 = var.subscription_id
  tenant_id                       = var.tenant_id
  use_oidc                        = var.use_oidc
  use_cli                         = !var.use_oidc
  resource_provider_registrations = "none"
  storage_use_azuread             = true

  features {
    key_vault {
      purge_soft_delete_on_destroy = false
    }

    resource_group {
      prevent_deletion_if_contains_resources = true
    }

    storage {
      data_plane_available = false
    }
  }
}

provider "fabric" {
  tenant_id = var.tenant_id
  use_oidc  = var.use_oidc
  use_cli   = !var.use_oidc
  # Fabric Maps est une ressource en préversion du fournisseur.
  preview = var.fabric_map_enabled
}
