# Architecture technique — R4T Colis Express

> **Version 0.2 proposée — 15/12/2026.** Dérivée de l’[architecture 0.1](architecture.md) et de la [spécification 0.3.0](specification.md). Cette variante distingue le chemin minimal du démonstrateur et les extensions conditionnelles. Elle décrit une cible, pas un déploiement vérifié.

## Brief de passation — refaire le schéma

> **Consigne à transmettre :** pars du [schéma Draw.io de référence](architecture.drawio) et produis une version révisée, éditable, à partir de ce document. Conserve les acteurs, les intégrations métier et les choix de la version 0.1 qui ne sont pas remis en cause. Rends visibles les responsabilités et les flux ci-dessous ; ne présente pas les options comme déployées. Le livrable est un schéma, pas une modification du code ou de l’infrastructure.

| Vue à représenter | Flux et repères visuels attendus |
|---|---|
| **Connexion et accès** | Distinguer quai, chauffeurs, superviseur et support des expéditeurs, destinataires, sous-traitants et points relais. Montrer la connexion de l’application avec **Microsoft Entra ID** pour les internes et **B2B ou Entra External ID** selon le public externe. L’application appelle l’API avec un jeton ; l’API vérifie à la fois l’identité, le rôle et le droit sur le colis. Les clients et partenaires ne lisent pas directement SQL, Blob ou Redis. |
| **Données et actions métier** | Montrer **SQL Fabric** comme source de vérité, **Blob privé** pour les preuves, les identités managées entre services et **Key Vault** pour les secrets tiers. Préserver le lien des applications historiques vers leurs procédures. Distinguer une proposition de tournée, l’approbation humaine liée à sa version, puis l’application du plan et la notification simulée. |
| **Temps réel et cache** | Tracer le chemin court `simulateur → ingestion → dernière position SQL → API → carte interne`. Distinguer la voie cible `simulateur → Eventstream → consommateur → dernière position SQL` et la branche `Eventstream → Eventhouse` pour l’historique KQL. Le collecteur d’imprévus persiste et déduplique avant traitement. Réserver les pointillés à **Redis**, au push navigateur et aux intégrations conditionnelles ; ne pas placer Eventhouse ou Redis en passage obligé pour la carte. |
| **IA et sécurité des décisions** | Mails, documents, événements et photos passent par validation et minimisation. **Prompt Shields** s’applique aux textes et ne constitue pas un contrôle d’autorisation. Foundry classe et propose ; **OR-Tools** propose une tournée ; le moteur déterministe calcule le SLA et le barème. Montrer le retour des propositions à l’API, jamais une écriture directe du modèle dans SQL ou un envoi direct au client. |
| **Détection et investigation** | **Defender for Cloud** fournit posture et alertes selon couverture ; **Azure Monitor / Application Insights** fournit la télémétrie applicative expurgée ; **Microsoft Sentinel** centralise et corrèle les sources raccordées pour l’investigation. Montrer ces liens hors du parcours client, selon les connecteurs activés. |

**Critères de relecture :** on peut suivre sans ambiguïté une connexion, un scan de colis, un signal GPS, un imprévu jusqu’à la notification et une alerte jusqu’à Sentinel. Les flèches ont un sens explicite ; les chemins « démonstrateur », « cible Fabric » et « option après mesure » sont distingués. Le dessin ne contient ni données réelles ni secret.

## Choix techniques

| Sujet | Démonstrateur | Cible ou évolution conditionnelle |
|---|---|---|
| Application | Web, API Python, collecteur d’imprévus et simulateur sur **Azure Container Apps**. | Conserver une API métier commune et des identités distinctes pour les traitements. |
| Source de vérité | **SQL Database dans Fabric**, enrichie sans modifier les contrats des procédures existantes. | Vues métier pour Fabric IQ et le tableau de bord SLA Power BI. |
| Temps réel | Dernière position par camion dans SQL, lue en une requête groupée par rafraîchissement de carte. | **Eventstream** pour ingérer et distribuer le flux, **Eventhouse** pour l’historique KQL. Le chemin direct SQL reste un repli. |
| Cache | Pas de service de cache sur le chemin critique. Mesurer la latence de la page, le débit et la charge SQL. | **Azure Managed Redis** seulement si des lectures répétées restent le goulot après optimisation. Si le coût vient surtout du rafraîchissement de la carte, envisager SSE ou Azure Web PubSub. |
| Décisions | Règles déterministes pour le SLA et les indemnités ; **OR-Tools** pour proposer une tournée, **Azure Maps** pour les itinéraires et l’heure d’arrivée. | Agents **Microsoft Foundry** pour qualifier, expliquer et préparer des brouillons ; aucun droit de publier une tournée ou d’autoriser une indemnité. |
| Lecture des réclamations | Work IQ avec Microsoft Graph comme repli, selon les permissions ; rejeu contrôlé si l’accès à la boîte n’est pas prêt. | Foundry IQ pour les références documentaires et Fabric IQ pour des vues métier autorisées. |
| Infrastructure | Terraform du dépôt comme point de départ. Vérifier tenant, souscription et disponibilité régionale dans Sweden Central. | Vérifier le réseau privé et la couverture de Defender for Cloud ; connecter Microsoft Sentinel pour la corrélation des alertes si le tenant le permet. |

