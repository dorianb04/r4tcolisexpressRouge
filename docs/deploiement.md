# Déploiement — infrastructure as code et CI/CD

> Version 0.2 du 16/12/2026. Responsable : Dorian (voir `docs/raci.md`, activités 2.2 à 2.5 et 4.3).

L'infrastructure cible est décrite en Terraform et déployée par GitHub Actions. Le bootstrap IA anticipé décrit ci-dessous constitue une exception temporaire : ses ressources doivent être importées dans l'état Terraform de référence avant le premier déploiement global. Au 16/12, deux états recouvrent dev et le choix de l'état de référence reste à faire (§ 5).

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
    ST["rg-cicd-* : état Terraform<br/>(un conteneur par environnement)<br/>et identités CI/CD, verrouillés"]
    RG["rg-dev-swc-r4t-clxp-0f36<br/>Container Apps, Foundry, Key Vault…"]
    F["Fabric F4<br/>SQL, Eventhouse, Eventstream, Map"]
  end
  CI -- "OIDC, identité de plan (lecture seule)" --> ST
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

**Règles de la branche `main`** (posées par `infra/bootstrap`, avant toute variable ou tout secret) :

- règle `main` : pull request obligatoire, une approbation, revue des propriétaires du code (`.github/CODEOWNERS` : `.github/`, `infra/bootstrap/`, `.checkov.yaml`), conversations résolues, ni suppression ni réécriture. Les administrateurs peuvent fusionner sans approbation, mais toujours par une pull request ;
- règle `main-required-checks` : jobs `terraform-static`, `iac-security` et `app-tests` au vert, émis par l'application GitHub Actions (un statut posé à la main ne suffit pas), **sans aucune exemption**, administrateurs compris.

## Sécurité de la chaîne

- **Aucun secret Azure dans GitHub** : les workflows s'authentifient par OIDC (fédération d'identité).
- **Deux identités par environnement**, dans un groupe `rg-cicd-*` dédié où elles n'ont aucun rôle :
  - *identité de plan* (`id-github-plan-<env>-…`), seule liée au sujet `pull_request` : *Reader* sur le groupe de l'environnement et *Storage Blob Data Reader* sur son conteneur d'état. Le code d'une pull request ne peut donc rien modifier. Publiée au niveau du dépôt (`AZURE_PLAN_CLIENT_ID`) ;
  - *identité de déploiement* (`id-github-<env>-…`), seule liée au sujet `environment:<env>`, que seule la branche `main` peut utiliser. `AZURE_CLIENT_ID` n'existe **que** dans l'environnement GitHub, jamais au niveau du dépôt.
