# Déploiement — infrastructure as code et CI/CD

> Version 0.1 du 15/12/2026. Responsable : Dorian (voir `docs/raci.md`, activités 2.2 à 2.5 et 4.3).

L'infrastructure cible est décrite en Terraform et déployée par GitHub Actions. Le bootstrap IA anticipé décrit ci-dessous constitue une exception temporaire : ses ressources doivent être importées dans l'état Terraform avant le premier déploiement global.

## Vue d'ensemble

```mermaid
flowchart LR
  subgraph GH["GitHub"]
    PR["Pull request"] --> CI["CI<br/>fmt, validate, TFLint,<br/>terraform test, Checkov,<br/>tests applicatifs, plan dev"]
    CI --> M["Fusion dans main<br/>(1 approbation)"]
    M --> CD["CD<br/>apply, images, tests de fumée"]
    D["Dérive (chaque matin)"]
  end
  subgraph AZ["Souscription du hackathon (Sweden Central)"]
    ST["État Terraform<br/>(stockage, Entra ID)"]
    RG["rg-dev-swc-r4t-clxp-0f36<br/>Container Apps, Foundry, Key Vault…"]
    F["Fabric F4<br/>SQL, Eventhouse, Eventstream, Map"]
  end
  CI -- "OIDC, lecture" --> ST
  CD -- "OIDC, identité de déploiement" --> RG
  CD --> F
  D -- "OIDC" --> RG
```

| Workflow | Déclencheur | Ce qu'il fait |
|---|---|---|
| `ci.yml` | Pull request vers `main` | `terraform fmt`, `validate` et `test` (fournisseurs simulés), TFLint, Checkov (résultats dans *Code scanning*), lint et tests Python, construction des images, plan de dev résumé en commentaire |
| `cd.yml` | Fusion dans `main` | `terraform apply` sur dev, contrôle d'idempotence, une image par application (en parallèle), tests de fumée et d'intégration |
| `drift.yml` | Chaque jour à 5 h UTC | Compare l'infrastructure réelle au code ; ouvre un ticket `drift` si elles divergent |
| `capacity.yml` | Manuel | Suspend ou reprend la capacité Fabric F4 (coûts) |

**Règles de la branche `main`** (posées par `infra/bootstrap`) : pull request obligatoire, une approbation, jobs `terraform-static`, `iac-security` et `app-tests` au vert, conversations résolues. Les administrateurs peuvent fusionner sans approbation, mais toujours par une pull request.

## Sécurité de la chaîne

- **Aucun secret Azure dans GitHub** : les workflows s'authentifient par OIDC (fédération d'identité) avec une identité managée par environnement.
- **Deux sujets fédérés** : `pull_request` (plan seulement) et `environment:dev`, que seule la branche `main` peut utiliser.
- **Moindre privilège** : l'identité de déploiement est *Contributor* sur le groupe de ressources de son environnement. Elle peut attribuer des rôles à ses identités managées, mais jamais *Owner*, *User Access Administrator* ni *RBAC Administrator* (condition ABAC).
- **État Terraform** dans un compte de stockage sans clé partagée, avec versions et suppression réversible ; verrouillage natif par bail.
- **Actions épinglées par empreinte SHA**, permissions minimales par job.
- **Dépôt public** : le détail des plans n'est jamais affiché, seul un résumé (adresses et actions, sans valeurs).
- **Seul secret GitHub** : `EVENTS_API_KEY`, la clé de l'API d'imprévus, communiquée le jour J. Le pipeline la range dans Key Vault ; elle ne passe jamais par l'état Terraform.

## Architecture déployée

| Brique | Ressource | Remarque |
|---|---|---|
| Applications par persona | 4 Container Apps : `api`, `suivi`, `tour`, `terrain` (France Central) | Une image par application (`src/<app>/Dockerfile`) ; Sweden Central était saturé le 15/12 |
| Tâches | 2 Container Apps Jobs : `collector` (toutes les 2 min), `simulator` (manuel) | FR-010, FR-028 |
| Données de référence | Base SQL Fabric `R4TColisExpress` | Adoptée, jamais recréée (CON-007) |
| Temps réel | Eventstream `r4t-positions` → Eventhouse `r4t-temps-reel`, table `Positions` | Point de terminaison Entra ID, conservation 1 jour (NFR-015) |
| Carte de la tour de contrôle | Fabric Maps `r4t-tour-de-controle` | Couches configurées dans le portail Fabric |
| Itinéraires et heures d'arrivée | Azure Maps (North Europe) | DEC-013, Entra ID uniquement ; West Europe refuse les nouveaux comptes |
| IA | Foundry (projet, déploiements de modèles), AI Search | Modèles à déclarer dans `environments/dev.tfvars` |
| Preuves de passage | Stockage blob `preuves` | Entra ID uniquement, versions |
| Secrets | Key Vault (RBAC) | Clé de l'API d'imprévus |
| Supervision | Log Analytics, Application Insights | Audit de Key Vault et de Foundry |
| Coûts | Budget mensuel (si des contacts sont fournis), suspension de la capacité | Optimisation des coûts (WAF) |