## Flux du fil d’or

1. **Prise en charge et preuve.** Le quai ou le chauffeur scanne le colis. L’API conserve l’heure effective, l’heure d’enregistrement, le lieu et la source ; les photos et signatures vont dans un stockage Blob privé. La chaîne de garde distingue un chargement, une tentative de remise et une remise effective.
2. **Date limite.** Le moteur applique le SLA versionné à l’événement de prise en charge qui fait foi, selon l’heure de Paris et le calendrier. Une date prévisionnelle n’est pas une date contractuelle. Si le début ou l’échéance ne peut pas être établi, afficher « SLA indéterminé ».
3. **Tournée initiale.** OR-Tools propose un plan. Le serveur vérifie séparément poids et volume à bord sur chaque tronçon, gabarit et contraintes connues d’empilage. Une capacité véhicule incohérente ne peut pas être utilisée pour déclarer le plan faisable.
4. **Positions et imprévus.** Le simulateur émet des positions marquées comme simulées. L’API reçoit les dernières positions pour la carte interne. Le collecteur interroge séparément l’API des coachs toutes les deux minutes et persiste les imprévus avant traitement.
5. **Replanification.** Foundry aide à qualifier l’imprévu ou à expliquer l’impact ; l’optimiseur propose une révision. L’API vérifie à nouveau les contraintes et applique uniquement une proposition dans la bonne version, approuvée par le superviseur habilité.
6. **Information.** Le suivi expose le dernier état confirmé et la prochaine action. Le destinataire reçoit la nouvelle date ou un choix de point relais, sur un canal simulé. Le journal conserve la décision, les preuves utilisées et son approbation.
7. **Non-remise, avarie ou réclamation.** Le dossier conserve le dernier détenteur confirmé, le motif et la prochaine action. Une photo peut signaler une avarie visible, sans établir l’état du contenu ou la responsabilité. Toute promesse financière suit une validation métier distincte.
8. **Applications existantes.** `CreationColis` et `SupportColis` conservent leurs procédures SQL. Ce chemin n’est pas un accès direct pour les partenaires ou les clients.

## Temps réel et cache

**Chemin minimal :** `simulateur → ingestion → dernière position SQL → API carte → navigateur`. L’ingestion ne remplace pas une position récente par un événement plus ancien. L’écran interroge l’API par lot ; commencer par un rafraîchissement de **3 à 5 s** et une émission simulée toutes les **15 s**, à ajuster aux mesures.

**Cible Fabric :** `simulateur → Eventstream → consommateur → dernière position SQL`. En parallèle, Eventstream alimente Eventhouse pour l’historique et l’analyse ; la carte ne dépend pas d’une requête historique KQL. Le chemin direct et le chemin Eventstream sont des voies alternatives d’ingestion. L’API des coachs reste une source interrogée : enregistrer chaque imprévu de manière durable avec un identifiant unique, puis autoriser un rejeu sans double replanification. Une indisponibilité dépassant la rétention de la source (**48 h**) doit être signalée.

| Mesure | Cible |
|---|---|
| Réception → affichage sur la carte | **Moins de 10 s** (`AC-031`). |
| Horodatage source → position affichée comme fraîche | **Moins de 30 s** (`NFR-014`). Après deux minutes sans position, afficher le créneau plutôt que l’heure estimée en direct. |
| Page de suivi | **Moins de 2 s** (`NFR-001`). Mesurer le p95 à chaud et à froid avant de décider d’un cache. |