- **Moindre privilège** : l'identité de déploiement est *Contributor* sur le groupe de ressources de son environnement. Elle ne peut attribuer (ou retirer) que les rôles de données que `infra/` utilise (liste blanche ABAC dans `infra/bootstrap/main.tf`), et seulement à des principaux de service ou à des groupes. Un nouveau rôle dans `infra/` doit y être ajouté.
- **Plan des pull requests en lecture seule** (non vérifié) : certaines lectures du plan de données (Key Vault, stockage, Fabric) peuvent échouer avec *Reader*, et l'identité de plan n'a pas encore de rôle dans l'espace de travail Fabric. `plan-dev` n'est pas un contrôle exigé : s'il échoue, la fusion n'est pas bloquée, et le plan complet s'exécute dans la CD.
- **État Terraform** dans un compte de stockage sans clé partagée, avec versions et suppression réversible ; un conteneur par environnement (`tfstate-<env>`) ; verrouillage natif par bail.
- **Verrous posés par l'opérateur** : *CanNotDelete* sur le compte d'état, *ReadOnly* sur les identités CI/CD (aucune identité CI/CD ne peut les lever). Pour modifier une identité (identifiant fédéré, étiquette), retirer d'abord son verrou.
- **Dépôt public : variables ou secrets.** Une variable GitHub s'affiche en clair dans les journaux. Les paramètres non sensibles sont des variables, passés un par un à l'action `terraform-init` (jamais `toJSON(vars)`). Les valeurs personnelles ou propres au tenant sont des **secrets** (masqués, jamais affichés) : `FABRIC_CAPACITY_ADMINS`, `FABRIC_WORKSPACE_ADMINS`, `TEAM_GROUP_OBJECT_ID`, `BUDGET_CONTACT_EMAILS`, `APIM_PUBLISHER_EMAIL`, `EVENTS_API_URL`, `EVENTS_API_KEY`. Ils existent dans l'environnement `dev` et, pour le plan des pull requests, au niveau du dépôt (sauf `EVENTS_API_KEY`).
- **Actions épinglées par empreinte SHA**, permissions minimales par job, mises à jour hebdomadaires par Dependabot (`.github/dependabot.yml` : actions, Terraform, pip, Docker).
- **Dépôt public** : le détail des plans n'est jamais affiché, seul un résumé (adresses et actions, sans valeurs).
- **`EVENTS_API_KEY`**, la clé de l'API d'imprévus communiquée le jour J, est rangée dans Key Vault par le pipeline ; elle ne passe jamais par l'état Terraform.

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
| Coûts | Budget mensuel de 100 (alertes à 50 % réel, 80 % prévu, 100 % réel ; destinataires : secret `BUDGET_CONTACT_EMAILS`), suspension de la capacité | Optimisation des coûts (WAF) |

## Mise en place (une seule fois)

### 1. Prérequis

- Terraform 1.9 ou plus récent (1.17.3 en CI), Azure CLI, `gh`.
- Connexion au tenant du hackathon, souscription fixée explicitement :

  ```bash
  az login --tenant c85c5d86-e320-4e18-ac8a-a18da3f2b54d
  az account set --subscription 51398503-2173-4ae0-a22c-70ba3e7ba2c8
  export GITHUB_TOKEN="$(gh auth token)"   # droits d'administration sur le dépôt
  ```

- **Fournisseurs de ressources** : `Microsoft.App`, `Microsoft.CognitiveServices`, `Microsoft.ContainerRegistry`, `Microsoft.Insights`, `Microsoft.KeyVault`, `Microsoft.Maps` et `Microsoft.Search` ne sont pas enregistrés dans la souscription. L'opérateur du bootstrap, propriétaire de la souscription, les enregistre (`register_resource_providers = true`, valeur de l'exemple), ou :

  ```bash
  for p in Microsoft.App Microsoft.CognitiveServices Microsoft.ContainerRegistry Microsoft.Insights Microsoft.KeyVault Microsoft.Maps Microsoft.Search; do
    az provider register --namespace "$p"
  done
  ```

- **Paramètre du tenant Fabric** « Les principaux de service peuvent utiliser les API Fabric » activé pour l'identité de déploiement (portail d'administration Fabric).

### 2. Bootstrap : état, identités, GitHub

Exécuté une fois par le propriétaire de la souscription, également administrateur du dépôt.

```bash
cp infra/bootstrap/terraform.tfvars.example infra/bootstrap/terraform.tfvars   # remplacer chaque <...>
terraform -chdir=infra/bootstrap init
terraform -chdir=infra/bootstrap test    # fournisseurs simulés
terraform -chdir=infra/bootstrap apply
```

Le bootstrap crée, dans cet ordre utile :

