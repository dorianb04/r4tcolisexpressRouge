# Déploiement — infrastructure as code et CI/CD

> Version 0.2 du 16/12/2026. Responsable : Dorian (voir `docs/raci.md`, activités 2.2 à 2.5 et 4.3).

L'infrastructure cible est décrite en Terraform et déployée par GitHub Actions. Le bootstrap IA anticipé décrit ci-dessous constitue une exception temporaire : ses ressources doivent être importées dans l'état Terraform avant le premier déploiement global.

**Lecture opérationnelle du 16/12 :** la chaîne CI/CD décrite ci-dessous est
la cible, pas une preuve de mise en service. La CD est désactivée ; le backend
canonique a déjà été repris (§ 5), et la release métier reste non déployée
(§ 5.1). Pour un incident, suivre le § 5.2 avant toute commande d'adoption ou
de bootstrap. Le bootstrap complet ne doit pas repartir d'un état vide.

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

**Historique du 16/12 : ne pas relancer les anciennes commandes d'import.**
Les quatre affectations de rôle du projet et d'AI Search ont été recréées à
l'identique par Terraform dans l'état local initial : leur portée était écrite
en minuscules (`resourcegroups`), ce qui forçait leur remplacement. Leurs anciens
identifiants n'existent plus. La reprise décrite en section 5 a depuis adopté les
ressources existantes dans le backend canonique ; l'ancien état local n'est plus
une source à migrer par-dessus celui-ci.

Restent hors Terraform : les accès directs du compte de développement et la connexion `ai-search` du projet. Le groupe de l'équipe reçoit ses rôles dans `infra/rbac.tf` lorsque `TEAM_GROUP_OBJECT_ID` est renseigné. AI Search Basic a un coût fixe tant qu'il existe.

### 5. État au 16/12/2026 : dev déployé depuis un poste

L'environnement dev a été déployé et adopté le 16/12 à 1 h par l'administrateur de la capacité (propriétaire de la souscription), avant le bootstrap GitHub. Résultat : 51 ressources gérées, second plan sans changement.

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

### 5.1. Release métier préparée, non déployée

Le 16 décembre, la branche métier a intégré la reprise IA et la composition
optionnelle de l'atelier de chargement. Les parcours locaux couvrent le suivi
complet, le contrôle photo avec le modèle Azure existant et confirmation humaine,
les demandes d'indemnisation, le graphe des remises et le parcours GPS simulé.
Les compteurs de tournée distinguent les colis à charger, à livrer, bloqués,
en retour et livrés ; la fin du tracé ne vaut jamais preuve de livraison.

Douze images ont initialement été construites dans l'ACR existant, sans remplacer
le digest de `r4t-api`. Le migrateur a ensuite reçu un verrou anti-réplication des
données d'authentification ; sa reconstruction a d'abord été bloquée avant
soumission par un refus ARM `AuthorizationFailed` (403) sur le registre et son
groupe de ressources.
Ne pas déployer l'ancienne image `r4t-migrator:journey-ee1abfc`, qui précède ce
verrou. Les portails ont aussi été corrigés depuis ces builds pour signaler
explicitement l'échec du fond Azure Maps. Les comptes SQL temporaires n'ont pas
été initialisés.

**Reprise du 16 décembre après le 403 :** les lectures ARM et du backend
canonique sont de nouveau autorisées. Six nouvelles images issues du `main`
`9d4f520e1f460653c33f55c6402dad0fa3559d67` ont été publiées dans
`crdevswcr4tclxp0f36.azurecr.io` ; les runs sont `Succeeded` et leurs digests
distants sont confirmés :

| Image | Run ACR | Digest |
|---|---|---|
| `r4t-migrator` | `dtf` | `sha256:94ed5567794ef5900e824fd77ff9b86cc4f5ddc9699c83c82eedfef0f9367df0` |
| `r4t-suivi` | `dtg` | `sha256:9eb76a36cab0f385fdfce15f51e2ffb1fd32ddcfa00ee68f43a620b0e6311524` |
| `r4t-tour` | `dth` | `sha256:09f3d10ad6fe7bf91171d5c4fb3ae9388e1e1902b530bbd93c043bdcbc5acaf8` |
| `r4t-terrain` | `dtj` | `sha256:c5bdd86276e1d4c3db227b23ebc8d63e2b1b4c60295eec78f14914580bf99599` |
| `r4t-loading-api` | `dtm` | `sha256:fde9c9e1f2534f35dfca3287dab092280db09faa47050feb0da17fd9b1e382d4` |
| `r4t-loading-web` | `dtk` | `sha256:dc26a13a941be5fcac062c5dc4df238f379d91037dbbcd3ca857482746fc925f` |

