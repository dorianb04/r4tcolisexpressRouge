# Temps réel dans Fabric (FR-024, FR-025, FR-028) : toute la donnée reste dans Fabric.
#   simulateur ──(Entra ID)──▶ Eventstream « positions » ──▶ Eventhouse, table Positions
#   ▲ point de terminaison personnalisé          la carte Fabric et l'API lisent la table
# Aucune clé : le simulateur écrit avec son identité managée, membre de l'espace de travail.

resource "fabric_eventhouse" "this" {
  display_name = "r4t-temps-reel"
  description  = "Positions des camions et données temps réel de la tour de contrôle"
  workspace_id = fabric_workspace.this.id
}

resource "fabric_kql_database" "positions" {
  display_name = "r4t-positions"
  description  = "Positions des camions pendant les tournées, conservées un jour (NFR-015)"
  workspace_id = fabric_workspace.this.id
  format       = "Default"

  definition = {
    "DatabaseProperties.json" = {
      source = "${path.module}/fabric/DatabaseProperties.json.tmpl"
      tokens = {
        EventhouseId    = fabric_eventhouse.this.id
        RetentionPeriod = format("P%dD", var.positions_retention_in_days)
      }
    }
    "DatabaseSchema.kql" = {
      source          = "${path.module}/fabric/DatabaseSchema.kql"
      processing_mode = "None"
    }
  }
}

resource "fabric_eventstream" "positions" {
  display_name = "r4t-positions"
  description  = "Point d'entrée des positions des camions (simulées pendant le hackathon)"
  workspace_id = fabric_workspace.this.id
  format       = "Default"
  # The adopted graph already matches; replacing generated node IDs would break producers.
  definition_update_enabled = false

  definition = {
    "eventstream.json" = {
      source = "${path.module}/fabric/eventstream.json.tmpl"
      tokens = {
        WorkspaceId     = fabric_workspace.this.id
        KqlDatabaseId   = fabric_kql_database.positions.id
        KqlDatabaseName = fabric_kql_database.positions.display_name
      }
    }
  }
}

# Carte de la tour de contrôle (FR-025) : élément Fabric Maps qui lit l'Eventhouse
# en KQL (fonction DernieresPositions). Les couches se configurent dans le portail
# Fabric ; Terraform ne gère que l'élément, sans définition, donc sans dérive.
# Azure Maps reste dédié au calcul (itinéraires en mode camion, DEC-013).
resource "fabric_map" "control_tower" {
  count = var.fabric_map_enabled ? 1 : 0

  display_name              = "r4t-tour-de-controle"
  description               = "Camions, tournées, colis à risque et zones d'imprévus en temps réel"
  workspace_id              = fabric_workspace.this.id
  definition_update_enabled = false
}