Si Redis devient nécessaire, le placer **derrière l’API** : accès privé, TLS, identité managée, clés isolées par périmètre et type de vue, TTL court et invalidation après écriture métier. Vérifier les droits avant de servir une réponse en cache. Prévoir un retour borné vers SQL ; ne jamais y stocker les droits d’accès, preuves brutes, approbations ou données de déduplication.

## Sécurité dès la conception

| Frontière | Contrôle obligatoire ou condition d’activation |
|---|---|
| **Personnes → application → API** | **Microsoft Entra ID** pour les équipes internes (MFA selon la politique) ; **B2B ou Entra External ID** selon le public externe. L’application présente le jeton à l’API. Vérifier émetteur, audience, signature, expiration, rôle et droit sur **le colis demandé**, même avec un cache chaud. |
| **Services → données** | Identités managées propres aux services et droits minimaux ; Blob privé ; secrets tiers dans Key Vault. Restreindre les accès réseau et les sorties selon les capacités du tenant. L’accès Work IQ ou Graph reste limité à la boîte autorisée. |
| **Données externes → Foundry** | Mails, documents, événements et photos sont non fiables. Valider leur format, minimiser les données, retirer les métadonnées inutiles et utiliser **Prompt Shields** en défense complémentaire sur le texte. |
| **IA et optimiseur → action métier** | Outils et données limitées au périmètre autorisé. Foundry et OR-Tools proposent ; l’API valide les sorties, contrôle les contraintes et lie l’approbation humaine à la version exacte, non rejouable. La garde IA `DEC-007` peut bloquer un brouillon ; elle ne peut jamais autoriser son envoi. Réponses automatiques limitées à des messages prédéfinis et notifications simulées. |
| **Supervision** | **Defender for Cloud** évalue la posture et émet des alertes, selon les plans activés. **Azure Monitor / Application Insights** collecte la télémétrie applicative expurgée. **Microsoft Sentinel** centralise et corrèle les événements et alertes des sources raccordées pour l’investigation ; valider les connecteurs et l’espace de travail avant activation. Ces briques sont hors du chemin critique et ne remplacent pas les contrôles de l’API. |

## Données métier et décisions

| Décision | Données et limites |
|---|---|
| SLA (`DEC-001`) | Dimensions, origine réelle, distance, destination, calendrier et prise en charge. Le premier `EnTransit` n’est qu’une hypothèse pour le jeu historique ; ne pas en faire une preuve. |
| Indemnité (`DEC-002`) | Dépassement établi, exclusions, prix facturé, profil du client et contrat applicable. Le jeu initial n’identifie pas les grands comptes et le prix manque ; ne pas promettre un montant sans validation. |
| Chargement et replanification (`DEC-003`, `DEC-005`) | Dimensions mesurées, poids, capacité validée, créneaux, fragilité, empilage et arrimage. Voir l’[audit poids et volume](../.copilot-tracking/documentation/incoherences.md) pour les contradictions de la fiche véhicule. |
| Imprévu et suivi (`DEC-004`, `DEC-011`, `DEC-013`) | Qualifier l’événement, identifier les tournées touchées, recalculer l’heure estimée et informer les seuls acteurs concernés. |
| Réclamation et preuve (`DEC-006` à `DEC-009`, `DEC-012`) | Motif structuré, horodatage, détenteur et preuves minimisées. Une incohérence ou une preuve insuffisante passe au support humain ; aucune accusation ou décision d’indemnité par le modèle seul. |

## Fabrique et vérifications prioritaires

- **Accès à vérifier :** tenant et souscription, SQL Fabric et capacité F4, Eventstream/Eventhouse, Foundry et Microsoft-Decision-1.1 en Sweden Central, Work IQ ou Graph, Azure Maps et API des coachs.
- **Tests bloquants dans `rpi-plan` :** colis hors périmètre même depuis le cache, entrée non fiable sans effet métier, approbation de mauvaise version ou rejouée, tournée non conforme, imprévu dupliqué, notification de démo vers une adresse réelle et conservation des procédures historiques.
- **Séquence :** parcours complet avec prise en charge vérifiable, tournée, imprévu, supervision et notification simulée ; ensuite scénario complémentaire de non-remise ou d’avarie. Utiliser `rpi-refine` après le premier parcours pour simplifier les dépendances sans retirer les garanties.