Cette reprise corrige le migrateur et actualise les portails et le chargement ;
**une publication ACR ne constitue pas un déploiement des applications**.
L'API IA a ensuite été republiée sur demande explicite : build ACR `dtn`, source
`dc1c87ee17e05d0e4c6980a356045e3aab52c8f0`, image
`r4t-api@sha256:b6cae790aff83c30456cc7f676aca2b54f32feffa15f20bbf3675dd0fe6a40bf`.
Un apply Terraform limité à son image a activé la révision `0000003`, trafic
100 %, sans changer son identité, son environnement ni les autres ressources.
Le plan ciblé suivant est sans changement ; `/healthz` répond 200, les dix
contrôles anonymes/forgés des routes IA via APIM et ACA donnent 401, et
`/readyz` reste 503 faute de prérequis métier validés.
Les incréments uniquement locaux d'autres branches ne sont pas
inclus implicitement dans ces images. Le retour des droits ARM/ACR ne démontre
pas à lui seul l'exclusion de réplication des tables d'authentification et ne
justifie pas de passer ce verrou à `true`.

**Aucun `terraform apply`, aucune création de table ou de compte dans Fabric
n'a été exécuté pour cette release.** Le contrôle SQL en lecture seule a confirmé
l'absence de tables `r4t_*` et la présence des quatre tables `TransportSimulation*`.
La CD reste `disabled_manually` ; aucun diagnostic ne justifie de la réactiver.
Les anciens plans binaires préparatoires sont à régénérer, jamais à réappliquer.

Prérequis de reprise :

1. L'accès ARM/ACR et les six publications ci-dessus sont désormais confirmés.
   Épingler tous les composants par digest en conservant la clé `api` de la
   release IA ; ne pas réutiliser l'ancien migrateur non protégé. Les droits
   d'écriture sur les autres services ne sont pas prouvés par ces builds.
2. Relire le backend canonique et un nouveau plan. Maintenir hors périmètre les
   modifications Eventstream/carte et les changements IA non justifiés ; aucun
   remplacement ou effacement du socle existant n'est accepté implicitement.