## Mise en place (une seule fois)

### 1. Prérequis

- Terraform 1.8 ou plus récent (1.17.3 en CI), Azure CLI, `gh`.
- Connexion au tenant du hackathon, souscription fixée explicitement :

  ```bash
  az login --tenant c85c5d86-e320-4e18-ac8a-a18da3f2b54d
  az account set --subscription 51398503-2173-4ae0-a22c-70ba3e7ba2c8
  export GITHUB_TOKEN="$(gh auth token)"   # droits d'administration sur le dépôt
  ```

- **Fournisseurs de ressources** : `Microsoft.App`, `Microsoft.CognitiveServices`, `Microsoft.ContainerRegistry`, `Microsoft.Insights`, `Microsoft.KeyVault`, `Microsoft.Maps` et `Microsoft.Search` ne sont pas enregistrés dans la souscription. Un administrateur de la souscription les enregistre (`register_resource_providers = true` dans le bootstrap), ou :

  ```bash
  for p in Microsoft.App Microsoft.CognitiveServices Microsoft.ContainerRegistry Microsoft.Insights Microsoft.KeyVault Microsoft.Maps Microsoft.Search; do
    az provider register --namespace "$p"
  done
  ```

- **Paramètre du tenant Fabric** « Les principaux de service peuvent utiliser les API Fabric » activé pour l'identité de déploiement (portail d'administration Fabric).

### 2. Bootstrap : état, identités, GitHub

```bash
cp infra/bootstrap/terraform.tfvars.example infra/bootstrap/terraform.tfvars   # à compléter
terraform -chdir=infra/bootstrap init
terraform -chdir=infra/bootstrap apply
```

Le bootstrap crée le compte de stockage de l'état, l'identité de déploiement de dev et ses rôles, l'environnement GitHub `dev`, les variables lues par les workflows et la règle de la branche `main`. Son propre état reste local (ignoré par git).

### 3. Adoption de l'environnement existant (une seule fois, depuis un poste)

L'environnement `rg-dev-swc-r4t-clxp-0f36` a été créé par le Terraform d'origine, et ses données sont déjà chargées dans la base SQL Fabric. On l'**importe** au lieu de le recréer : blocs `import` de `infra/imports.tf`, pilotés par les variables posées au bootstrap.

La première exécution se fait depuis un poste, par une personne à la fois **administratrice de la capacité Fabric** et **administratrice de l'espace de travail** (aujourd'hui `admin@diax15157562.onmicrosoft.com`). C'est elle qui ajoute l'identité de déploiement à ces deux rôles ; ensuite, tout passe par la CI.

```bash
terraform -chdir=infra init $(terraform -chdir=infra/bootstrap output -json backend_config | jq -r .dev)
export TF_VAR_subscription_id=51398503-2173-4ae0-a22c-70ba3e7ba2c8
export TF_VAR_tenant_id=c85c5d86-e320-4e18-ac8a-a18da3f2b54d
export TF_VAR_resource_group_name=rg-dev-swc-r4t-clxp-0f36
export TF_VAR_name_suffix=0f36
export TF_VAR_import_existing_fabric_capacity=true
export TF_VAR_existing_fabric_capacity_id=e91ce644-fb40-4aba-94be-2c4e2846668a
export TF_VAR_existing_fabric_workspace_id=17750ac0-667d-4758-af2d-a8c7f9d34528
export TF_VAR_existing_fabric_sql_database_id=45abf7f0-e176-4309-be92-2fb2b7bd6ddb
export TF_VAR_fabric_capacity_admins="$(gh variable get FABRIC_CAPACITY_ADMINS --env dev)"
export TF_VAR_fabric_workspace_admins="$(gh variable get FABRIC_WORKSPACE_ADMINS --env dev)"
terraform -chdir=infra plan -var-file=environments/dev.tfvars -out=adoption.tfplan
```

