# Architecture technique — R4T Colis Express

> **Mise en œuvre :** le [guide des API et portails colis](architecture-technique-colis.md) décrit le démonstrateur (Operations, Tracking, Mobility) derrière l'APIM partagé, le parcours local et les prérequis cloud. Ce document décrit ce qui est déployé, ce qui est sur `main` sans être activé, et la cible.
>
> **États utilisés :** **Déployé** (présent dans `rg-dev-swc-r4t-clxp-0f36` ou dans Fabric, inventaire en lecture seule du 16/12) · **Activable** (code et Terraform sur `main`, désactivés dans dev) · **Local** (testé hors cloud) · **Cible** (pas encore implémenté).

> Version 0.2 du 16/12/2026, établie sur le code de `main` et sur l'inventaire en lecture seule de `rg-dev-swc-r4t-clxp-0f36` (16/12, vers 1 h 30), à partir de la spécification 0.3.0 (`docs/specification.md`). Elle remplace la version 0.1 du 15/12, rédigée avant l'infrastructure.
> Le schéma `docs/images/architecture.png` (version 0.2, 15/12) est antérieur à cette version. Son redessin (version 0.3, `docs/architecture.drawio`) est en cours : jusqu'à sa publication, le texte ci-dessous fait référence.
> Le schéma 0.2 porte les six principes, les frontières de confiance, le fil d'or numéroté et la personne redevable (A) de chaque brique. État de l'environnement, actions restantes et procédures : [`exploitation.md`](exploitation.md). Déploiement et CI/CD : [`deploiement.md`](deploiement.md).

![Architecture de la tour de contrôle des décisions](images/architecture.png)

## Choix techniques

Décidés par l'équipe le 15/12/2026 (journal, D-018), puis mis à jour le 16/12 d'après le code et le déploiement.

| Sujet | Choix | Raison |
|---|---|---|
| Langage du back-end | Python (FastAPI, SQLAlchemy) | Les API, les tâches et le portail sont écrits en Python, comme les SDK Azure et Foundry utilisés. L'optimiseur multi-arrêts n'est pas implémenté (P1-12) |
| Hébergement | Azure Container Apps, un environnement en France Central, une application par persona | Quatre applications (`api`, `suivi`, `tour`, `terrain`) et deux tâches (collecteur planifié, simulateur manuel) dans le même environnement. Sweden Central n'acceptait plus de nouvel environnement Container Apps le 15/12 |
| Temps réel | Fabric Real-Time Intelligence (Eventstream, Eventhouse, base KQL) | Natif Fabric, « le Uber » de la tour de contrôle. Les positions passent par un outbox SQL, puis Event Hubs (identité Entra), puis l'Eventstream. La carte lit aujourd'hui la projection SQL, pas l'Eventhouse (P1-10). Repli : la base SQL |
| Agents | Foundry Agent Service (agents de prompt, API Responses) | Deux agents actifs, `r4t-support-v1` et `r4t-tour-de-controle-v1`, qui ne font que proposer. Traces et évaluations dans le portail Foundry, utiles à la gouvernance |
| Lecture des mails | Microsoft Graph, dans le code (`GraphMailbox`) | Work IQ n'est pas branché. La permission `Mail.Read` manque au 16/12 (P1-13) |
| Système de référence | Base SQL Fabric `R4TColisExpress`, enrichie par migrations additives (`r4t_*`) (D-009) | Les applications existantes continuent de créer les colis et d'imprimer les étiquettes |
| Passerelle | APIM BasicV2 partagée, Sweden Central | Point d'entrée des API : jeton Entra, rôles, quotas par appelant. Elle sert `/ai` et, si elle est activée, les API du démonstrateur. Avec `R4T_REQUIRE_APIM`, l'API vérifie en plus l'identité managée de l'APIM |
| Identités | Quatre identités managées, une par rôle technique | Moindre privilège. Aucune clé d'accès aux services ; seule la clé de l'API d'imprévus est dans Key Vault |
| Infrastructure | Terraform (`infra/`) et GitHub Actions | Détail de la chaîne : [`deploiement.md`](deploiement.md). Le choix de l'état Terraform de référence pour dev est en cours (deux états se chevauchent). Le bootstrap GitHub n'est pas encore appliqué (P0-7) |

