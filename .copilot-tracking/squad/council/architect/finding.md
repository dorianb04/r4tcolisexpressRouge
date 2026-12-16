# Council finding: architect (Zeta)

- Topic: `setup-best-practices-2026-12-15`, round 1, slot `council-architect`
- Lens: Azure Well-Architected Framework (5 piliers), Cloud Adoption Framework, reproductibilité, simplicité « sans bricolage », alignement infra ↔ spécification 0.3.0
- Date: 2026-12-15
- Inputs: lecture seule du dépôt (aucun fichier modifié hors de ce fichier), commandes `git`/`gh` en lecture seule, Microsoft Learn et la documentation du fournisseur `microsoft/fabric` v1.15.1.

## 1. Verdict

**Verdict : `Conditional`**
**Risque : `Risk: Medium`**

La conception est saine et au-dessus de la moyenne pour un hackathon : Terraform modulaire et testé, OIDC sans secret, identités managées par rôle, aucune clé d'accès, nommage CAF, détection de dérive, plan résumé sans fuite de valeurs. **Mais le projet n'est pas « complètement configuré »** : rien n'a encore été déployé (fournisseurs de ressources non enregistrés, bootstrap non appliqué, adoption Fabric non validée, Checkov jamais exécuté), la branche `main` publique n'est pas protégée alors que le code y est déjà poussé, et plusieurs écarts WAF/CAF (frontière CI/CD, garde-fou de destruction des données Fabric, budget non câblé, étiquettes d'exemption de gouvernance) doivent être corrigés avant de déclarer la mise en place terminée.

### Correction d'un fait fourni par le coordinateur

Le brief indique « Nothing is committed/pushed; no GitHub environment ». **Vérification faite, c'est inexact** :

- `git status -sb` → `## main...origin/main` (aucun commit en avance) ; `git branch -r --contains 155426c` → `origin/main`. Le commit `155426c « Save uncommitted changes »` (18:22, 15/12) contient `infra/`, `.github/`, `.checkov.yaml`, `docs/deploiement.md`, `docs/raci.md` et `infra/bootstrap/terraform.tfvars.example` ; il est **sur `origin/main`**.
- `gh repo view` → `visibility: PUBLIC`.
- `gh run list` → run CD `49601557002` déclenché par ce push, **en échec** après 21 s (`Variable GitHub manquante : AZURE_CLIENT_ID`), sans effet sur Azure.
- `gh api .../environments` → un environnement `dev` existe (créé automatiquement par la référence `environment: dev`), **sans règle de protection ni politique de branche** (`deployment_branch_policy: null`).
- `gh api .../rulesets` → `[]` ; `.../branches/main/protection` → `404 Branch not protected` ; aucune variable de dépôt.
- Seuls `docs/architecture.*` et `.gitignore` restent modifiés localement (non commités).

## 2. Évaluation par pilier

### Well-Architected Framework

| Pilier | En place (preuve) | Écarts |
|---|---|---|
| **Fiabilité** | 1 réplique minimum et sondes (`containerapps.tf:57-87`) ; contrôle d'idempotence après `apply` (`cd.yml:61-71`) ; dérive quotidienne (`drift.yml`) ; arrêt net si la capacité est suspendue (`terraform-init/action.yml:71-84`) ; collecteur avec délai et nouvelle tentative (`containerapps.tf:109-110`) ; versions et suppression réversible sur les preuves (`storage.tf:20-30`). | Aucun garde-fou contre la **destruction de la base SQL Fabric adoptée** (CON-007), ni en Terraform ni dans le CD (F-04). Sondes TCP alors que le CD vérifie `/healthz` (F-13). Pas de retour arrière si les tests de fumée échouent (révision unique). Mono-région, LRS, sans zones : assumé pour dev (`docs/deploiement.md:144`). |
| **Sécurité** | Entra ID partout et clés désactivées : stockage `shared_access_key_enabled = false`, Foundry et AI Search `local_auth*` désactivé, Maps `local_authentication_enabled = false`, ACR sans admin. Coffre en RBAC avec protection contre la purge. OIDC par environnement, condition ABAC qui interdit Owner, UAA et RBAC Admin (`bootstrap/main.tf:35-56`). Actions épinglées par SHA. Plans jamais affichés en clair (dépôt public). | La branche `main` publique n'est **pas protégée** (F-01). L'identité utilisée par les PR est l'identité de déploiement (Contributor + RBAC Admin) : le workflow d'une PR peut être modifié pour faire un `apply` (F-05). État et identités CI/CD dans le **même** groupe de ressources que la charge de travail (F-06). L'authentification Entra (NFR-004/005) des applications n'est ni en IaC ni décidée (F-08). Checkov jamais exécuté (F-03). |
| **Optimisation des coûts** | Container Apps en consommation, quota Log Analytics de 2 Go/jour, rétention courte, workflow de suspension de la capacité, budget avec alertes prévisionnelle et réelle (`budget.tf`). | Le budget n'est **jamais déployé** : `BUDGET_CONTACT_EMAILS` n'est posé par aucun chemin (F-07). Suspension uniquement manuelle (`capacity.yml:7-14`), alors qu'une F4 allumée en continu dépasse vraisemblablement seule les 300 du budget (prix non vérifié). 4 applications avec 1 réplique permanente. |
| **Excellence opérationnelle** | Tout en code, `terraform test` 9/9 (fournisseurs simulés), TFLint, actionlint, plan commenté, dérive, résumé des sorties, journaux centralisés, audit de Key Vault et de Foundry. | Aucune **alerte** (groupe d'actions, disponibilité, échec du collecteur) ; paramètres de diagnostic limités à Key Vault et Foundry (`monitoring.tf:23-41`). CD et état figés sur dev (`cd.yml:35,47,50`). État du bootstrap local sur un seul poste (`bootstrap/providers.tf:28`). Pas de mécanisme de **migration de schéma SQL** (F-09). Documentation et schéma désalignés (F-10). |
| **Efficacité des performances** | Mise à l'échelle HTTP par application, temps réel natif Fabric, une application par persona, positions conservées 1 jour (`DatabaseSchema.kql:6`, NFR-015). | AC-031 (< 10 s de bout en bout) **non démontré** : le modèle d'Eventstream utilise `ProcessedIngestion` (`eventstream.json.tmpl:14`) et aucune politique d'ingestion en flux ou de lot n'est posée sur la table `Positions` (F-11). L'optimiseur OR-Tools tourne dans l'API HTTP (1 vCPU) : à mesurer. |

### Cloud Adoption Framework

| Zone | En place | Écarts |
|---|---|---|
| **Nommage** | Abréviations CAF cohérentes (`locals.tf:10-22`) ; noms courts pour Container Apps (32 caractères) ; tests de nommage (`unit.tftest.hcl`, run `naming_follows_caf_and_azure_limits`). | RAS bloquant. Le motif des Container Apps (`ca-<app>-clxp-dev-<sfx>`) diffère des autres (contrainte de longueur, acceptable). |
| **Étiquettes** | Environment, ProjectName, Domain, Workload, TypeOfDeployment, Personas, Access. | `SecurityControl = "Ignore"` et `CostControl = "Ignore"` sont **codées en dur** sur toutes les ressources (`locals.tf:88-89`) et absentes de la documentation WAF/CAF (F-02). Il manque les étiquettes CAF de propriétaire, de criticité, de classification des données et de centre de coûts (F-15). |
| **Gouvernance** | Environnements GitHub, règle de branche et variables décrits en code (`bootstrap/github.tf`) ; ABAC sur l'attribution de rôles ; séparation bootstrap / charge de travail dans le code. | Rien de tout cela n'est appliqué (F-01). Aucun verrou de ressource (capacité, base, état). Aucune Azure Policy au niveau du groupe de ressources (lieux autorisés, étiquettes obligatoires). |
| **Adéquation à la zone d'atterrissage** | Une seule souscription de hackathon, groupe de ressources existant adopté, ressources hors périmètre (jumpbox, VNet, Bastion) laissées intactes. | La plateforme CI/CD (état, identités fédérées) partage le groupe de la charge de travail et de la jumpbox (F-06). C'est assumé dans `deploiement.md:150` pour la souscription, mais **pas** pour le groupe de ressources, et cela n'est consigné dans aucun ADR. |
| **Reproductibilité** | Création d'un nouvel environnement prévue (groupe de ressources créé si `resource_group_name` est vide, suffixe aléatoire, imports conditionnels). | Le chemin « nouvel environnement » n'a jamais été planifié, seul le chemin d'adoption l'a été. Le plan de données n'est pas reproductible : base SQL vide sans le bacpac manuel (`README.md:153-184`), couches Fabric Maps configurées dans le portail (`fabric_rti.tf:51-54`), inscriptions d'applications Entra absentes (F-08, F-09). |

## 3. Constats numérotés

### F-01 — `main` publique, non protégée, avec un CD actif · **bloquant**
- **Preuve :** voir « Correction d'un fait » ci-dessus (`origin/main` = `155426c`, dépôt PUBLIC, `rulesets: []`, environnement `dev` sans politique de branche, run CD `49601557002`). Règle prévue mais non appliquée : `infra/bootstrap/github.tf:53-133`.
- **Risque :** dès que les variables existent, tout push direct sur `main` déploie dans Azure sans PR ni approbation. Le « secret » `EVENTS_API_KEY` d'environnement serait lisible par n'importe quel workflow de `main`.
- **Correctif minimal :** appliquer le bootstrap (`manage_github = true`) **avant** de poser la moindre variable Azure. À défaut, créer tout de suite à la main la règle de branche `main` et la politique de branche de l'environnement `dev`, puis les importer dans l'état du bootstrap.

### F-02 — Étiquettes d'exemption de gouvernance codées en dur · **majeur**
- **Preuve :** `infra/locals.tf:88-89` (`"SecurityControl" = "Ignore"`, `"CostControl" = "Ignore"`), fusionnées **après** `var.tags`, donc impossibles à surcharger par environnement.
- **Risque :** ces étiquettes servent couramment à exclure les ressources des automatismes de sécurité et de coûts du tenant. Elles contredisent l'exigence « respecter le CAF » et ne sont mentionnées nulle part (`docs/deploiement.md:140-150`).
- **Correctif minimal :** les retirer de `locals.tf`. Si le tenant du hackathon les impose, les déplacer dans `environments/dev.tfvars` (`tags = { SecurityControl = "Ignore", ... }`), avec un commentaire et une ligne dans le tableau WAF/CAF.

### F-03 — Checkov jamais exécuté, alors que c'est un contrôle requis · **bloquant pour « terminé »**
- **Preuve :** `ci.yml:62-85` ; `bootstrap/variables.tf:132` (contrôle `iac-security` exigé) ; 31 exceptions dans `.checkov.yaml`.
- **Risque :** la première PR peut être bloquée par des contrôles non couverts (Container Apps, Search, Maps, cognitive, bootstrap).
- **Correctif minimal :** `checkov -d infra --config-file .checkov.yaml` en local. Corriger ou justifier chaque échec dans `.checkov.yaml`, comme pour les exceptions existantes.

### F-04 — Aucun garde-fou contre la destruction des données Fabric adoptées · **majeur**
- **Preuve :** `infra/fabric.tf:24-35` (pas de `lifecycle`) ; `.tflint.hcl:20-22` (règle `prevent_destroy` désactivée globalement) ; `cd.yml:49-59` (le plan est appliqué sans contrôle des suppressions ni des remplacements). CON-007 : « La base SQL Fabric reste le système de référence » ; `deploiement.md:53` : « Adoptée, jamais recréée ».
- **Risque :** un renommage ou un attribut ForceNew sur l'espace de travail ou la base détruit les données chargées depuis le bacpac, sans revue humaine.
- **Correctif minimal :** `lifecycle { prevent_destroy = true }` sur `fabric_sql_database.this` et `fabric_workspace.this` (la désactivation globale de TFLint reste valable pour le reste). En complément, une étape du CD qui échoue si le résumé du plan compte au moins une suppression ou un remplacement, sauf sur `workflow_dispatch` avec une entrée explicite `allow_destroy`.

### F-05 — Les plans de PR utilisent l'identité qui déploie · **majeur (à escalader à la revue de sécurité)**
- **Preuve :** `bootstrap/main.tf:170-176` (sujet `pull_request` fédéré sur `deploy[dev]`) ; `bootstrap/main.tf:31` (Contributor, AcrPush, Key Vault Secrets Officer) et `:211-220` (RBAC Admin) ; `ci.yml:135-155` (le job `plan-dev` exécute le code de la PR).
- **Risque :** tout collaborateur avec droit d'écriture peut modifier `ci.yml` dans une branche et obtenir un jeton Contributor + RBAC Admin, en contournant la politique « main uniquement » de l'environnement. Les forks sont bien exclus.
- **Correctif minimal :** une seconde identité `id-github-dev-plan` : Reader sur le groupe de ressources, Storage Blob Data Reader sur le conteneur d'état, rôle Fabric minimal. C'est elle qui porte le sujet `pull_request`. Limite : la lecture des définitions Fabric (Eventstream, KQL) peut exiger un rôle d'écriture sur l'espace de travail ; à défaut, accepter et consigner le risque (équipe de confiance, 24 h) dans un ADR.

### F-06 — Plateforme CI/CD dans le groupe de ressources de la charge de travail · **majeur**
- **Preuve :** `bootstrap/terraform.tfvars.example:12` (`cicd_resource_group_name = "rg-dev-swc-r4t-clxp-0f36"`, le groupe de la charge de travail) ; `bootstrap/main.tf:201-208` (Contributor de l'identité de déploiement sur ce même groupe). Le `prevent_destroy` du compte d'état (`main.tf:134-136`) ne protège que contre le Terraform du bootstrap.
- **Risque :** l'identité de déploiement (et donc F-05) peut supprimer le compte d'état, ajouter un identifiant fédéré à sa propre identité (persistance depuis un autre dépôt) ou supprimer la jumpbox, le VNet et Bastion non gérés.
- **Correctif minimal :** un groupe `rg-cicd-*` dédié, créé par un propriétaire de la souscription (c'est le comportement par défaut du bootstrap). Sinon, un utilisateur avec UAA sur la souscription peut poser un verrou `CanNotDelete` sur le compte d'état et un verrou `ReadOnly` sur les identités `id-github-*`. Contributor ne peut pas lever de verrou. À consigner en ADR.

### F-07 — Le budget n'est jamais déployé ; suspension de la capacité manuelle · **majeur (coûts)**
- **Preuve :** `budget.tf:6` (le budget n'existe que si `budget_contact_emails` est renseigné) ; `terraform-init/action.yml:51` (lit `BUDGET_CONTACT_EMAILS`) ; `bootstrap/github.tf:14-33` (ne pose jamais cette variable) ; `capacity.yml:7-14` (déclencheur manuel uniquement) ; `dev.tfvars:42` (`budget_amount = 300`).
- **Risque :** aucune alerte de coût. Une F4 allumée en continu coûte vraisemblablement plus que le budget à elle seule (ordre de grandeur de plusieurs centaines par mois ; **prix pour Sweden Central non vérifié**).
- **Correctif minimal :** ajouter `budget_contact_emails` aux variables du bootstrap et le publier en `BUDGET_CONTACT_EMAILS`. Ajouter à `capacity.yml` un déclencheur `schedule` de suspension chaque soir, si l'équipe le valide.

### F-08 — Identité des applications (NFR-004, NFR-005) ni décidée ni en IaC · **majeur**
- **Preuve :** `locals.tf:30-51` (étiquettes `Access = "Entra ID"`) ; `containerapps.tf:44-54` (ingress externe pour les 4 applications, sans authentification de plateforme) ; aucun fournisseur `azuread` ; aucune inscription d'application, aucun rôle d'application (tour, terrain, partenaire), aucun secret client.
- **Risque :** les inscriptions Entra seront créées à la main, ce qui casse la reproductibilité exigée. NFR-004 et NFR-005 reposent entièrement sur du code qui n'existe pas encore.
- **Correctif minimal :** décider entre l'authentification intégrée de Container Apps et la validation MSAL dans le code (ADR). Codifier les inscriptions d'applications et les rôles d'application dans `infra/bootstrap`, avec le fournisseur `azuread` et un humain qui a les droits Entra. L'identité de déploiement ne les a pas.

### F-09 — Plan de données non reproductible (schéma SQL, couches Fabric Maps, agents) · **majeur**
- **Preuve :** `fabric.tf:30-31` (« enrichis par migrations versionnées »), mais ni `cd.yml` ni `infra/` ne contiennent d'étape de migration (sqlpackage, dacpac ou scripts versionnés). Le bacpac se charge à la main (`README.md:153-184`). Couches de la carte dans le portail (`fabric_rti.tf:51-54`). Agents Foundry, index AI Search, agent de données Fabric et tableau de bord Power BI ne sont rattachés à aucun mécanisme.
- **Risque :** un nouvel environnement ne fonctionnerait pas sans gestes manuels, ce qui contredit « reproductible sur n'importe quel environnement ultérieur » et la garantie NFR-010/AC-020.
- **Correctif minimal :** un dossier `db/migrations` (scripts idempotents, additifs uniquement, NFR-010) appliqué par une étape du CD sous l'identité de déploiement (membre Admin de l'espace de travail), avant le déploiement des applications. Pour chaque élément non codifiable (couches de la carte), une procédure écrite et nommée dans `deploiement.md`.

### F-10 — Documentation et schéma désalignés sur l'infrastructure · **mineur**
- **Preuve :** `docs/architecture.md:58` (« l'API les lit pour la carte de la tour de contrôle ») et `:4` (« Schéma 0.2… aligné sur le Terraform ») contre `fabric_rti.tf:51-54` (carte = élément Fabric Maps). « Fabric Maps » apparaît 0 fois dans `architecture.drawio` et `architecture.svg` (modifiés localement, non commités). `README.md:19-22` décrit encore l'infrastructure d'origine. `README.md:49-51` enchaîne `init -backend=false` puis `plan` alors que `providers.tf:23` déclare un backend (la commande échouera probablement ; non exécutée).
- **Correctif minimal :** ajouter Fabric Maps au schéma et à `architecture.md` (flux 4). Corriger ou supprimer le bloc de commandes historique du README.

### F-11 — AC-031 (< 10 s) non démontré sur le chemin temps réel · **majeur (spécification)**
- **Preuve :** `fabric/eventstream.json.tmpl:14` (`"dataIngestionMode": "ProcessedIngestion"`, soit « Event processing before ingestion » selon Microsoft Learn, *Add an Eventhouse destination to an eventstream*) ; `DatabaseSchema.kql:3-6` (ni `streamingingestion` ni `ingestionbatching`). La documentation Azure Data Explorer montre environ 5 min de latence avec la politique de lot par défaut. **Le défaut dans Fabric n'est pas vérifié.**
- **Correctif minimal :** mesurer le temps entre l'envoi du simulateur et le résultat de `DernieresPositions()` dès le premier déploiement. Au-delà de 10 s, ajouter au schéma `.alter table Positions policy streamingingestion enable` (ou une politique `ingestionbatching` courte) et passer la destination en `DirectIngestion`. Garder le repli SQL documenté (`architecture.md:16`).

### F-12 — Ordre de déploiement : prérequis hors Terraform non levés · **bloquant**
- **Preuve (faits du coordinateur) :** Microsoft.App, CognitiveServices, ContainerRegistry, Insights, KeyVault, Maps et Search ne sont pas enregistrés. `register_resource_providers = false` (`terraform.tfvars.example:13`). L'enregistrement exige une action `register` au niveau de la souscription : UAA ne la donne pas, Contributor ou Owner sur la souscription, si. Le paramètre du tenant Fabric pour les principaux de service est requis (`deploiement.md:84`). Fabric Maps demande aussi un paramètre de tenant Azure Maps, avec traitement inter-régions (prérequis de *Create a map* sur Learn). L'adoption de l'espace de travail et de la base n'a pas été validée : l'utilisateur n'est pas administrateur de la capacité.
- **Correctif minimal :** obtenir d'un propriétaire de la souscription et d'un administrateur Fabric : (1) l'enregistrement des 7 fournisseurs ; (2) les deux paramètres de tenant ; (3) une exécution de l'adoption par `admin@…` (`deploiement.md:96-121`) dont le plan montre **0 suppression et 0 remplacement**.

### F-13 — Sondes TCP alors que le contrat est `/healthz` · **mineur**
- **Preuve :** `containerapps.tf:79-87` contre `cd.yml:178-183` et `deploiement.md:135`.
- **Correctif minimal :** sondes `HTTP` sur `/healthz` une fois les images réelles en place (garder TCP pour l'image provisoire, ou rendre la sonde conditionnelle).

### F-14 — Données d'identification du tenant publiées malgré la règle du dépôt · **mineur (à escalader à la revue de sécurité)**
- **Preuve :** `dev.tfvars:2-4` (« jamais dans ce fichier : le dépôt est public ») contre `bootstrap/terraform.tfvars.example:4-5,20-22,27` et `deploiement.md:71-72,100,104-111` : tenant, souscription, identifiants Fabric et UPN de l'administrateur de la capacité, **déjà publics** (F-01).
- **Remarque :** les identifiants de tenant et de souscription ne sont pas des secrets, mais l'UPN d'administrateur est une cible d'hameçonnage, et la règle interne est contredite.
- **Correctif minimal :** remplacer par des valeurs fictives dans l'exemple et la documentation ; décider en équipe si l'historique doit être réécrit (probablement non, faible gravité).

### F-15 — Écarts mineurs WAF et CAF · **mineur**
- **Données :** modèles déclarés en `GlobalStandard` (`variables.tf:285`, `dev.tfvars:30`), donc traités dans n'importe quelle géographie. Préférer `DataZoneStandard` (UE) dès qu'une donnée personnelle pourrait passer, même fictive (CON-003).
- **Supervision :** pas d'alerte ni de groupe d'actions ; App Insights avec authentification locale active (`monitoring.tf:14-21`). Ajouter `local_authentication_disabled = true` et le rôle *Monitoring Metrics Publisher* pour les identités.
- **Image provisoire :** l'image des tâches est en `:latest` (`variables.tf:213`).
- **Drift :** `drift.yml` échoue chaque matin si la capacité est suspendue (bruit).
- **CD :** l'étape `cd.yml:91-96` évalue `fromJSON` sur une sortie vide quand `infra` échoue ; c'est l'erreur de template observée dans le run `49601557002`. Ajouter `if: steps.outputs.outputs.json != ''`.
- **Étiquettes CAF manquantes :** Owner, Criticality, DataClassification, CostCenter.
- **Bootstrap :** son état local doit migrer vers le conteneur `tfstate` (clé `bootstrap.tfstate`) après la première application.
- **Environnements :** CD figé sur dev ; prévoir un workflow réutilisable paramétré par environnement avant `stg`.

## 4. Conditions pour déclarer la mise en place « complète »

1. **C1 (F-01) :** bootstrap appliqué, puis vérifié avec `gh api` : règle de branche `main` active (PR, 1 approbation, `terraform-static`, `iac-security` et `app-tests` exigés) et environnement `dev` limité à `main`. Aucune variable Azure posée avant cela.
2. **C2 (F-12) :** les 7 fournisseurs de ressources enregistrés ; paramètres du tenant Fabric (principaux de service, services Azure Maps) activés ; adoption exécutée par l'administrateur de la capacité, avec un plan à **0 suppression et 0 remplacement**, puis un premier run CD vert suivi d'un second plan vide (idempotence).
3. **C3 (F-03) :** Checkov exécuté localement et en CI, sans échec non justifié.
4. **C4 (F-04) :** `prevent_destroy` sur la base SQL et l'espace de travail Fabric (ou un garde-fou de suppression équivalent dans le CD).
5. **C5 (F-02, F-06, F-05) :** étiquettes d'exemption retirées ou rendues explicites par variable et documentées ; frontière CI/CD corrigée (groupe dédié ou verrous) ; identité des plans de PR séparée, ou risque accepté et consigné dans un ADR.
6. **C6 (F-07) :** budget réellement déployé (destinataires renseignés) et stratégie de suspension de la capacité décidée.
7. **C7 (F-08, F-09) :** décision d'authentification des applications et mécanisme de migration SQL consignés (ADR) et codifiés, ou explicitement reportés avec un responsable dans `raci.md`.
8. **C8 (F-10) :** schéma et `architecture.md` alignés sur l'infrastructure (Fabric Maps, 4 applications, 2 tâches) et commités.

C9 relève de la validation fonctionnelle plutôt que de la configuration, mais elle doit précéder la démonstration :

9. **C9 (F-11) :** latence de bout en bout de la position vers la carte mesurée sur dev et inférieure à 10 s (AC-031), ou repli SQL activé.

## 5. Questions ouvertes

1. La carte de la tour de contrôle (FR-025) est-elle **l'élément Fabric Maps ouvert dans le portail Fabric** (les superviseurs ont alors besoin d'un accès à l'espace de travail et d'une licence Fabric adaptée à F4, non vérifié), **ou une carte rendue dans l'application `tour`** (Azure Maps Web SDK alimenté par l'API) ? Les deux sont aujourd'hui décrits (`fabric_rti.tf:51-54` contre `architecture.md:58`). Une décision et un ADR sont nécessaires.
2. Les étiquettes `SecurityControl` et `CostControl = Ignore` sont-elles **imposées** par le tenant du hackathon (héritage du modèle d'origine) ou simplement recopiées ?
3. Un propriétaire de la souscription peut-il créer un groupe `rg-cicd-*` dédié, ou doit-on rester dans le groupe partagé avec des verrous ?
4. Qui détient les droits Entra pour créer les inscriptions d'applications (tour, terrain, API, partenaires), et le groupe Entra de l'équipe (`team_group_object_id`, vide aujourd'hui) existe-t-il ? Sans lui, l'équipe ne peut pas configurer les couches de la carte.
5. Microsoft-Decision-1.1 est-il disponible dans le catalogue de Sweden Central, et sous quel format ou SKU ? `model_deployments` est vide (`dev.tfvars:25-40`).
6. Faut-il suspendre automatiquement la capacité la nuit, sachant que la dérive et le CD échouent quand elle est suspendue ?

## Limites et éléments non vérifiés

- Ni `plan` ni `apply` n'ont été exécutés par moi, et Checkov non plus. Les résultats `terraform validate`, `test`, TFLint, actionlint et le plan en lecture seule proviennent du coordinateur.
- Non vérifiés : prix F4 à Sweden Central ; politique d'ingestion par défaut d'un Eventhouse Fabric ; licences requises pour consulter un élément Fabric Maps sur une capacité F4 ; disponibilité d'Azure Maps en `westeurope` pour `azurerm_maps_account` ; comportement de `github_repository_environment` face à l'environnement `dev` déjà existant (PUT d'ordinaire idempotent).
- Vérifié dans la documentation du fournisseur `microsoft/fabric` v1.15.1 : `fabric_map`, `fabric_eventstream`, `fabric_kql_database`, `fabric_eventhouse` et `fabric_sql_database` acceptent l'authentification par principal de service ; `fabric_map` est en **préversion**. L'équivalence entre une identité managée fédérée par OIDC et un principal de service pour les API Fabric est une hypothèse.
- Le brief limitait l'écriture à ce fichier : aucun dossier d'architecture `.copilot-tracking/reviews/architecture/...` ni ADR n'a été créé. ADR recommandés : (a) carte de la tour de contrôle, Fabric Maps ou application `tour` ; (b) frontière CI/CD et identité des plans de PR ; (c) authentification des applications par persona ; (d) mécanisme de migration du schéma SQL Fabric.
