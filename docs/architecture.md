# Architecture technique — R4T Colis Express

> **Mise en œuvre du démonstrateur :** le [guide des API et portails colis](architecture-technique-colis.md)
> précise la séparation Operations / Tracking / Mobility derrière l'APIM partagé,
> le parcours local et les prérequis cloud. Les schémas ci-dessous décrivent la cible
> initiale ; ils ne constituent pas une preuve de déploiement.

> Version 0.1 du 15/12/2026, établie à partir de la spécification 0.3.0 (`docs/specification.md`).
> Schéma 0.2 du 15/12/2026, aligné sur le Terraform (`infra/`) et la matrice RACI (`docs/raci.md`) : `docs/architecture.drawio` (source modifiable), rendu en `docs/images/architecture.svg` et `docs/images/architecture.png`. Il porte six principes, les frontières de confiance, le fil d'or numéroté et, sur chaque brique, la personne redevable (A) avec son numéro d'activité.
> État de l'environnement, actions restantes et procédures : [`exploitation.md`](exploitation.md). Le schéma est à redessiner selon le démonstrateur (action P1-20).

![Architecture de la tour de contrôle des décisions](images/architecture.png)

## Choix techniques

Décidés par l'équipe le 15/12/2026 (journal, D-018).

| Sujet | Choix | Raison |
|---|---|---|
| Langage du back-end | Python | OR-Tools pour les tournées ; documentation de Microsoft-Decision-1.1 en Python |
| Hébergement | Azure Container Apps | Une seule plateforme pour les applications web, l'API, le simulateur de flotte et le collecteur d'imprévus (tâche planifiée) |
| Temps réel | Fabric Real-Time Intelligence (Eventstream, Eventhouse) | Le « Uber » de la tour de contrôle, natif Fabric. Repli : la base SQL, si la capacité F4 ne suit pas |
| Agents | Foundry Agent Service | Agents gérés ; traces et évaluations de chaque exécution dans le portail Foundry, utiles à la gouvernance |
| Lecture des mails | Work IQ, avec repli sur Microsoft Graph | Work IQ est une brique IQ ; Graph suffit si les crédits manquent |
| Système de référence | Base SQL Fabric existante, enrichie sans rien casser (D-009) | Les applications existantes continuent de créer les colis et d'imprimer les étiquettes |
| Infrastructure | Terraform du dépôt, étendu par les agents | Région Sweden Central : celle du dépôt, et une région recommandée pour Microsoft-Decision-1.1 |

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