**À vérifier avant `apply` :** le plan importe la capacité, l'espace de travail et la base, et n'annonce **aucune suppression ni aucun remplacement**. Un plan en lecture seule exécuté le 15/12 sur cet environnement donnait : 1 import (capacité), 0 modification, 0 suppression. L'espace de travail et la base n'avaient pas pu être importés, faute de droits d'administration de la capacité.

```bash
terraform -chdir=infra apply adoption.tfplan
```

Les machines virtuelles, le réseau et Bastion présents dans le groupe de ressources ne sont pas gérés par ce Terraform : ils restent intacts.

### 4. Adoption du bootstrap IA anticipé (15/12/2026)

À la demande de l'équipe, le socle IA a été provisionné sans attendre le bootstrap GitHub, alors bloqué par l'absence de `AZURE_CLIENT_ID`. Le déploiement ARM est **incrémental** : ni Fabric, ni la base, ni les machines virtuelles n'ont été modifiés. Les fournisseurs `Microsoft.CognitiveServices` et `Microsoft.Search` sont inscrits.

| Ressource | Nom |
|---|---|
| Foundry, S0, identité système | `ais-dev-swc-r4t-clxp-0f36` |
| Projet, identité système | `proj-dev-swc-r4t-clxp-0f36` |
| AI Search Basic, 1 partition, 1 réplique | `srch-dev-swc-r4t-clxp-0f36` |
| Connexion du projet à AI Search | `ai-search`, authentification Entra ID, identité du projet |

Les trois déploiements `GlobalStandard` sont versionnés dans `infra/environments/dev.tfvars` : `llm` (GPT-6 Luna, `2026-09-22`, capacité 50), `decision` (Microsoft-Decision-1.1, `1`, capacité 10), `embeddings` (text-embedding-3-small, `1`, capacité 10). Decision avait été amorcé à capacité 1 (1 requête/min et 1000 jetons/min), insuffisante pour la garde avec preuves documentaires ; le quota disponible permet son passage à 10. Le modèle de `llm` a été remplacé par une autre intervention de l'équipe, puis explicitement conservé. Ne pas le rétablir à GPT-4.1 mini.

Les clés locales sont désactivées sur Foundry et AI Search. Le rôle d'exécution s'appelle désormais **Foundry User** dans ce tenant ; `Azure AI Developer` seul ne couvre pas `Microsoft.CognitiveServices/accounts/AIServices/providers/action`, nécessaire à Decision-1.1. Le compte de développement et l'identité du projet reçoivent Foundry User **sur le seul compte Foundry**. L'identité du projet reçoit Search Service Contributor et Search Index Data Contributor sur AI Search ; celle de Search reçoit Cognitive Services OpenAI User sur Foundry. Le compte de développement dispose aussi de Search Index Data Contributor. Aucun agent métier, index documentaire ou connecteur Work IQ n'est créé par ce bootstrap.

**Audiences Entra ID vérifiées sur cet environnement :** `https://ai.azure.com` pour Agent Service et l'API Decision (`/providers/microsoft/v1/systemone`), `https://cognitiveservices.azure.com` pour les appels OpenAI (LLM, embeddings), `https://search.azure.com` pour AI Search. Le jeton Cognitive Services renvoie un refus 403 sur Decision malgré le rôle Foundry User ; utiliser l'audience Foundry pour cette route.

**Avant tout `terraform apply` global**, initialiser le backend prévu et renseigner les mêmes variables d'adoption que dans la section précédente, puis importer les ressources suivantes. Exemple PowerShell :

