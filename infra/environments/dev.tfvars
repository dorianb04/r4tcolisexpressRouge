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

# Déploiements présents dans Foundry en Sweden Central (15/12/2026).
# GPT-6 Luna conservé après confirmation de l'équipe lors du bootstrap IA.
model_deployments = {
  "llm" = {
    model_name    = "gpt-6-luna"
    model_version = "2026-09-22"
    model_format  = "OpenAI"
    sku_name      = "GlobalStandard"
    capacity      = 50
  }
  "decision" = {
    model_name    = "Microsoft-Decision-1.1"
    model_version = "1"
    model_format  = "Microsoft"
    sku_name      = "GlobalStandard"
    capacity      = 10
  }
  "embeddings" = {
    model_name    = "text-embedding-3-small"
    model_version = "1"
    model_format  = "OpenAI"
    sku_name      = "GlobalStandard"
    capacity      = 10
  }
}

budget_amount = 300