1. un groupe `rg-cicd-swc-r4t-clxp-<suffixe>` dédié (`cicd_resource_group_name = ""`), le compte de stockage de l'état et un conteneur par environnement (`tfstate-dev`) ;
2. l'identité de plan et l'identité de déploiement de dev, leurs identifiants fédérés et leurs rôles (liste blanche ABAC pour l'attribution de rôles) ;
3. les verrous *CanNotDelete* (compte d'état) et *ReadOnly* (identités) ;
4. l'environnement GitHub `dev` (branche `main` seule) et les deux règles de `main`, **avant** toute variable ou tout secret ;
5. les variables (non sensibles) et les secrets (valeurs personnelles ou propres au tenant), au niveau du dépôt pour le plan des pull requests, et dans l'environnement `dev` pour le déploiement.

Son propre état reste local (ignoré par git) : il contient les valeurs des secrets GitHub. Ne pas le migrer dans un conteneur lisible par les identités CI/CD.

Vérifier ensuite, sans rien afficher de sensible :

```bash
gh api repos/dorianb04/r4tcolisexpressRouge/rulesets --jq '.[].name'          # main, main-required-checks
gh variable list                     # AZURE_PLAN_CLIENT_ID présent, AZURE_CLIENT_ID absent
gh variable list --env dev           # AZURE_CLIENT_ID présent
gh secret list --env dev             # FABRIC_CAPACITY_ADMINS, BUDGET_CONTACT_EMAILS…
```

Activer aussi les alertes et les correctifs de sécurité Dependabot (réglages du dépôt) :

```bash
gh api -X PUT repos/dorianb04/r4tcolisexpressRouge/vulnerability-alerts
gh api -X PUT repos/dorianb04/r4tcolisexpressRouge/automated-security-fixes
```

### 3. Adoption de l'environnement existant (une seule fois, depuis un poste)

L'environnement `rg-dev-swc-r4t-clxp-0f36` a été créé par le Terraform d'origine, et ses données sont déjà chargées dans la base SQL Fabric. On l'**importe** au lieu de le recréer : blocs `import` de `infra/imports.tf`, pilotés par les variables posées au bootstrap.

La première exécution se fait depuis un poste, par une personne à la fois **administratrice de la capacité Fabric** et **administratrice de l'espace de travail** (aujourd'hui l'administrateur de la capacité). C'est elle qui ajoute l'identité de déploiement à ces deux rôles ; ensuite, tout passe par la CI.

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
export TF_VAR_fabric_capacity_admins="$(terraform -chdir=infra/bootstrap output -json adoption_variables | jq -r .dev.fabric_capacity_admins)"
export TF_VAR_fabric_workspace_admins="$(terraform -chdir=infra/bootstrap output -json adoption_variables | jq -r .dev.fabric_workspace_admins)"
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

Les trois déploiements de modèles sont versionnés dans `infra/environments/dev.tfvars` : `llm` (GPT-6 Luna, `2026-09-22`, **DataZoneStandard**, capacité 50, soit 50 000 jetons par minute, traitement dans l'UE), `decision` (Microsoft-Decision-1.1, `1`, GlobalStandard, capacité 10) et `embeddings` (text-embedding-3-small, `1`, GlobalStandard, capacité 10). Decision avait été amorcé à capacité 1 (1 requête/min et 1000 jetons/min), insuffisante pour la garde avec preuves documentaires ; le quota disponible permet son passage à 10. Le modèle de `llm` a été remplacé par une autre intervention de l'équipe, puis explicitement conservé. Ne pas le rétablir à GPT-4.1 mini.

Les clés locales sont désactivées sur Foundry et AI Search. Le rôle d'exécution s'appelle désormais **Foundry User** dans ce tenant ; `Azure AI Developer` seul ne couvre pas `Microsoft.CognitiveServices/accounts/AIServices/providers/action`, nécessaire à Decision-1.1. Le projet reçoit Foundry User **sur le seul compte Foundry** ; sur AI Search, il reçoit Search Service Contributor et Search Index Data Contributor, et l'identité de Search reçoit Cognitive Services OpenAI User sur Foundry. Ces affectations sont désormais dans `infra/rbac.tf`. Le compte de développement, lui, reçoit Foundry User sur le seul compte Foundry et Search Index Data Contributor : ces accès restent hors Terraform. Ce bootstrap ne crée ni agent, ni index documentaire, ni connecteur Work IQ.

**Audiences Entra ID vérifiées sur cet environnement :** `https://ai.azure.com` pour Agent Service et l'API Decision (`/providers/microsoft/v1/systemone`), `https://cognitiveservices.azure.com` pour les appels OpenAI (LLM, embeddings), `https://search.azure.com` pour AI Search. Le jeton Cognitive Services renvoie un refus 403 sur Decision malgré le rôle Foundry User ; utiliser l'audience Foundry pour cette route.

**Les ressources de cette section, à l'exception de la connexion `ai-search`, figurent dans l'état Terraform local du 16/12 : ne pas relancer les commandes `terraform import` qui figuraient ici.** Les quatre affectations de rôle du projet et d'AI Search ont été recréées à l'identique par Terraform le 16/12, dans cet état local : leur portée était écrite en minuscules (`resourcegroups`), ce qui forçait leur remplacement. Leurs anciens identifiants n'existent plus. Si l'état distant est retenu comme référence, tout import doit viser les identifiants actuels, à relire dans Azure, et non ceux qui figuraient ici. Le choix de l'état de référence pour dev reste ouvert, deux états se chevauchant : voir la section 5 et [`exploitation.md`](exploitation.md).

Restent hors Terraform : les accès directs du compte de développement et la connexion `ai-search` du projet. Le groupe de l'équipe reçoit ses rôles dans `infra/rbac.tf` lorsque `TEAM_GROUP_OBJECT_ID` est renseigné. AI Search Basic a un coût fixe tant qu'il existe.

### 5. État au 16/12/2026 : deux états Terraform, un choix à faire

**Règle tant que le choix n'est pas fait : aucun `terraform apply` sur dev, quel que soit l'état.** La CD est désactivée (désactivation manuelle constatée le 16/12 à 2 h) ; la détection de dérive ne fait qu'un plan.

**État local, sur le poste de Dorian.** L'environnement dev a été déployé et adopté le 16/12 entre 0 h 21 et 0 h 31 par le compte propriétaire de la souscription, avant le bootstrap GitHub, avec `environments/dev.tfvars` et les seules variables d'adoption (APIM et démonstrateur désactivés). Résultat : 51 instances gérées (28 blocs), second plan sans changement, y compris contre le code de `722cf8c`.

- **Importés, rien recréé :** capacité F4, espace de travail et base SQL `R4TColisExpress`, Foundry, son projet et ses trois modèles (`llm` gpt-6-luna en DataZoneStandard, `decision` Microsoft-Decision-1.1 capacité 10, `embeddings`), AI Search. Les rôles du projet et de Search, créés avec une portée en minuscules, ont été recréés à l'identique.
- **Créés :** Key Vault, stockage des preuves, registre, Log Analytics, Application Insights, Azure Maps, identités managées et rôles, environnement Container Apps, 4 applications et 2 tâches (image provisoire), Eventhouse `r4t-temps-reel`, base KQL `r4t-positions`, Eventstream `r4t-positions`, carte `r4t-tour-de-controle`.
- **Non gérés par Terraform, intacts :** machine virtuelle, réseau et Bastion de la jumpbox ; éléments `r4t-parameter-registry` de l'espace de travail.
- **Fichier :** `.copilot-tracking/deploy/dev/terraform.tfstate` (ignoré par git), lignée `26a1ea8f…`, numéro de série 65.

**État distant, dans l'ancien compte d'état.** Le bootstrap minimal de Nora (16/12, 0 h 19, avant `722cf8c`) a créé le compte `sttfstateswcr4tclxpeb1b` **dans le groupe applicatif**, ce que le bootstrap actuel refuse (C2), et son conteneur `tfstate` : `bootstrap.tfstate`, `dev.tfstate`, `dev-ai-access.tfstate`, `dev-parcel-access.tfstate`. Son `dev.tfstate` (lignée `56d03ac7…`) ne contenait d'abord que l'APIM ; entre 1 h 50 et 1 h 56, des imports lancés depuis un autre poste l'ont porté à 27 instances (numéro de série 28) : l'APIM et 26 ressources **déjà gérées par l'état local**, avec les mêmes identifiants Azure. Il lui manque 25 instances de l'état local : le déploiement `embeddings`, les deux paramètres de diagnostic, quatorze attributions de rôle, les éléments Fabric (base SQL, Eventhouse, base KQL, Eventstream, carte) et les trois rôles de l'espace de travail.

**Le choix (A : Dorian, 2.2, avec Nora).** Un seul état doit rester, puis être transféré dans le conteneur `tfstate-dev` du bootstrap (groupe `rg-cicd-*`), jamais dans le groupe applicatif.

| Option | Démarche | Pour | Contre |
|---|---|---|---|
| A. L'état local fait foi | Déplacer l'APIM depuis l'état distant (`terraform state mv` entre deux fichiers d'état), puis transférer l'état local ; retirer `dev.tfstate` de l'ancien compte. | Complet, second plan vide vérifié | Les imports de la nuit sont abandonnés |
| B. L'état distant fait foi | Importer les 25 instances manquantes (identifiants lus dans l'état local), refaire un plan vide, puis transférer ; retirer l'état local. | Reprend le travail en cours | 25 imports, dont des rôles et des éléments Fabric |

Contrainte commune : avec `apim_enabled = true`, un plan complet échoue tant que `api_auth_audience` n'est pas l'UUID de l'inscription Entra de l'API IA (précondition de `azurerm_api_management_api.ai`, voulue et testée). Tant que cette inscription n'existe pas, l'état de référence ne peut pas porter l'APIM sans que les plans échouent : garder l'APIM à part jusque-là, ou fournir l'inscription d'abord.

**Sauvegardes** (16/12, 1 h 50 à 2 h) : copies de l'état local et de l'état distant hors du dépôt, sur le poste de Dorian (`%USERPROFILE%\r4t-tfstate\backup-20261216\`). Ne jamais les committer ni les coller dans une conversation : elles contiennent des valeurs sensibles. Le compte d'état a aussi les versions de blobs et la suppression réversible.

**Droits du compte de développement :** ses rôles Azure (Contributor, Reader, User Access Administrator sur la souscription, par un groupe) sont éligibles dans Privileged Identity Management. Les activer avant toute opération d'infrastructure, pour la durée nécessaire, puis les désactiver.

**Transfert, une fois l'état choisi et le bootstrap appliqué** (option A ; pour l'option B, partir de l'état distant) :

```bash
# 1. Backend local temporaire, pointé sur l'état retenu (ne pas committer ce fichier)
printf 'terraform {\n  backend "local" {\n    path = "../.copilot-tracking/deploy/dev/terraform.tfstate"\n  }\n}\n' > infra/backend_override.tf
terraform -chdir=infra init -reconfigure
# 2. Retour au backend azurerm et copie de l'état (répondre « yes »)
rm infra/backend_override.tf
terraform -chdir=infra init -migrate-state $(terraform -chdir=infra/bootstrap output -json backend_config | jq -r .dev)
```

Puis un `plan` local avec les mêmes `TF_VAR_*` que l'adoption : le premier plan de la CD ajoute l'identité de déploiement aux administrateurs de la capacité et de l'espace de travail, et crée le budget si `BUDGET_CONTACT_EMAILS` est renseigné ; aucune suppression ni aucun remplacement n'est attendu. L'identité de déploiement ne peut pas s'ajouter elle-même à l'espace de travail : cette première attribution se fait depuis un poste, par un administrateur de l'espace de travail (§ 3).

### 6. Secrets de l'API d'imprévus (le jour J)

Valeurs propres au hackathon : secrets, jamais variables. Pour le plan des pull requests, l'URL est aussi posée au niveau du dépôt (ou via `events_api_url` dans le bootstrap).

```bash
gh secret set EVENTS_API_KEY --env dev
gh secret set EVENTS_API_URL --env dev
gh secret set EVENTS_API_URL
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
| **CAF : gouvernance** | Environnements GitHub protégés, règles de branche (revue des propriétaires du code, contrôles sans exemption), séparation bootstrap et charge de travail, groupe CI/CD dédié et verrouillé, état distant sécurisé | Une seule souscription pour la CI/CD et la charge de travail |