```powershell
$rg = "/subscriptions/51398503-2173-4ae0-a22c-70ba3e7ba2c8/resourceGroups/rg-dev-swc-r4t-clxp-0f36"
$ai = "$rg/providers/Microsoft.CognitiveServices/accounts/ais-dev-swc-r4t-clxp-0f36"
$search = "$rg/providers/Microsoft.Search/searchServices/srch-dev-swc-r4t-clxp-0f36"
terraform -chdir=infra import -var-file=environments/dev.tfvars 'azurerm_cognitive_account.foundry' $ai
terraform -chdir=infra import -var-file=environments/dev.tfvars 'azurerm_cognitive_account_project.this' "$ai/projects/proj-dev-swc-r4t-clxp-0f36"
terraform -chdir=infra import -var-file=environments/dev.tfvars 'azurerm_search_service.this[0]' $search
terraform -chdir=infra import -var-file=environments/dev.tfvars 'azurerm_cognitive_deployment.this["llm"]' "$ai/deployments/llm"
terraform -chdir=infra import -var-file=environments/dev.tfvars 'azurerm_cognitive_deployment.this["decision"]' "$ai/deployments/decision"
terraform -chdir=infra import -var-file=environments/dev.tfvars 'azurerm_cognitive_deployment.this["embeddings"]' "$ai/deployments/embeddings"
terraform -chdir=infra import -var-file=environments/dev.tfvars 'azurerm_role_assignment.this["project-foundry-user"]' "$ai/providers/Microsoft.Authorization/roleAssignments/62b648f9-918f-5f05-b74a-56bf4aa35f3f"
terraform -chdir=infra import -var-file=environments/dev.tfvars 'azurerm_role_assignment.this["project-search-index-contributor"]' "$search/providers/Microsoft.Authorization/roleAssignments/cf00a5c9-8794-5ca4-b146-9f65f4b23b58"
terraform -chdir=infra import -var-file=environments/dev.tfvars 'azurerm_role_assignment.this["project-search-service-contributor"]' "$search/providers/Microsoft.Authorization/roleAssignments/087a6580-43d7-5d5d-a03b-84a2766ea0b4"
terraform -chdir=infra import -var-file=environments/dev.tfvars 'azurerm_role_assignment.this["search-foundry-openai-user"]' "$ai/providers/Microsoft.Authorization/roleAssignments/a35f5aae-889e-5f92-9969-8d9983d1d7c7"
```

Les accès directs du compte de développement et la connexion `ai-search` restent administrés hors de Terraform à ce stade. Le passage au groupe d'équipe doit préserver les accès nécessaires. Relire le plan : aucune suppression ni recréation de ces services ou des données Fabric n'est attendue ; le remplacement de l'étiquette `TypeOfDeployment=arm-bootstrap` par `terraform` est normal. AI Search Basic a un coût fixe tant qu'il existe.

### 5. État au 16/12/2026 : dev déployé depuis un poste

L'environnement dev a été déployé et adopté le 16/12 à 1 h par `admin@diax15157562` (Owner de la souscription, administrateur de la capacité), avant le bootstrap GitHub. Résultat : 51 ressources gérées, second plan sans changement.

- **Importés, rien recréé :** capacité F4, espace de travail et base SQL `R4TColisExpress`, Foundry, son projet et ses trois modèles (`llm` gpt-6-luna en DataZoneStandard, `decision` Microsoft-Decision-1.1 capacité 10, `embeddings`), AI Search. Les rôles du projet et de Search, créés avec une portée en minuscules, ont été recréés à l'identique.
- **Créés :** Key Vault, stockage des preuves, registre, Log Analytics, Application Insights, Azure Maps, identités managées et rôles, environnement Container Apps, 4 applications et 2 tâches (image provisoire), Eventhouse `r4t-temps-reel`, base KQL `r4t-positions`, Eventstream `r4t-positions`, carte `r4t-tour-de-controle`.
- **Non gérés par Terraform, intacts :** machine virtuelle, réseau et Bastion de la jumpbox ; éléments `r4t-parameter-registry` de l'espace de travail.
- **État Terraform local initial** : `.copilot-tracking/deploy/dev/terraform.tfstate` sur le poste de Dorian (ignoré par git). Ne pas le migrer par-dessus le backend désormais utilisé ; suivre la reprise ci-dessous.

**Reprise effectuée :** la copie historique étant indisponible, les ressources
existantes configurées ont été importées dans le backend privé
`tfstate/dev.tfstate`, sans écraser APIM ni recréer le socle. Cet état contient
désormais **57 instances de ressources gérées**, après les cinq créations de
la release IA. Ne jamais le remplacer par l'ancien état local avec `state push`
ou une migration aveugle. Les apply globaux restent suspendus en attendant la
revue des écarts résiduels et de la configuration du bootstrap/CD.

L'image Python de l'API et les cinq routes `/ai` APIM ont été déployées par un
plan ciblé examiné, sans redéployer les webs ni les jobs. Les définitions KQL
exportées avant/après sont identiques ; Eventstream n'a pas été republié.
`/healthz` répond 200, les appels anonymes sont refusés 401 et `/readyz` reste
503 tant que les autorisations métier et prérequis Entra/Fabric ne sont pas
validés. Détails et digest : [intégration IA](integration-api-ia.md).