**Décidé le 16/12 par le responsable technique (RACI 2.1), à consigner au journal : l'APIM partagée sert aussi d'AI gateway vers Foundry.** Le démonstrateur la place déjà devant les API Operations, Tracking et Mobility et devant l'API IA `/ai`, avec jeton Entra, rôles et quotas d'appels (voir le [guide du démonstrateur](architecture-technique-colis.md) et l'[intégration IA](integration-api-ia.md)). Elle porte en plus les appels de nos API vers Foundry ([capacités d'AI gateway d'API Management](https://learn.microsoft.com/azure/api-management/genai-gateway-capabilities)) :

- **Agents et Decision-1.1 :** limites d'appels et métriques par appelant sur les appels aux agents (API Responses) et à Microsoft-Decision-1.1, dont la route est propre à Foundry.
- **Plafond de jetons des agents :** ces appels au modèle se font à l'intérieur de Foundry, hors de portée d'une passerelle placée devant notre API. Le plafond n'est possible que par l'[intégration « AI gateway » de Foundry](https://techcommunity.microsoft.com/blog/AppsonAzureBlog/microsoft-foundry-now-has-an-ai-gateway-control-plane-%E2%80%94-what-changes-for-app-ser/4538320), récente et à tester.
- **Embeddings :** ils ne servent qu'à l'indexation et à AI Search, et restent hors de la passerelle.
- **Coût :** la même instance Basic v2, soit environ 6,5 USD par jour pour l'ensemble de l'APIM.

## Composants

- **Utilisateurs et canaux :** la tour de contrôle, les agents de quai et les chauffeurs (application mobile), les destinataires et expéditeurs (page de suivi), le support, les partenaires (API) et les applications existantes.
- **Azure, notre application :**
  - trois **applications web**, une par frontière de confiance : `tour` (tour de contrôle, superviseurs, support ; Entra ID), `terrain` (chauffeurs et agents de quai, sur mobile ; Entra ID) et `suivi` (page publique, par numéro de suivi) ;
  - l'**API métier**, seule porte d'écriture : elle vérifie le jeton, le rôle et le droit sur le colis demandé, et tient le dossier de preuve et l'API partenaires ;
  - l'**APIM partagée** : porte d'entrée de toutes les API (jeton Entra, rôles, quotas) et AI gateway vers Foundry, décidée mais pas encore activée ;
  - le **moteur de décisions**, qui porte le registre des décisions et applique les règles et les seuils de la version active des paramètres ;
  - l'**optimiseur de tournées** ;
  - le **collecteur d'imprévus** et le **simulateur de flotte** ;
  - **Azure Maps**, pour les itinéraires et les heures d'arrivée ;
  - le **stockage des preuves** (photos, signatures).
- **Microsoft Foundry :**
  - **Microsoft-Decision-1.1** (tri, qualification, garde) ;
  - les **agents** gérés par Foundry Agent Service ;
  - le **modèle de langage** ;
  - **Foundry IQ** pour les documents ;
  - les **traces et évaluations**.
- **Microsoft Fabric :**
  - **Eventstream** et **Eventhouse** pour les positions des camions, conservées un jour ;
  - la **base SQL**, système de référence ;
  - **Fabric Apps** (Rayfin), le registre des paramètres versionnés, lu par l'API au nom de l'utilisateur connecté ;
  - l'élément **Fabric Maps** `r4t-tour-de-controle`, dont le rôle face à la carte du portail Tour reste à décider (action P1-10) ;
  - l'**agent de données** (Fabric IQ) ;
  - un **tableau de bord du SLA** (Power BI, tranche 5).
- **Externe et Microsoft 365 :** l'API d'imprévus des coachs, le site du client (SLA et barème), la boîte mail du client.
- **Transverse :** Entra ID, identités managées, coffre de clés, Application Insights.

## Les flux du fil d'or

1. **Prise en charge.** Le quai et les chauffeurs enregistrent scans, tentatives et preuves par l'application `terrain`. L'API écrit dans la base SQL et range les photos dans le stockage des preuves.
2. **Date limite.** L'API demande au moteur de décisions la date limite contractuelle (DEC-001) : une règle déterministe, sans modèle.
3. **Tournées.** Le moteur de décisions confie le plan de tournée à l'optimiseur, qui interroge Azure Maps (mode camion, trafic).
4. **Positions en direct.** Le simulateur de flotte envoie les positions des camions à Eventstream toutes les 30 secondes. Eventhouse les conserve, et l'API les lit pour la carte de la tour de contrôle.
5. **Imprévu.** Toutes les 2 minutes, le collecteur interroge l'API des coachs et enregistre chaque imprévu dans la base SQL, sans doublon. Le moteur de décisions le qualifie avec Microsoft-Decision-1.1 (DEC-004).
6. **Replanification.** L'agent « Tour de contrôle » explique l'impact et présente la replanification calculée par l'optimiseur. Elle n'est appliquée qu'après validation du responsable de la tour de contrôle.
7. **Information.** Les destinataires touchés reçoivent une nouvelle date et un choix (date ou point relais) par le canal simulé, jamais vers une adresse réelle.
8. **Réclamations.** Les mails sont lus par Work IQ. Microsoft-Decision-1.1 les trie (DEC-006), puis l'agent « Support » prépare une réponse fondée sur le dossier, Foundry IQ et l'agent de données. La garde (DEC-007) bloque toute promesse non autorisée.
9. **Applications existantes.** Elles continuent d'écrire dans la base SQL par leurs procédures.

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

## Les briques IQ : pour quels usages

| Brique | Usage | Repli |
|---|---|---|
| Work IQ | Lire les mails du client pour l'agent « Support » | Microsoft Graph |
| Fabric IQ (agent de données) | Répondre en langage naturel aux questions sur les colis, les tournées et le SLA | Vues SQL aux noms métier |
| Foundry IQ | Ancrer les agents dans les documents : SLA, barème, conventions, fiche camion | Index de recherche simple |

## Découpage des agents (Foundry Agent Service)

- **Agent « Tour de contrôle » :** analyse un imprévu qualifié, explique son impact et présente la replanification proposée par l'optimiseur. Ses outils lisent les tournées et les positions. Il propose ; il n'applique rien lui-même.
- **Agent « Support » :** prépare une réponse fondée sur le dossier du colis, Foundry IQ et l'agent de données. Chaque brouillon passe par la garde DEC-007.
- **Plus tard, agent « Réclamations » :** constitue le dossier d'avarie ou de perte.

**Validation humaine :** les actions sensibles (replanification, indemnité au-delà de 20 €, réponse bloquée par la garde) sont des outils de notre API, qui exige une approbation avant de les exécuter. Les traces de Foundry montrent ce que chaque agent a proposé ; le journal des décisions montre qui a validé.

## La fabrique

Spécification et critères d'acceptation, puis agents GitHub Copilot et HVE, tests d'acceptation en intégration continue, déploiement par Terraform, et journal des décisions. C'est la symétrie du récit : nous construisons comme R4T décide.

## Vérifications et écarts

Les vérifications de la première heure et les écarts à reporter dans la spécification sont suivis dans la liste unique d'[`exploitation.md`](exploitation.md) (§ 2), chacun avec son responsable. Le 16/12 :

- **Vérifié :** les accès à Foundry et à Microsoft-Decision-1.1. Eventstream, Eventhouse, Fabric Apps et le compte Azure Maps sont créés.
- **Encore ouvert :** l'accès aux mails (P1-13), la clé de l'API d'imprévus (P0-12), la latence de la carte (P1-11) et les écarts à reporter dans la spécification (P1-19).
