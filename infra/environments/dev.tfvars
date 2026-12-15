# Paramètres non sensibles de l'environnement dev, versionnés et relus en PR.
# Les valeurs propres au tenant (souscription, tenant, administrateurs Fabric,
# groupe de l'équipe, groupe de ressources) arrivent par les variables GitHub
# posées par infra/bootstrap (TF_VAR_*), jamais dans ce fichier : le dépôt est public.

environment = "dev"
location    = "swedencentral"
region      = "swc"

fabric_sku            = "F4"
fabric_workspace_name = "R4TColisExpress"

app_min_replicas = 1
app_max_replicas = 3

storage_replication_type           = "LRS"
key_vault_purge_protection_enabled = true
log_retention_in_days              = 30
log_daily_quota_gb                 = 2

ai_search_enabled = true

# Modèles à déployer dans Foundry. Nom, version, format et quota sont à confirmer
# pendant la première heure (catalogue Foundry de la région) avant de décommenter.
model_deployments = {
  # "llm" = {
  #   model_name    = "gpt-4.1-mini"
  #   model_version = "2025-04-14"
  #   model_format  = "OpenAI"
  #   sku_name      = "GlobalStandard"
  #   capacity      = 50
  # }
  # "decision" = {
  #   model_name    = "Microsoft-Decision-1.1"
  #   model_version = "<à confirmer>"
  #   model_format  = "<à confirmer>"
  #   sku_name      = "GlobalStandard"
  #   capacity      = 1
  # }
}

budget_amount = 300