Pour un opérateur administrateur du workspace mais pas de la capacité,
`fabric_skip_capacity_state_validation=true` remplace la recherche native
Fabric par une garde ARM AzAPI exigeant une capacité `Active`. Cette garde est
une dépendance du workspace ; un état suspendu ou inconnu bloque les lectures
au lieu de risquer de retirer des éléments de l'état. L'opérateur doit disposer
du droit de lecture ARM ; aucune permission n'est accordée par cette option.
La validation native reste le défaut.

Le premier import du workspace avec Fabric 1.15.1 ne connaît pas encore ce
flag : son premier `Read` peut donc nécessiter un administrateur de capacité.
Si un ajout temporaire est explicitement approuvé, préserver les administrateurs
existants, importer, persister le flag gardé par un plan ciblé examiné, puis
retirer le droit temporaire par Terraform. Vérifier les membres ARM et un nouveau
plan ciblé sans ce droit. Cette séquence a été effectuée : le droit temporaire
a été retiré et le plan capacité/workspace ne propose aucun changement.
Cela ne valide pas un apply global ni le parcours métier IA de bout en bout.

### 6. Secret de l'API d'imprévus (le jour J)

```bash
gh secret set EVENTS_API_KEY --env dev
gh variable set EVENTS_API_URL --env dev --body "https://…"
```

## Au quotidien

- **Changer l'infrastructure :** modifier `infra/`, ouvrir une pull request, lire le résumé du plan en commentaire, fusionner.
- **Ajouter une application :** créer `src/<app>/Dockerfile` avec un point `/healthz`. Si c'est une nouvelle application, l'ajouter aussi à `local.apps` (`infra/locals.tf`) et à la matrice de `cd.yml`.
- **Modèles Foundry :** modifier `model_deployments` dans `infra/environments/dev.tfvars` après avoir vérifié le catalogue et le quota de la région. Pour l'environnement déjà provisionné, effectuer d'abord les imports du bootstrap IA.
- **Fin de journée :** workflow *Fabric capacity* → `suspend`. Le matin → `resume`. Les workflows Terraform refusent de s'exécuter quand la capacité est suspendue.
- **Tester l'infrastructure localement :** `terraform -chdir=infra test` (aucun accès au cloud).

## Alignement Well-Architected et Cloud Adoption Framework

| Pilier ou zone | Ce qui est en place | Écart assumé pour dev |
|---|---|---|
| **Fiabilité** | Une réplique minimum par application (pas de démarrage à froid pendant la démonstration), sondes de vivacité et de disponibilité, collecteur idempotent et rejouable, contrôle d'idempotence après chaque `apply`, détection de dérive | Une seule région, pas de redondance de zone (F4, LRS) |
| **Sécurité** | Entra ID partout, aucune clé (stockage, Foundry, Maps, AI Search, registre), identités managées par rôle, RBAC au plus petit périmètre, OIDC sans secret, Key Vault RBAC avec protection contre la purge, HTTPS uniquement, Checkov en CI | Points de terminaison publics authentifiés, sans réseau privé (exceptions listées dans `.checkov.yaml`) |
| **Optimisation des coûts** | Container Apps en consommation, budget avec alertes, suspension de la capacité, quotas de journaux, conservation courte | — |
| **Excellence opérationnelle** | Tout en code et revu en PR, tests d'infrastructure, plan commenté, déploiement automatique, dérive quotidienne, journaux centralisés, OpenTelemetry vers Application Insights | — |
| **Efficacité des performances** | Mise à l'échelle HTTP automatique, temps réel natif Fabric (Eventstream, Eventhouse), une application par persona, chacune mise à l'échelle séparément | — |
| **CAF : nommage et étiquettes** | Abréviations CAF (`rg-`, `ca-`, `caj-`, `kv`, `st`, `cr`, `log-`, `appi-`, `id-`, `ais-`, `srch-`, `map-`), étiquettes communes (environnement, projet, charge de travail, personas) | — |
| **CAF : gouvernance** | Environnements GitHub protégés, règle de branche, séparation bootstrap et charge de travail, état distant sécurisé | Une seule souscription pour la CI/CD et la charge de travail |