**Choisi le 15/12 par le responsable technique (RACI 2.1), à consigner au journal : Fabric Apps (Rayfin) porte le registre des paramètres versionnés.** Le registre couvre les seuils du modèle de décision, le seuil de la garde, la grille tarifaire et le calendrier (NFR-009). Il est tenu par Nora (RACI 1.2) :

- chaque modification crée une nouvelle version, sans régénérer le code ;
- l'application est interne, en SSO Fabric, avec des règles d'accès par rôle ;
- elle n'écrit que dans sa propre base, jamais dans la base de référence ;
- l'API lit la version active **au nom de l'utilisateur connecté** (jeton délégué), jamais avec son identité managée : le mécanisme des traitements sans utilisateur reste à décider (action P1-9). Chaque décision journalisée cite la version utilisée (NFR-008).

Le registre est déployé dans Fabric depuis le 15/12 ; son état et son authentification sont décrits dans [`registre-parametres.md`](registre-parametres.md).

Rayfin reste hors du chemin des colis, pour trois raisons ([documentation Fabric Apps](https://learn.microsoft.com/fabric/apps/overview), [fonctions et ressources externes](https://learn.microsoft.com/fabric/apps/functions-connect-external-resources)) :

- une fois déployée, l'application n'accepte que l'authentification Fabric (Entra ID) : elle ne peut pas servir les destinataires, les expéditeurs ni les partenaires ;
- ses fonctions appellent les ressources externes sous l'identité du propriétaire de l'élément, et seulement pour SQL, le stockage, Fabric, Foundry ou Azure DevOps : elles ne peuvent pas appeler notre API métier avec l'identité de l'utilisateur ;
- Microsoft la déconseille pour les procédures stockées et les transactions en plusieurs étapes, qui sont au cœur de la base existante et des approbations.

**Décidé le 16/12 par le responsable technique (RACI 2.1), à consigner au journal : l'APIM partagée sert aussi d'AI gateway vers Foundry.** Elle est déployée dans dev et protège déjà l'API IA `/ai`, avec jeton Entra, rôles et quotas d'appels. Le code la place aussi devant les API Operations, Tracking et Mobility, qui restent désactivées tant que `parcel_enabled` n'est pas vrai (voir le [guide du démonstrateur](architecture-technique-colis.md) et l'[intégration IA](integration-api-ia.md)). La décision prévoit en plus que l'APIM porte les appels de nos API vers Foundry, à réaliser (P1-7) ; voir les [capacités d'AI gateway d'API Management](https://learn.microsoft.com/azure/api-management/genai-gateway-capabilities) :

- **Agents et Decision-1.1 :** limites d'appels et métriques par appelant sur les appels aux agents (API Responses) et à Microsoft-Decision-1.1, dont la route est propre à Foundry.
- **Plafond de jetons des agents :** ces appels au modèle se font à l'intérieur de Foundry, hors de portée d'une passerelle placée devant notre API. Le plafond n'est possible que par l'[intégration « AI gateway » de Foundry](https://techcommunity.microsoft.com/blog/AppsonAzureBlog/microsoft-foundry-now-has-an-ai-gateway-control-plane-%E2%80%94-what-changes-for-app-ser/4538320), récente et à tester.
- **Embeddings :** ils ne servent qu'à l'indexation et à AI Search, et restent hors de la passerelle.
- **Coût :** la même instance Basic v2, soit environ 6,5 USD par jour pour l'ensemble de l'APIM.

## Régions

| Ressources | Région | Raison |
|---|---|---|
| Environnement Container Apps : applications, tâches et services du démonstrateur | France Central | Sweden Central n'acceptait plus de nouvel environnement Container Apps le 15/12 |
| APIM BasicV2, Foundry et son projet, AI Search, Fabric (capacité F4 et ses éléments), stockage, Key Vault, registre d'images, Log Analytics, Application Insights, identités | Sweden Central | Région du groupe `rg-dev-swc-r4t-clxp-0f36` (région du dépôt, retenue en v0.1 aussi pour Microsoft-Decision-1.1) |
| Azure Maps (compte G2) | North Europe | West Europe n'accepte plus de nouveaux comptes |

Une fois le démonstrateur activé, un appel de la page Tour traverse l'APIM (Sweden Central), le service `mobility` (France Central), puis la base SQL Fabric (Sweden Central) et Azure Maps (North Europe). Ces allers-retours entre régions restent à mesurer, en particulier pour la latence de la carte (P1-11). Le déploiement `llm` est en DataZoneStandard : traitement dans l'Union européenne.

## Composants

**Utilisateurs et canaux :** la tour de contrôle, les agents de quai et les chauffeurs (application mobile), les destinataires et expéditeurs (page de suivi), le support, les partenaires (API) et les applications existantes.

### Déployé dans dev (16/12)

- **Applications web** (Container Apps) : `tour` (tour de contrôle, superviseurs, support ; Entra ID), `terrain` (chauffeurs et agents de quai, sur mobile ; Entra ID) et `suivi` (page publique ; droits sur le colis). Une application par frontière de confiance. Elles partagent le même paquet `portal` (`src/portal`), différencié par la variable `R4T_APP`. Images : provisoires.
- **API `api`** (Container App) : héberge l'API IA `/ai`, cinq routes consultatives (`src/r4t_ai`), et le moteur de décisions (appels à Microsoft-Decision-1.1, seuils de `policy-v1.json`). Sans fournisseurs métier branchés (`src/api/main.py`), seul le contrôle de vivacité répond ; les routes IA échouent de façon fermée. Image : provisoire.
- **Tâches** : `collector` (planifiée toutes les deux minutes, FR-010) et `simulator` (manuelle, FR-028). Images : provisoires.
- **APIM** `apim-dev-swc-r4t-clxp-0f36`, BasicV2 : API `r4t-ai` sous `/ai`. Elle exige un jeton Entra v2 avec la portée `access_as_user` et le rôle `R4T.Support` ou `R4T.Tour`, applique un quota de 10 appels par minute au total et de 5 par utilisateur (valeurs par défaut), et journalise vers Application Insights. Elle n'apparaît que dans l'état Terraform distant (voir « Vérifications et renvois »).
- **Foundry** `ais-dev-swc-r4t-clxp-0f36`, avec son projet `proj-…` (clés locales désactivées) et trois déploiements :
  - `llm` : gpt-6-luna (2026-09-22), DataZoneStandard, capacité 50 (50 000 jetons par minute), traitement dans l'UE ;
  - `decision` : Microsoft-Decision-1.1 (version 1), GlobalStandard, capacité 10 ;
  - `embeddings` : text-embedding-3-small (version 1), GlobalStandard, capacité 10 ;
  - les agents `r4t-support-v1` et `r4t-tour-de-controle-v1` sont actifs dans le projet, hors Terraform.
- **AI Search** `srch-…`, Basic : index `r4t-knowledge-v1` (Foundry IQ), 176 morceaux indexés au 16/12 ([`exploitation.md`](exploitation.md), § 1.1). La connexion `ai-search` du projet est hors Terraform.
- **Fabric** (capacité F4, suspendable par le workflow `capacity.yml`, espace de travail `R4TColisExpress`) :
  - base SQL `R4TColisExpress`, système de référence (`prevent_destroy`) ;
  - Eventhouse `r4t-temps-reel` et base KQL `r4t-positions`, table `Positions`, conservation d'un jour (NFR-015) ;
  - Eventstream `r4t-positions`, point de terminaison personnalisé `positions-camions`, qui écrit dans la table `Positions` ;
  - élément Fabric Maps `r4t-tour-de-controle`. La carte du portail Tour n'utilise pas cet élément : elle affiche le fond Azure Maps et lit `/mobility/fleet` (P1-10) ;
  - registre des paramètres (Fabric Apps, Rayfin) : `r4t-parameter-registry`, lu par l'API au nom de l'utilisateur connecté (P1-8, P1-9).
- **Azure Maps** (compte G2) : itinéraires en mode camion et heures d'arrivée (DEC-013), accès par Entra ID uniquement.
- **Stockage des preuves** `st…` : conteneurs `preuves` (photos, signatures) et `audit-ia`, privés, sans clé partagée, avec versions et suppression réversible de sept jours.
- **Key Vault** (RBAC) : ne contient que la clé de l'API d'imprévus, à poser le jour J (P0-12).
- **Registre d'images** `cr…` (ACR Basic, administrateur désactivé).
- **Supervision** : Log Analytics (30 jours, plafond de 2 Go par jour), Application Insights, audit de Key Vault et de Foundry vers Log Analytics.
- **Budget** : défini dans le Terraform (100, alertes à 50 % réel, 80 % prévu et 100 % réel), mais créé seulement si des destinataires sont renseignés : absent au 16/12 (P1-14).

### Activable, désactivé dans dev

- **Démonstrateur colis**, sous l'indicateur `parcel_enabled` (faux en dev) :
  - Container Apps `operations` (atelier, chauffeur, superviseur), `tracking` (client, expéditeur, support) et `mobility` (tour de contrôle, simulateur) ; code testé en local, cloud à valider ;
  - tâche `migrator` (`migrate`, `seed` ou `import-existing`), qui crée les tables additives `r4t_*` dans la base Fabric ;
  - tâche `retention`, toutes les quinze minutes : supprime de la base SQL les positions de plus d'un jour et l'outbox expiré (NFR-015) ;
  - publication des positions : outbox SQL, puis Event Hubs (namespace et hub non secrets, à renseigner : P1-4), puis Eventstream ;
  - routes `/operations`, `/tracking` et `/mobility` dans l'APIM (`apim_business.tf`), si `apim_enabled` est aussi vrai ;
  - interrupteur de la CD : tant qu'il est faux, la CD ne construit que l'image `api` (`cd.yml`).
- **Atelier de chargement** (simulateur de chargement 3D) : images `Dockerfile.loading` dans `src/api` et `src/terrain`, non activées par la CD générale. Son hébergement reste à décider, sans remplacer `ca-api`, réservé à l'IA.
- **Inscriptions Entra du démonstrateur** (racine `infra/parcel-access`, état séparé) : la configuration est bloquée par Entra au 16/12 (HTTP 403 ; P1-1).

### Hors Terraform ou non créé

- Machine virtuelle jumpbox, réseau virtuel et Bastion du groupe de ressources : intacts, non gérés par Terraform (coût de Bastion : P1-15).
- Éléments `r4t-parameter-registry` (base SQL, AppBackend, UserDataFunction), développés dans `apps/parameter-registry` : ils vivent dans le même espace de travail Fabric, hors Terraform.
- Accès directs du compte de développement sur Foundry et AI Search ; connexion `ai-search` du projet.
- Non créés : l'agent de données Fabric IQ, le tableau de bord SLA en Power BI (tranche 5), l'alerte de dépense Foundry.

**Déploiement :** l'environnement dev a été adopté par Terraform depuis un poste le 16/12. Deux états Terraform recouvrent en partie le même environnement : l'état local du 16/12, sur le poste, et un état distant en cours d'import depuis un autre poste. Le choix de l'état de référence est en cours, préalable au transfert prévu en P0-8 ; jusqu'à cette décision, aucun `terraform apply` n'est fait sur dev. Le bootstrap GitHub n'est pas appliqué (P0-7) : le pipeline n'a encore rien déployé, et les images des applications sont provisoires.

### Identités et accès

| Identité managée | Utilisée par | Droits principaux |
|---|---|---|
| `api` | `ca-api` | AcrPull ; Storage Blob Data Contributor sur `preuves` et `audit-ia` ; Azure Maps Data Reader ; Foundry User sur le compte Foundry ; Search Index Data Reader ; contributeur de l'espace de travail Fabric |
| `web` | `ca-suivi`, `ca-tour`, `ca-terrain` | AcrPull seulement : ces applications n'appellent que l'API |
| `collector` | `caj-collector` | Key Vault Secrets User ; contributeur de l'espace de travail Fabric (écriture des imprévus) |
| `simulator` | `caj-simulator` | contributeur de l'espace de travail Fabric (envoi des positions à l'Eventstream) |

Les identités système de l'APIM, du projet Foundry et d'AI Search reçoivent chacune un rôle ciblé (`infra/rbac.tf`). Le groupe de l'équipe, si `TEAM_GROUP_OBJECT_ID` est renseigné, reçoit Foundry User, Key Vault Secrets Officer, la lecture des preuves et l'administration de l'espace de travail Fabric.

**Externe et Microsoft 365 :** l'API d'imprévus des coachs, le site du client (SLA et barème), la boîte mail du client (accès bloqué, P1-13).

## Les flux du fil d'or

Chaque flux porte son état au 16/12 entre crochets.

1. **Prise en charge.** Le quai et les chauffeurs enregistrent scans, tentatives et preuves par l'application `terrain`. `operations` écrit dans la base SQL, dans la même transaction que le journal et l'outbox, et range les photos dans le stockage privé `preuves`. *[Local ; activable]*
2. **Date limite.** Une règle déterministe calcule la date limite contractuelle (DEC-001), sans modèle. *[À vérifier, voir `exploitation.md`, § 2.3]*
3. **Tournées.** `mobility` calcule un trajet Azure Maps en mode camion et le soumet à l'approbation du superviseur. Il n'y a pas encore d'optimisation à plusieurs arrêts (P1-12). *[Local ; activable]*
4. **Positions en direct.** Le simulateur fait avancer chaque camion sur sa géométrie de route, écrit ses positions dans l'outbox SQL, puis les publie par Event Hubs (identité Entra) vers l'Eventstream `r4t-positions`. L'Eventstream les écrit dans la table `Positions` de l'Eventhouse, conservée un jour. La carte de la tour lit la projection SQL, rafraîchie toutes les dix secondes ; aucun code ne lit l'Eventhouse (P1-10). *[Local ; Eventstream et Eventhouse déployés ; ingestion Fabric à valider]*
5. **Imprévu.** Toutes les deux minutes, le collecteur interroge `GET /events` et enregistre chaque imprévu dans `r4t_incident`, une seule fois : un identifiant reçu avec un contenu différent est refusé. La qualification passe par `POST /ai/incidents/qualify` (Microsoft-Decision-1.1, DEC-004). *[Bloqué : format à confirmer (P1-5), clé le jour J (P0-12), API IA non composée]*
6. **Replanification.** L'agent « Tour de contrôle » explique l'impact d'un imprévu et présente la proposition de l'optimiseur (`POST /ai/incidents/{id}/explain`). Il n'applique rien : une proposition n'est appliquée qu'après validation du responsable de la tour de contrôle, dans le service métier. *[Agent actif ; optimiseur cible]*
7. **Information.** Dans cette version, aucun courriel ni SMS n'est envoyé : les personnes habilitées voient les dossiers et les alertes dans leurs vues. Le choix d'une nouvelle date ou d'un point relais (DEC-010) reste à concevoir. *[Cible]*
8. **Réclamations.** Les mails doivent être lus par Microsoft Graph (`GraphMailbox`). Microsoft-Decision-1.1 les trie (`POST /ai/claims/classify`, DEC-006), l'agent « Support » prépare un brouillon fondé sur le dossier et l'index Foundry IQ (`support-draft`), et la garde DEC-007 (blocage dès 0,30) l'évalue avant tout envoi (`guard`). *[Bloqué : accès aux mails (P1-13), API IA non composée]*
9. **Applications existantes.** Elles continuent d'écrire dans la base SQL par leurs procédures. *[Non vérifié depuis ce dépôt]*

## Les dimensions d'un colis qui comptent pour décider

Un colis n'est pas qu'un volume : chaque décision combine plusieurs de ses dimensions.

| Dimension | Données aujourd'hui | Décisions qui l'utilisent | Manque |
|---|---|---|---|
| Taille (longueur, largeur, hauteur ; somme et volume) | Dimensions déclarées (C08 à C10, en cm) | DEC-001 (catégorie SLA), DEC-003 (chargement, gabarit des portes), grille tarifaire | Dimensions mesurées à la prise en charge (FR-002) |
| Poids | C11 (kg) | DEC-003 (1 040 kg par camion) ; plafonds légaux internationaux, en DTS par kg | — |
| Fragilité, empilabilité | Absentes | DEC-003 (règles 5 et 6 de la fiche camion) | À relever à la prise en charge |
| Origine (adresse d'enlèvement, entrepôt de départ) | Adresse de l'expéditeur ; entrepôt dans l'historique | DEC-001 (distance, national ou international), DEC-003 (dépôt de départ) | Adresse d'enlèvement distincte |
| Destination (adresse, pays) | C15 à C18 | DEC-001 (distance ; 12 ou 15 jours à l'international), DEC-013 (heure d'arrivée), régime juridique (CMR, Montréal, UPU) | Géocodage (Azure Maps) |
| Prix du transport | Absent | DEC-002 (indemnité) | Grille fictive (HYP-002) |
| Valeur déclarée de la marchandise | Absente | Réclamations pour perte et avarie | Hors version de référence |
| Profil du client | Absent | DEC-002 (25, 50, 75 ou 100 %) | Référentiel des clients |
| Dates (enregistrement, prise en charge, présentation) | Historique, fuseau horaire incertain | DEC-001, DEC-008 | Scan d'enlèvement, tentatives |
| État et preuves | État (C19), historique, commentaires libres | DEC-008, DEC-009, DEC-012 | Tentatives et preuves structurées |
| Imprévus touchant sa zone | API d'imprévus, en texte libre | DEC-004, DEC-005 | Qualification par Microsoft-Decision-1.1 |

## Les modèles de décision, là où ils sont les meilleurs

**Principe :** Microsoft-Decision-1.1 tranche les questions fermées posées sur une entrée floue (texte, image). Les règles calculent le contrat, l'optimiseur trace les tournées, et l'humain arbitre ce qui est contestable. « Au mieux » ne veut pas dire « partout » : un modèle ne calcule jamais une date limite ni une indemnité.

| Usage | Question posée au modèle | Type | Seuil (paramètres v1) |
|---|---|---|---|
| DEC-004 Qualifier un imprévu | Quel type (météo, route, grève, autre) ? Quelle gravité ? Quel secteur parmi les 6 entrepôts ? | choix, score | 0,85 / 0,60 |
| DEC-006 Trier un message client | Quel motif (avarie, perte, retard, passage contesté, autre) ? Quelle urgence ? Le client menace-t-il d'escalader ? | choix, score, oui/non | 0,85 / 0,60 |
| DEC-007 Garder une réponse avant envoi | La réponse promet-elle un remboursement ? Affirme-t-elle un fait absent du dossier ? | oui/non | blocage dès 0,30 |
| DEC-008 Lire un motif d'échec en texte libre | Absent, refus, accès impossible, adresse incorrecte ou autre ? | choix | 0,85 / 0,60 |
| DEC-009 Vérifier une photo de preuve | La photo est-elle exploitable ? Montre-t-elle un colis devant une porte ? | oui/non, image | signale à un humain |

**Usages supplémentaires proposés (P-018, hors version de référence) :**
- prioriser les exceptions de la tour de contrôle (score selon la gravité, le nombre de colis touchés et la proximité de la date limite) ;
- évaluer la gravité d'une avarie sur photo (score), sans jamais refuser une réclamation automatiquement ;
- aiguiller chaque demande vers le bon agent (choix).

**Ce qui n'utilise pas de modèle de décision :** DEC-001 (date limite) et DEC-002 (indemnité), qui sont des règles contractuelles ; DEC-003 et DEC-005 (tournées), qui relèvent de l'optimiseur.

**État au 16/12 :** les seuils (0,85, 0,60 et 0,30) sont ceux de `src/r4t_ai/policy-v1.json`. Les appels à Microsoft-Decision-1.1 passent par l'API IA `/ai`, dont la composition métier n'est pas encore branchée : ils échouent de façon fermée (voir « Écarts »).

## Les briques IQ : pour quels usages

| Brique | Usage | État au 16/12 | Repli |
|---|---|---|---|
| Work IQ | Lire les mails du client pour l'agent « Support » | Non branché. Le code lit les mails par Microsoft Graph, dont la permission `Mail.Read` manque (P1-13) | Microsoft Graph, déjà utilisé |
| Fabric IQ (agent de données) | Répondre en langage naturel aux questions sur les colis, les tournées et le SLA | Non créé : ni dans le code, ni dans le Terraform, ni dans l'inventaire Fabric | Vues SQL aux noms métier, à créer |
| Foundry IQ | Ancrer les agents dans les documents : SLA, barème, conventions, fiche camion | Index `r4t-knowledge-v1` dans AI Search Basic, alimenté depuis un corpus explicite (`src/r4t_ai/knowledge.py`) | Index de recherche simple |

## Découpage des agents (Foundry Agent Service)

Deux agents de prompt (API Responses) sont actifs dans le projet Foundry : `r4t-tour-de-controle-v1` et `r4t-support-v1`. Ils ne font que proposer, et chaque réponse de l'API IA le déclare (`advisory_only: true`, `execution_authorized: false`).

- **Agent « Tour de contrôle » :** analyse un imprévu qualifié, explique son impact et présente la replanification proposée par l'optimiseur. Il travaille sur la proposition que l'API lui transmet ; il n'applique rien lui-même.
- **Agent « Support » :** prépare une réponse fondée sur le dossier du colis et sur l'index de connaissances (Foundry IQ). Chaque brouillon passe par la garde DEC-007 ; un brouillon bloqué ne fournit aucun texte envoyable.
- **Plus tard, agent « Réclamations » :** constitue le dossier d'avarie ou de perte.

**Validation humaine :** une réponse de l'API IA n'est jamais une autorisation. La replanification, l'indemnité au-delà de 20 € et l'envoi d'une réponse exigent l'approbation d'une personne dans le service métier. Les traces de Foundry montrent ce que chaque agent a proposé ; le journal des décisions (NFR-008) doit montrer qui a validé.

## La fabrique

Spécification et critères d'acceptation, puis code écrit avec les agents GitHub Copilot et HVE. En intégration continue : tests Python unitaires et d'acceptation, `terraform fmt`, `validate` et `test`, TFLint et Checkov. Déploiement par Terraform et GitHub Actions : la CI vérifie chaque pull request, la CD déploie `main`, et la dérive est contrôlée chaque matin. Chaque composant se construit à partir de son `Dockerfile` (`src/<composant>/Dockerfile`) et est publié sous une référence d'image immuable. Le journal des décisions consigne les choix. C'est la symétrie du récit : nous construisons comme R4T décide. Détail et sécurité de la chaîne : [`deploiement.md`](deploiement.md).

## Écarts entre la cible et le code (16/12)

Ces écarts sont constatés dans le code de `main` ou dans l'inventaire du 16/12. Ils ne sont pas encore arbitrés.

| Sujet | Cible (texte v0.1) | Constat | Suite |
|---|---|---|---|
| Optimiseur de tournées | Optimisation multi-arrêts (OR-Tools) | Aucune bibliothèque d'optimisation dans le code. Le démonstrateur propose un trajet à la fois. L'heuristique de `src/api/app/planner.py` appartient à l'atelier de chargement, non déployé | P1-12 |
| Carte de la tour | Lit l'Eventhouse | Lit la projection SQL, rafraîchie toutes les dix secondes. La variable `KUSTO_QUERY_URI` est injectée dans `ca-api`, mais aucun code ne la lit | P1-10, P1-11 |
| Écriture métier | API métier, seule porte d'écriture, avec le dossier de preuve | Les écritures sont dans `operations` (démonstrateur, désactivé). `ca-api` n'héberge que l'IA et attend ses fournisseurs métier | Décider la composition de `src/api/main.py` |
| API IA `/ai` | Décisions, réponses et garde | Routes présentes. Sans fournisseurs branchés (preuves, entrepôts, politique active, audit durable), seule la vivacité répond | Brancher les fournisseurs |
| Collecteur et simulateur | Tâches autonomes | Au démarrage, le worker lit `R4T_BUSINESS_GATEWAY_URL`, et `Settings.validate()` exige la configuration Entra et le principal APIM hors environnement local (`src/parcel_core/worker.py`, `settings.py`). Le Terraform ne transmet ces variables que si `parcel_enabled` est vrai : ces tâches échoueraient donc au démarrage (à vérifier par une exécution) | Trancher avant P0-12 : activer le démonstrateur (P1-2) ou séparer la configuration du collecteur |
| Images des composants | Une image par composant | La CD ne construit que `api` tant que `PARCEL_ENABLED` n'est pas vrai ; les autres composants gardent l'image provisoire | P1-2 |
| Lecture des mails | Work IQ, avec repli sur Graph | Microsoft Graph seul (`GraphMailbox`) ; permission `Mail.Read` absente | P1-13 |
| Notifications | Canal simulé, nouvelle date et choix du destinataire | Dossiers et alertes dans les vues habilitées ; aucun courriel ni SMS | Cible (DEC-010, DEC-011) |
| Agent de données (Fabric IQ) | Réponses en langage naturel | Non créé | Pas d'action dans `exploitation.md` ; à arbitrer |
| Tableau de bord SLA (Power BI) | Tranche 5 | Non commencé | Tranche 5 |
| Budget | Alertes de dépense | Défini dans le Terraform, non créé faute de destinataires | P1-14 |
| Conservation des positions | Un jour (NFR-015, à décider) | `positions_retention_in_days = 1` dans l'Eventhouse ; purge SQL par la tâche `retention`, désactivée | P1-18 |

## Vérifications et renvois

Les vérifications de la première heure et les écarts à reporter dans la spécification sont suivis dans la liste unique d'[`exploitation.md`](exploitation.md) (§ 2), chacun avec son responsable. Au 16/12 :

- **Vérifié (inventaire en lecture seule) :** Foundry et ses trois déploiements, AI Search, APIM BasicV2, l'environnement Container Apps, l'Eventstream, l'Eventhouse, la base KQL, l'élément Fabric Maps et le compte Azure Maps.
- **État Terraform de référence (non tranché) :** deux états recouvrent en partie dev : l'état local du 16/12 (sur le poste) et un état distant en cours d'import, où figure l'APIM. La décision revient à Dorian et Nora ; d'ici là, aucun `terraform apply` sur dev (voir [`exploitation.md`](exploitation.md)).
- **Encore ouvert :** l'accès aux mails (P1-13), la clé de l'API d'imprévus (P0-12), la latence de la carte (P1-11), les écarts à reporter dans la spécification (P1-19) et le schéma 0.3 (P1-20).