3. Préparer uniquement le schéma d'authentification vide, faire exclure les trois
   tables `r4t_login_*` de la réplication Fabric/OneLake et vérifier cette
   exclusion **avant** d'attester `parcel_password_mirroring_excluded=true`.
   La [procédure métier](architecture-technique-colis.md#alternative-temporaire--comptes-sql-du-démonstrateur)
   précise ce verrou ; Terraform ne prétend pas effectuer la configuration de
   réplication manuelle.
4. Exécuter `migrate`, puis `seed` explicitement et rétablir `migrate`. Le job
   applique également les droits SQL limités de l'atelier si celui-ci est activé.
   Vérifier ensuite les connexions réelles, les périmètres, la readiness, le
   contrôle photo, les tuiles Azure Maps et les positions GPS avant d'annoncer
   le cloud opérationnel.

**Contrôle OneLake du 16 décembre 2026 :** les trois tables
`dbo.r4t_login_account`, `dbo.r4t_login_credential` et `dbo.r4t_login_session`
ont été créées vides, sans compte, empreinte ni session. L'opérateur a confirmé
avoir appliqué leur désélection dans Fabric. Après un `refreshMetadata` officiel
réussi, la lecture TDS de l'endpoint analytique `R4TColisExpress`, avec
`VIEW DEFINITION`, confirme **zéro table d'authentification**, **38 tables métier**
dont les **19 tables consolidées**, et les **4 302 colis historiques** conservés.
Les trois tables sources existent toujours et sont vides.
Cette vérification étaye `parcel_password_mirroring_excluded=true` dans les
entrées de la release correspondante ; elle n'active ni les comptes ni la CD.
Refaire le contrôle après toute modification de sélection ou restauration.

Le portail local reste distinct : `python tools\run_parcel_demo.py --port 8096`.
Le contrôle navigateur a constaté des réponses 403 sur les jeux de tuiles
Azure Maps : le camion et le tracé GPS simulés restent visibles, **sans fond
cartographique opérationnel**. L'avertissement persiste pendant les actualisations.
Ses raccourcis de profil ne sont jamais activés dans Azure. Une démonstration
locale, même réussie, n'est pas une validation des identités managées ou du
parcours cloud.

### 5.2. Reprise après incident : conditions et ordre de contrôle

**Conclusion du contrôle sur `9d4f520` : Terraform est valide hors cloud,
mais une reconstruction rapide de bout en bout n'est pas démontrée.**
Terraform 1.17.3 a initialisé les quatre racines sans backend, avec leurs
fichiers de verrouillage en lecture seule ; `fmt -check`, `validate` et les
38 tests à fournisseurs simulés passent (24 infrastructure, 10 bootstrap,
3 accès IA, 1 accès métier). Aucun plan connecté ni restauration n'a été exécuté :
la lecture ARM du groupe de ressources renvoie `AuthorizationFailed` (403)
sous l'identité disponible. Ne pas changer d'identité pour contourner ce refus.

Le détail de l'état repris (57 instances), du bootstrap minimal sauvegardé et
du digest IA provient des preuves de déploiement consignées au
[guide d'intégration IA](integration-api-ia.md#brancher-les-services-reels).
Ces preuves historiques ne remplacent pas une nouvelle lecture du backend.
Les protections ZRS, versions et suppression réversible de 30 jours décrites
par `infra/bootstrap/main.tf` sont la configuration du bootstrap cible :
leur présence sur le compte canonique actuel n'a pas été vérifiée ici.

#### Dossier de reprise privé, distinct du dépôt public

L'opérateur habilité doit pouvoir retrouver, même si le poste initial est perdu :

- les coordonnées exactes du backend canonique (compte, groupe, conteneur,
  tenant, souscription) et les clés de chaque état : `dev.tfstate`,
  `dev-ai-access.tfstate`, `dev-parcel-access.tfstate` et `bootstrap.tfstate` ;
- une sauvegarde protégée et datée de chaque état, avec sa lignée et son
  numéro de série, les versions du blob disponibles et le moyen de rétablir
  les droits de lecture/écriture et le bail de verrouillage ;
- les paramètres réellement appliqués, pas seulement `dev.tfvars` :
  suffixe conservé, régions, identifiants des ressources adoptées, administrateurs,
  indicateurs d'activation, audiences, fédérations, consentements et droits SQL ;
- le manifeste des images **par digest**, leur disponibilité dans l'ACR et la
  correspondance avec le commit source. Conserver l'image IA publiée ; reconstruire
  le migrateur et les portails mentionnés au § 5.1 avant la release métier ;
- les points de restauration des données, les sauvegardes/exportations des
  paramètres et définitions Fabric, les sources documentaires des agents/index,
  et les éléments Key Vault nécessaires, sans exporter leurs valeurs en clair.

Les états, plans binaires et paramètres privés peuvent contenir des mots de
passe : ne jamais les commiter, les joindre à un ticket public ou les afficher
dans les journaux. Le dépôt ne contient volontairement ni ces états ni un
jeu complet de paramètres privés. Leur disponibilité hors du poste reste à
attester par le propriétaire ; une copie locale seule ne suffit pas.

#### Incident applicatif ou perte du poste, ressources encore présentes

1. Maintenir la CD désactivée et arrêter les opérations concurrentes avant la
   reprise. Nommer un seul opérateur. Rétablir ses droits autorisés (Azure,
   données du stockage d'état, Entra et Fabric), puis vérifier la capacité
   Fabric active. Un 403 n'est pas la preuve qu'une ressource a disparu.
2. Cloner le commit approuvé et utiliser Terraform 1.17.3 et les fichiers
   `.terraform.lock.hcl` versionnés. Reconnecter chaque racine à **son état
   existant** ; ne pas réexécuter le bootstrap ou les imports avec un état vide.
   Une migration vers le stockage CI/CD cible est une opération distincte,
   après sauvegarde et contrôle des états source/destination.
3. Vérifier la clé, la lignée, le numéro de série et les adresses de ressources.
   Exemple PowerShell pour la seule racine applicative, une fois les variables
   ci-dessous définies vers des fichiers privés protégés et relus :

   ```powershell
   # R4T_BACKEND_FILE : configuration du backend canonique approuvé.
   # R4T_RESTORE_VARS : paramètres appliqués, dont component_images par digest.
   # R4T_PRIVATE_DIR : dossier privé protégé, hors dépôt.
   terraform -chdir=infra init -reconfigure -lockfile=readonly -backend-config="$env:R4T_BACKEND_FILE" -backend-config="key=dev.tfstate"
   terraform -chdir=infra state list
   terraform -chdir=infra plan -var-file=environments/dev.tfvars -var-file="$env:R4T_RESTORE_VARS" -out="$env:R4T_PRIVATE_DIR\reprise.tfplan"
   ```

   Ne pas employer `-lock=false`, pousser l'ancien état local par-dessus le
   canonique, ni forcer la libération d'un bail sans prouver qu'il est orphelin.
   Les plans préparés avant l'incident sont à jeter et à régénérer.
4. Faire relire le nouveau plan avant toute application. Arrêter en cas de
   suppression/remplacement inattendu, de perte d'identité, de retour aux images
   provisoires ou de modification non prévue d'Eventstream/KQL/carte.
   Les écarts globaux déjà documentés au § 5 ne sont pas approuvés par cette
   procédure. Un plan ciblé ne prouve pas l'absence de dérive globale.
5. Si seul un conteneur est défaillant, privilégier la remise en service d'une
   image connue et compatible avec le schéma, après décision du propriétaire.
   Ne pas rejouer `seed` ni réimporter le bacpac pour une panne applicative.
   Vérifier les sondes, l'accès authentifié, les refus d'accès, les preuves,
   le parcours métier et les dépendances avant de déclarer la reprise.

#### Perte de données, de ressources ou de région

| Élément | Couverture du code | Limite de reprise à vérifier |
|---|---|---|
| Workspace et SQL Fabric | `prevent_destroy` dans `infra/fabric.tf` ; migrations additives | Ce garde-fou n'est ni une sauvegarde ni une protection contre une suppression externe. Vérifier un point de restauration disponible et sa rétention réelle. Le bacpac initial ne restitue pas les événements ajoutés depuis. |
| Photos, preuves et audit | Versions et suppression réversible de 7 jours dans `infra/storage.tf` | Dev est configuré en LRS : pas de garantie de reprise après perte régionale. Une restauration des blobs et de leurs références SQL n'a pas été exercée. |
| Secrets et identités | Key Vault avec protection contre la purge et suppression réversible ; racines Entra séparées | Préférer la récupération d'une ressource supprimée réversiblement. Une nouvelle identité change ses identifiants et impose de revoir RBAC, fédérations, consentements et accès SQL. |
| Fabric et IA hors racine principale | Certains éléments temps réel sont en Terraform ; agents, sources/index, registre Rayfin, réglages tenant et droits manuels ne sont pas tous couverts | Inventorier et sauvegarder définitions, paramètres, consentements et sources. Une capacité ou un compte Foundry recréé ne recrée pas à lui seul ces contenus. |
| VM, réseau et Bastion historiques | Hors Terraform de cette plateforme | Prévoir leur reprise séparément s'ils restent nécessaires à l'exploitation. |

En reconstruction réellement à neuf, le fichier dev d'adoption n'est pas
applicable tel quel : il active `import_existing_ai_resources`, et les entrées
privées peuvent imposer des identifiants de ressources disparues. L'opérateur
doit distinguer ce qui existe encore de ce qui doit être créé, adapter
explicitement les imports/identifiants, puis restaurer les données et rétablir
les autorisations. Ne jamais retirer `prevent_destroy` pour faire passer un plan
sans décision de reprise et sauvegarde vérifiée.

Les comptes temporaires ne doivent toujours pas être initialisés avant
l'exclusion vérifiée des trois tables `r4t_login_*` de OneLake (§ 5.1), y compris
sur une plateforme reconstruite.

**RTO et RPO : non mesurés.** Un exercice de restauration isolé, autorisé et
chronométré doit vérifier la cohérence SQL/blobs/identités et mesurer le délai
de remise en service ainsi que la perte de données maximale. Ce contrôle n'a
ni provisionné un second environnement ni exécuté cet exercice. Les statuts et
responsables restent suivis dans le [hub d'exploitation](exploitation.md) ;
cette procédure n'est pas un second backlog.

### 5.3. Contrôles préalables à la réactivation de la CD

Vérification du 16/12 après 7 h, demandée avant reprise du déploiement :

- **OneLake : exclusion non attestable à ce stade.** La lecture directe du
  catalogue SQL, avec les droits `db_owner` et `VIEW DEFINITION`, voit 19 tables
  et aucune des trois tables `r4t_login_account`, `r4t_login_credential` et
  `r4t_login_session`. Leur absence n'est pas une exclusion de réplication
  applicable à leur création future. Maintenir
  `parcel_password_mirroring_excluded=false`, préparer les trois tables vides
  selon le guide métier, puis faire appliquer et vérifier leur exclusion dans
  Fabric avant toute initialisation de comptes. Aucun DDL n'a été exécuté par
  ce contrôle.
- **Plan global neuf effectué après le passage de relais IA.** Initialisation
  sur le backend canonique avec un répertoire Terraform propre et les nouvelles
  entrées `ai-republish.tfvars.json`. Le digest de l'API
  `sha256:b6cae790aff83c30456cc7f676aca2b54f32feffa15f20bbf3675dd0fe6a40bf`
  est conservé. Le plan annonce **0 création, 0 suppression et 9 mises à jour** :
  deux ressources APIM, trois applications provisoires, deux jobs, Eventstream
  et la carte. Les définitions Fabric font donc encore partie du périmètre
  d'un apply global : ce plan non vide n'a pas été appliqué.
  Les paramètres `parcel_enabled`, `parcel_password_auth` et l'attestation
  OneLake restent tous à `false`. Les API métier ne sont pas déployées par
  ce contrôle ; plans et journaux restent privés.
- **Câblage du garde-fou de capacité corrigé dans la branche de bilan.**
  L'action `terraform-init` référençait
  `inputs.fabric-skip-capacity-state-validation` sans déclarer cette entrée,
  et ses appels ne transmettaient pas la variable du bootstrap.
  L'entrée et sa transmission depuis
  `vars.FABRIC_SKIP_CAPACITY_STATE_VALIDATION` sont ajoutées à la CI, aux deux
  étapes de la CD et à la détection de dérive. Cela ne donne aucun droit
  supplémentaire : la garde ARM doit toujours constater une capacité active.
  Le correctif et quatre tests ciblés sont publiés sur la branche
  `noelmors-microsoft-bilan-et-reprise`, pas intégrés à `main`.
- **Publication débloquée, administration GitHub toujours nécessaire.**
  Après le refus 403 du compte initial, l'utilisateur a explicitement choisi
  son compte personnel déjà connecté. Utilisé en portée commande, sans changer
  le compte actif partagé, il renvoie `push=true` mais `admin=false`.
  Le push du bilan et du correctif `73f0e4d` est confirmé sur GitHub.
  Les listes des variables et secrets sont réellement vides, au niveau
  dépôt comme dans l'environnement `dev`. L'environnement n'a ni règle de
  protection ni filtre de branche, et la liste des rulesets du dépôt est vide.
  Le bootstrap GitHub/OIDC sécurisé doit donc être finalisé par un propriétaire
  habilité avant activation ; ne pas renseigner des valeurs improvisées à la
  place des identités et permissions prévues par `infra/bootstrap`.
  La CD est maintenue `disabled_manually` plutôt que de lancer un pipeline
  sans ses paramètres requis.

La demande de reprise de CD n'autorise pas à positionner l'attestation OneLake
sans preuve, ni à lancer un autre apply pendant la publication IA.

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
