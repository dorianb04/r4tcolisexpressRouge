# Atelier de chargement : simulateur responsive

> Implémentation initiale du 15 décembre 2026. Simulation uniquement.
> Les seuils de la [politique saisonnière](regles-transport-saisonnier.md) restent des propositions.

## Ce qui fonctionne

L'application `terrain` permet de connecter un **profil de robot simulé**, récupérer 56 commandes fictives `COLIS-001` à `COLIS-056`, choisir un véhicule et une politique, optimiser un **chargement en trois dimensions**, comparer les deux périodes, estimer l'exposition conditionnelle SLA, consulter les exclusions, approuver une simulation et confirmer chaque chargement dans l'ordre. Les identifiants des plans archivés, y compris les anciens `DEMO-…`, ne sont pas renommés.

La vue 3D interactive représente les positions réelles `(x, y, z)` et les dimensions des colis. **Glisser à la souris ou au doigt** remplace les curseurs de rotation et d'élévation. La vue reçoit aussi le focus : flèches pour tourner, Échap ou « Vue initiale » pour réinitialiser. Un clic/toucher sans glisser sélectionne un colis ; un glissement ne le sélectionne pas. Le filtre de niveau est conservé. La caméra reste bornée à 10–80° horizontalement et 10–65° verticalement : le rendu des faces et des masques suppose cet octant positif, pas une rotation à 360°. Le geste est limité au camion ; défilement normal de la page en dehors, zoom tactile natif autorisé. Le camion est rendu en SVG, sans WebGL ; le fond cartographique de l'onglet Trajet utilise séparément le SDK Azure Maps.

Le **toggle Courante / Sensible en haut** est l'unique sélecteur de période, toujours visible. Il recalcule le même lot et change réellement le plan 3D ; après approbation il est verrouillé. Les panneaux des quatre contrôles et de comparaison des deux objectifs sont retirés de l'interface, pas les règles côté serveur.

**Navigation commune :** depuis le portail habilité, « Ouvrir l'Atelier » reste
dans le même onglet et affiche un retour au portail dans l'Atelier. Aucun jeton
ni dossier colis n'est transmis : les sessions restent propres à chaque origine
et une reconnexion peut être nécessaire. Le retour avertit si le lot n'a pas
encore été calculé. Un plan calculé est enregistré côté serveur ; conserver son
adresse permet de le reprendre après connexion, sous contrôle de propriété.
Les recalculs et nouveaux lots conservent le chemin de retour. L'écran explique
le prérequis du calcul et distingue le lot de simulation du colis métier ouvert
dans le portail ; le CO₂ affiché reste une estimation de ce chargement.

Après calcul, la préparation se replie pour mettre en premier les **quatre indicateurs**, le **camion 3D**, le **déchargement regroupé par client/arrêt**, puis l'approbation et le prochain chargement. Réglages du superviseur, détail SLA, séquence de chargement, exclusions et journal se déplient à la demande ; seuls les blocages à traiter restent affichés sans ouvrir ces détails. Le report et la date de prochaine présentation ne sont plus des champs opérateur. Les explications prospectives sur l'IA sont retirées de l'écran.

Le remplissage mesure le **volume occupé en m³ divisé par le volume utile du véhicule** ; la surface au sol n'est plus l'indicateur principal.

Un lien de plan permet de retrouver son état après rechargement. L'API vérifie à nouveau l'identité et la propriété du plan à chaque accès. Le changement de profil ou de politique invalide le résultat affiché ; un plan approuvé ne peut plus être modifié dans l'interface. Un nouveau scénario crée un autre plan.

La connexion au robot est une sélection de profil, **pas une connexion réseau à un équipement**. Aucun mouvement physique, notification client ou engagement de dépense n'est envoyé.

## Architecture

**Intégration du 16 décembre :** le module de chargement reste indépendant du démonstrateur colis et de l'API IA présents sur `main`. Les Dockerfiles par défaut `src/api/Dockerfile` et `src/terrain/Dockerfile` conservent leurs hôtes existants. Les images autonomes de cet atelier se construisent avec `Dockerfile.loading` dans ces deux répertoires ; elles ne sont pas activées par la CD générale. Les commandes locales ci-dessous continuent de fonctionner.

Le compte Azure Maps, l'APIM partagée et l'environnement Container Apps existent déjà. Avant activation cloud de l'atelier : décider de son hébergement sans remplacer `ca-api` (réservé à l'IA), déclarer son exposition APIM et raccorder l'état canonique de l'infrastructure. Pour la démo, la connexion utilisateur réutilise le service Identity login/mot de passe développé pour les applications colis ; aucune nouvelle base de comptes ni fournisseur concurrent. Ne pas appliquer une racine dont l'état ne contient qu'une partie des ressources existantes. Une proposition de chargement simulée ne valide jamais le mouvement physique des colis des API Operations.

```mermaid
flowchart LR
    U[Mobile ou ordinateur] --> W[terrain : React / nginx]
    W -->|Session temporaire ou jeton Entra| A[api : FastAPI]
    A --> R[Règles et placement déterministes]
    A -->|Identité managée, TLS| D[(SQL Fabric : tables de simulation)]
    A --> I[Identity partagé : comptes temporaires de démo]
    U -. option Entra .-> E[Microsoft Entra : connexion et consentement]
```

- `src/terrain` : React, TypeScript, Vite, MSAL ; aucun secret embarqué, sessions en mémoire uniquement.
- `src/api/app/planner.py` : règles saisonnières et heuristique de placement bornée à 100 colis.
- `src/api/app/packing.py` : géométrie 3D, orientations, supports, charges cumulées et séquences de chargement et déchargement.
- `src/api/app/sla.py` : exposition pédagogique conditionnelle aux remboursements de transport, sans décision d'indemnisation.
- `src/api/app/store.py` : stockage transactionnel, versions, affectation unique des colis et cumul budgétaire dépôt/journée.
- `src/api/app/auth.py` : introspection des sessions du service partagé en mode `password`, ou validation Entra optionnelle ; rôle superviseur vérifié côté serveur.
- `src/api/schema.sql` : quatre tables de simulation et deux vues de lecture dans SQL Fabric.
- `src/api/app/fixtures.py` : générateur partagé de commandes et coordonnées explicitement fictives.
- `tools/seed_loading_simulation.py` : préparation transactionnelle et rejouable du lot SQL, sans exécution implicite.
- Aucun besoin supplémentaire de Foundry, AI Search, IoT Hub, AKS ou de compte Azure Maps ; le compte Maps existant est réutilisé.

Le registre Rayfin existant reste une cible d'intégration : cette version utilise une politique serveur versionnée, mais ne lit ni ne modifie encore les paramètres dans Rayfin.

## Règles effectivement appliquées

| Domaine | Comportement |
|---|---|
| Admissibilité | Disponibilité physique, blocage avarie, poids et gabarit du robot, compatibilité du préhenseur avec les fragiles. |
| Véhicule | Contenance dans les trois axes, absence d'intersection 3D, charge utile et hauteur cumulée. Deux colis peuvent partager une projection au sol à des hauteurs différentes. |
| Rotation | Rotation horizontale si `can_rotate` ; permutations verticales uniquement avec `can_tilt` explicite. Un colis basculé ne porte aucune charge : la capacité de sa paroi latérale n'est pas certifiée par cette autorisation. |
| Empilage | Support de 100 % de l'empreinte, sans porte-à-faux. Chaque support doit être non fragile, `stackable` et avoir une charge admissible déclarée. Sans déclaration, aucun empilage au-dessus. Un fragile peut être placé au sommet, jamais servir de support. |
| Charges cumulées | Chaque ancêtre supportant reçoit conservativement toute la masse ajoutée, même lorsqu'un colis repose sur plusieurs supports. Un ancêtre commun est compté une seule fois. Masses arrondies au gramme supérieur et capacités au gramme inférieur. |
| Priorités | P1 si échéance à J ou passée, ou strictement avant la prochaine présentation du planning fourni. P2 si une occasion déclarée est menacée selon le même horizon ; P3 pour les reports. Exclusion P1/P2 ou avec deux reports : validation bloquée. Date de prochaine présentation absente du planning : calcul possible, validation bloquée, sans date de remplacement inventée. |
| Saison | Comparaison lexicographique des engagements protégés, puis en mode sensible : nombre de colis, volume et recette ; en mode courant : recette puis volume et nombre. Les coûts étant fixes dans une simulation, comparer les recettes revient à comparer les marges fictives. Le volume ne peut pas évincer un engagement protégé trouvé dans une autre solution candidate. |
| Budget | Une seule enveloppe commune dépôt/journée, conformément au périmètre de la politique saisonnière : aucun second plafond par scénario ou pourcentage par véhicule. Référence, plafond en euros et politique fixés à l'ouverture par le superviseur. Suppléments réservés atomiquement, cumulés entre plans et utilisateurs ; pas de remise à zéro par replanification. Enveloppe partagée obligatoire, même à supplément nul. |
| Accessibilité | Extraction droite par les portes arrière, dans l'ordre des arrêts fournis, sans déplacer un colis d'un arrêt suivant. Un support ne peut partir avant un colis qu'il porte. Les placements incompatibles sont écartés ; la séquence de déchargement est exposée. |
| Exécution | Supports avant colis supérieurs, fond avant colis obstruant l'accès. Approbation nécessaire, contrôle de l'ordre, rejet des versions périmées. Une clé primaire globale réserve chaque colis pour un seul plan ; les scénarios non approuvés ne réservent rien. Plan, réservations, budget et journal sont validés ou annulés ensemble. |

L'optimiseur compare 32 constructions déterministes par points extrêmes : quatre ordres, leurs variantes par arrêts inversés, deux préférences de placement (compacte ou par couches basses) et deux directions de remplissage. Des points adossés aux portes ou aux faces existantes permettent de préserver l'accès aux premiers arrêts. Il conserve le meilleur résultat selon l'objectif saisonnier, avec comme dernier départage une moindre surface au sol utilisée. Une référence sans empilage, soumise aux mêmes contraintes d'accès, reste une solution candidate ; ce n'est pas une borne optimale 2D.

Le lot fictif combine six engagements protégés de 80 × 60 × 60 cm, douze colis de 80 × 60 × 80 cm à recette plus élevée et trente-six petits colis de 60 × 40 × 40 cm. Deux autres colis sont indisponibles ou bloqués pour avarie. Les capacités d'empilage sont déclarées ; `COLIS-005`, fragile, ne sert jamais de support. Le premier colis est déjà en retard, les deuxième et troisième sont à échéance, le quatrième est dû au plus tard à J+1, avant le prochain passage du calendrier fourni : c'est son dernier départ utile. Le cinquième a une occasion confirmée et le sixième deux reports.

L'API du lot fournit aussi `service_date`, `next_presentation_date` et `planning_source: fictitious-calendar`. Le **calendrier fictif explicite** prévoit des tournées de suivi lundi, mercredi et vendredi, avec fermeture de ce dépôt fictif le 25 décembre et le 1er janvier. Il n'est ni un calendrier national applicable à tous les transporteurs, ni une vérification des créneaux, ressources ou temps de trajet. Le prochain passage peut donc être J+1, J+3, J+5, etc., jamais un report J+2 caché. Le lot place ses autres échéances après ce passage pour montrer l'arbitrage du flux non prioritaire. Aucune échéance d'un plan enregistré n'est déplacée. Ces dates ne sont pas choisies dans l'interface et ne sont pas annoncées comme issues d'un optimiseur routier.

### Comparer deux périodes sans changer les contraintes

Chaque proposition calcule les deux politiques sur **exactement la même requête**, à l'exception de `mode`. Les résumés persistés comprennent nombre, volume, marge avant SLA, exposition conditionnelle, blocages et identifiants propres à chaque période. Le résultat complet reste celui de la période choisie. Changer le toggle **Courante / Sensible** crée une nouvelle proposition avec le même lot et les mêmes paramètres, pas une simple recoloration du plan. Le plan antérieur reste consultable par son lien. Aucun tableau comparatif supplémentaire n'encombre l'écran. Après approbation, le toggle est verrouillé : démarrer un nouveau scénario.

Avec Atlas, le fourgon, un supplément nul et un calendrier mercredi/vendredi, le lot pédagogique permet la comparaison suivante :

| Indicateur | Période sensible | Période courante |
|---|---:|---:|
| Colis retenus | 30 | 22 |
| Volume chargé | 4,608 m³ / 53,3 % | 6,720 m³ / 77,8 % |
| Marge fictive **avant SLA** | 176 € | 432 € |
| Plafond prudent SLA du scénario | ≤ 15 € | ≤ 15 € |
| Part connue | 5 € | 5 € |
| Dont colis retenus déjà en retard | 5 € | 5 € |
| Dont non retenus | ≤ 10 € : 2 dates inconnues | ≤ 10 € : 2 dates inconnues |

Les six engagements protégés sont retenus dans les deux cas, sans blocage du plan géométrique. L'ouverture de l'enveloppe et l'absence de réservations concurrentes restent nécessaires pour approuver. Le mode sensible conserve davantage de petits colis ; le courant davantage de recettes. Le volume laissé libre peut être nécessaire au modèle conservateur de déchargement, ou provenir des limites de recherche de l'heuristique : ce n'est pas une preuve d'optimum.

Les anciens résultats 46/34 colis et 165/63 € ne sont plus les résultats du nouveau lot sous les nouvelles contraintes. Ils restent archivés, pas réécrits. Une exposition monétaire plus élevée peut néanmoins accompagner moins de retards lorsque les prix et taux diffèrent ; elle n'est pas assimilée à un coût attendu dans l'objectif. Le toggle montre toujours le résultat réel, y compris si les deux modes trouvent la même sélection.

Les nouveaux résultats portent `packing_version: 3d-v1` et `policy_version: seasonal-draft-0.3`. Les anciens plans 2D ou calculés sous une politique antérieure restent consultables, mais l'API refuse leur approbation et leur chargement : nouveau calcul obligatoire. Un ancien plan 3D approuvé peut toujours être annulé **avant son premier chargement**, afin de libérer ses réservations et son supplément sans les bloquer lors du changement de politique. Aucune conversion ni conformité rétrospective n'est inventée.

### Démontrer les quatre garde-fous

Les quatre garde-fous restent actifs côté serveur sans panneau récapitulatif. **« Arbitrage nécessaire »** affiche uniquement les motifs qui bloquent la validation, avec le cumul projeté et le plafond si le budget est concerné. **« Revérifier les blocages »** relit l'état partagé. Cliquer sur un colis, dans le camion ou le déchargement, montre sa priorité expliquée et son arrêt.

1. **Dernier départ utile :** récupérer le lot avec son calendrier, puis calculer. `COLIS-004` est P1 dans les deux politiques, avant son dernier passage utile. Dans les tests API, retirer `next_presentation_date` bloque la validation et affiche le planning manquant : aucune saisie robot n'est proposée pour combler ce manque ; l'adaptateur amont doit fournir un planning. Le navigateur couvre aussi l'import d'un lot sans cette date.
2. **Accès au premier client :** observer le déchargement, affiché directement à côté ou au-dessous du camion. Les premiers arrêts sortent avant les suivants, les colis supérieurs avant leurs supports. La simulation ne s'autorise pas à sortir temporairement les colis des autres clients.
3. **Unicité :** ouvrir l'enveloppe du dépôt/jour, approuver un plan, puis calculer une autre proposition sur le même lot. Le blocage signale les colis déjà affectés et empêche la seconde approbation, y compris depuis un autre utilisateur. Une simple comparaison n'effectue aucune réservation.
4. **Cumul :** ouvrir **« Réglages du superviseur »**, proposer +40 € dans une enveloppe sensible de référence 200 €, plafonnée à 50 €, et approuver. Choisir « Nouveau scénario », puis **« Nouveau lot distinct »** : nouveaux identifiants fictifs, mêmes caractéristiques et calendrier. Garder le même dépôt/jour et +40 €, puis calculer. Aucun conflit de colis, mais le blocage budgétaire affiche 80 € projetés : 40 + 40 dépasse 50. Une référence ou un plafond différents ne peuvent pas rouvrir cette même journée ni effacer le cumul.

**Annulation sûre :** le superviseur peut annuler un plan proposé ou approuvé avant le premier chargement. La réservation et le supplément associé sont libérés ensemble et l'événement est journalisé. Après le premier chargement, l'annulation est refusée ; l'affectation reste conservée après fin de simulation. Créer un nouveau scénario n'annule rien. Les cas de concurrence et d'annulation sont couverts par les tests d'acceptation.

Le champ `execution` contient l'état partagé **courant**, séparé de `request` et `result` persistés. Il peut évoluer à la relecture d'un plan si un autre plan a été approuvé. Le serveur ne se fie jamais à une ancienne lecture du navigateur : mise à jour budgétaire conditionnelle et unicité SQL sont réappliquées dans la transaction d'approbation.

### Un budget journalier, pas deux plafonds concurrents

Le **plafond partagé de la journée** est le supplément maximal de l'ensemble des plans du dépôt, pas une somme remise à disposition à chaque véhicule. Limite = `min(plafond journalier en euros, référence journalière × 10 % ou 25 %)`. Référence, plafond et politique sont fixés par le superviseur via `POST /api/budgets`, pour la clé `(depot_id, service_date)`, et ne sont pas modifiables par les propositions suivantes. `GET /api/budgets/{depot_id}/{service_date}` expose limite, cumul et reste.

Le **surcoût simulé de la solution** (`additional_cost_cents`) est le supplément ajouté à son forfait véhicule. Avec un véhicule à 200 € et un supplément de 10 €, le coût simulé est 210 €. Ce supplément de 10 € consomme l'enveloppe du dépôt à l'approbation. La marge avant SLA vaut recette des seuls colis retenus − coût total. Ces montants restent dans les réglages du superviseur, pas des commandes du robot ; le surcoût est une donnée pédagogique tant qu'aucun devis de renfort/itinéraire ne le fournit.

Le cumul réserve les suppléments des plans approuvés, chargement commencé ou terminé ; il ne double-compte pas la relecture d'un plan déjà approuvé. L'ancien `extra_budget_cents` est supprimé des nouvelles requêtes, et les pourcentages ne sont plus réappliqués individuellement au coût de chaque camion : la politique source les définit explicitement **par dépôt/journée**. Aucune autorisation exceptionnelle à +40 % n'est ajoutée ; le plafond automatique journalier reste +10 %/+25 %. Le forfait inclut les arrêts. Aucun montant ne crée un camion, ne réserve un renfort ni n'engage une dépense réelle.

### Chargement et tournée : deux moteurs coordonnés

Les [choix d'architecture existants](architecture.md) prévoient **OR-Tools en Python pour les tournées** et **Azure Maps pour les itinéraires et temps de trajet** (DEC-003/DEC-013). Pas de nouvelle pile ni deux IA autonomes à introduire. L'optimiseur de tournée doit proposer ordre des arrêts et heures faisables ; le placement 3D doit vérifier contenance et extraction dans cet ordre. Une incompatibilité doit retourner une contrainte au planificateur, qui réessaie dans un temps borné. Aucun résultat n'est approuvable comme tournée réelle sur le seul remplissage 3D.

**OR-Tools n'est pas encore raccordé.** L'onglet **Trajet** réutilise désormais l'adaptateur Azure Maps du dépôt : clients du seul chargement retenu, départ et retour au dépôt, ordre des arrêts conservé. Un clic explicite demande le trajet routier en mode camion ; aucun appel de routage payant n'est déclenché par le calcul 3D ou le toggle saisonnier. La durée affichée est une estimation de conduite du fournisseur, pas une heure de livraison, et ne comprend ni déchargement ni pauses.

La carte porte une petite fiche à chaque point fourni : dépôt, numéro d'arrêt, client, nombre de colis retenus et poids. Un clic ou un toucher ouvre le détail des colis de cet arrêt dans l'ordre de déchargement : identifiant, dimensions chargées, poids, échéance et fragilité. Les colis exclus n'y figurent pas. « Tracer le parcours » déclenche explicitement le calcul Azure Maps ; « Voir toute la tournée » recadre les points et le tracé disponible. Les fiches sont accessibles au clavier, Échap ferme le détail, et le manifeste sous la carte permet de consulter les mêmes informations si le fond est indisponible. Aucun point ou segment de remplacement n'est inventé ; les coordonnées, le plan et ses décisions ne sont pas modifiés.

Recette UI isolée depuis `src\terrain` : `npm run build`, puis `npm run test:e2e -- --config playwright.route-map.config.ts`. Les assets compilés et les réponses de test sont servis en mémoire dans le navigateur, sans serveur localhost, base de données ou compte Azure. Seul le rendu SDK est doublé pour cette recette ; le succès de ces tests ne prouve pas l'accès au vrai fond ou au service de routage, à vérifier sur l'application Azure après déploiement.

Le fond cartographique nécessite `AZURE_MAPS_CLIENT_ID`, l'identifiant unique du compte Maps existant, et le rôle **Azure Maps Data Reader** pour l'identité de service au périmètre de ce compte. Le navigateur obtient un jeton via `GET /api/maps-token`, lui-même protégé par l'authentification de l'atelier ; aucune clé Maps n'est activée ou distribuée. Le SDK est verrouillé et servi par npm, sans script CDN. La CSP autorise uniquement les domaines Maps nécessaires, les workers `blob:` et les attributs de style du rendu ; pas de script inline. L'autorisation SDK nommée `anonymous` correspond ici au fournisseur de jeton personnalisé, pas à une API ouverte.

Sans configuration ou en cas d'erreur, l'interface indique l'indisponibilité : aucun trait droit n'est présenté comme un itinéraire routier et aucune durée de remplacement n'est inventée. Les plans archivés sans coordonnées restent intacts et demandent l'import d'un nouveau lot. Le calcul de trajet vérifie la propriété du plan et ne modifie ni chargement, ni SLA, ni approbation.

Il manque encore les destinations métier géocodées, matrices et optimisation de l'ordre, créneaux et durées d'arrêt, horaires chauffeur, gabarits **extérieurs** du camion, disponibilités camion/robot et paramètres calendaires versionnés de Rayfin. Les dimensions intérieures de la soute ne sont pas utilisées comme limites de passage routier. Le calendrier fictif ne certifie donc toujours ni faisabilité routière, ni capacité du prochain départ, ni présence client.

**Suite convenue :** finir le raccordement avec l'heuristique multi-contraintes actuelle, puis comparer un solveur alternatif sur les mêmes scénarios pour mesurer son intérêt avant tout remplacement. Aucune IA générative n'est nécessaire pour ces calculs.

### Lot de simulation dans Fabric

Le 16 décembre 2026, le lot immuable `PARIS-20261217-V1` a été enregistré dans la base SQL Fabric **R4TColisExpress** existante : **56 colis, 8 points dont le dépôt**, tous fictifs. Il n'est pas extrait des clients réels. Les tables métier sont inchangées ; les dimensions, taux SLA, calendrier et coordonnées sont des hypothèses de démonstration explicites.

Les quatre tables sont `dbo.TransportSimulationLots`, `dbo.TransportSimulationPlans`, `dbo.TransportSimulationDailyBudgets` et `dbo.TransportSimulationReservations`. Les vues `dbo.TransportSimulationOrders` et `dbo.TransportSimulationStops` exposent les lignes du JSON du lot pour inspection SQL sans dupliquer les données sources. Le lot est inséré uniquement s'il est absent ; une version existante différente provoque une erreur, jamais un écrasement.

Préparer puis appliquer explicitement sous une identité de déploiement autorisée :

```powershell
python tools\seed_loading_simulation.py --service-date 2026-12-17 --output "$env:TEMP\r4t-loading-seed.sql"
sqlcmd -S "<serveur OLTP Fabric>,1433" -d "<base SQL Fabric>" --authentication-method ActiveDirectoryAzCli -b -i "$env:TEMP\r4t-loading-seed.sql"
```

Le script exécute schéma et insertion dans une transaction puis relit les comptages. Il ne modifie aucun objet métier, n'ouvre aucune enveloppe et n'approuve aucun plan. Les profils robot/véhicule restent le catalogue serveur versionné, pas des capacités certifiées des camions métier existants.

Pour lire ce lot en service : `R4T_SIMULATION_ORDERS_SOURCE=fabric`, `R4T_SIMULATION_LOT_ID=PARIS-20261217-V1` et `R4T_SIMULATION_DB_URL` vers cette même base SQL, avec l'identité managée autorisée. Un lot absent ou invalide bloque le démarrage ou l'import ; aucun repli sur le générateur. L'option « Nouveau lot distinct » clone les identifiants en mémoire, sans modifier la source SQL. Le mode local reste explicitement `generated` sur SQLite : **la prévisualisation locale n'est pas annoncée comme une lecture live de Fabric**.

L'activation cloud reste bloquée par la reconstitution de l'état Terraform et la composition de l'atelier à valider. La connexion utilisateur Entra n'est plus un prérequis pour cette démo : elle est remplacée par le service Identity partagé lorsqu'il est disponible et raccordé. L'accès technique à Fabric/Maps reste assuré séparément par identité managée. Aucun Container App ou service Azure supplémentaire n'a été créé pour contourner ces prérequis.

### Exposition conditionnelle SLA, pas indemnité due

Le report manuel et le défaut de deux jours sont supprimés (`deferral_days` refusé dans les nouvelles requêtes). Le calcul `conditional-indemnity-v3` prend la date de service pour les retenus et la prochaine présentation du planning fourni pour les autres colis **admissibles**. Sans date fournie, ou pour un colis indisponible, en avarie ou incompatible avec le robot, date, retard et montant exact restent inconnus. Ces valeurs nulles et `unknown_delivery` restent dans l'API : aucun retard ou taux client n'est inventé. Le calendrier fictif ne garantit ni livraison, ni résolution d'avarie, ni capacité future. Les délais contractuels en jours ouvrés ne sont pas recalculés.

Pour afficher un chiffre exploitable dans la démo, `scenario_ceiling_cents` fournit un **plafond prudent du scénario** : montants calculés pour les retards datables + remboursement maximal applicable aux lignes incertaines. Date inconnue : prix × taux déclaré. Taux absent : prix × 100 %, maximum du barème de simulation, sans affecter ce taux au client. Les sous-totaux `selected_ceiling_cents`/`deferred_ceiling_cents` et chaque ligne `ceiling_cents`/`ceiling_rate_percent` rendent la décomposition vérifiable. La carte et les lignes incertaines affichent **≤ montant**, avec « Plafond prudent » et la part calculée, pas « Non chiffrable ». Exemple du lot : 5 € pour le colis déjà en retard + au plus 5 € par colis indisponible/avarié = **≤ 15 €**, dont 5 € calculés.

Cette borne concerne les remboursements de transport **dans ce scénario**, en conservant les dates du planning pour les autres colis. Ce n'est pas une borne universelle couvrant des retards futurs imprévus, dommages, réputation ou coûts opérationnels ; ni une probabilité, une indemnité certaine ou une autorisation de paiement. La présence d'un plafond ne supprime aucun blocage d'approbation.

Un colis contribue seulement si sa date supposée est **strictement postérieure** à l'échéance fournie. Un colis retenu déjà en retard contribue donc aussi. Pour chaque colis concerné :

`exposition en centimes = arrondi au plus proche (prix de transport fourni en centimes × taux déclaré / 100)`, demi-centime arrondi vers le haut.

Les taux autorisés sont 25, 50, 75 ou 100 %. La recette fournie sert ici de base de prix de transport ; aucun tarif n'est déduit des dimensions ou du profil supposé. Les lignes montrent identifiant, décision, échéance, date du planning ou « inconnue », jours de retard, prix, taux et montant/plafond. La somme couvre **tout le lot**, avec sous-totaux retenus et non retenus, une seule fois par colis. Les montants exacts `potential_loss_cents`, `selected_loss_cents` et `deferred_loss_cents` restent nulls lorsqu'une donnée manque, distincts des plafonds numériques : jamais un faux zéro. `at_risk` compte les retards datables ; `unknown_delivery` compte séparément les dates inconnues, sans les qualifier arbitrairement de retard. Sans retard **ni date inconnue**, le total et le plafond calculés valent zéro.

La [spécification métier, DEC-002 et AC-014 à AC-018](specification.md) reste la source métier : profils clients, exclusions, recevabilité et date de réclamation conditionnent une indemnisation réelle. Par exemple, 25 % entre particuliers, 50 % entreprise vers particulier et 100 % grand compte désigné ne constituent pas une affectation automatique des clients du simulateur ; les taux ne se cumulent pas. Une indemnisation réelle supérieure à 20 € exige une validation humaine. Cette estimation n'exécute **aucun paiement**, ne décide pas d'une indemnité et n'implémente pas DEC-002 dans son ensemble.

Absence d'exclusion SLA et réclamation recevable sont des **hypothèses explicites**, pas des vérifications effectuées. Aucune probabilité de retard n'est inventée : cette exposition n'est ni une perte attendue ni une déduction automatique de marge. Aucune recette des colis exclus n'est soustraite une seconde fois.

Les plans archivés sans champs SLA ou comparaison affichent « non calculé / recalcul nécessaire », sans reconstituer des chiffres. Les plans avec SLA v1 gardent leur ancien montant et leur ancien report, explicitement signalés dans le détail, sans recalcul rétroactif. Les versions v1/v2 sans plafond stocké montrent uniquement leur part calculée, indiquée comme partielle : nouveau calcul requis pour un plafond v3. Les données, montants et séquences archivés ne sont pas réécrits.

Les profils véhicules sont **fictifs**, pas une certification des capacités d'un modèle commercial.

### Écart avec les données Fabric existantes

L'aperçu local utilise SQLite et des hypothèses fictives, **pas un adaptateur Fabric actif**. L'inventaire Fabric en lecture seule communiqué le 15 décembre 2026 recense 4 302 lignes `Colis`, 22 `Camions`, 1 053 `TypologieClients` et la vue `dbo.v_TarificationColis`. La typologie client existe ; sa complétude contractuelle/SLA n'est pas vérifiée.

Les colonnes actuelles de `Camions` (`Id`, `C03`, `C02`, `EntrepotRattachementId`) ne fournissent pas volume, charge utile ni limites robot. Les dimensions `C08`–`C10` et le poids `C11` de `Colis` existent, sans champs constatés de fragilité, empilage, charge supportée, rotation ou échéance contractuelle.

La vue tarifaire existante retourne petit colis France 5 €, gros colis France le poids positif `C11` exprimé en euros, et international 20 €. Cela diffère des exemples tarifaires illustratifs de la spécification. Les recettes et taux du présent lot sont donc **fictifs**, ni tarifs live ni pénalités réellement applicables. Un contrat de données validé reste requis avant branchement ; le simulateur ne modifie aucune table métier ou règle source.

### Destinations du démonstrateur : France

Tous les colis du démonstrateur sont destinés à la France. Cette convention porte sur les données de livraison, pas sur la région Azure d'hébergement, et ne supprime pas les cas internationaux du moteur contractuel.

L'audit du jeu Fabric existant a identifié 4 202 destinations françaises et 100 destinations étrangères **explicitement fictives**, identifiants `3201` à `3300`. La correction dédiée est `infra/fabric/migrations/003_destinations_france.sql`. Elle remplace ensemble rue, code postal, ville et pays par des destinations françaises fictives. Elle ne modifie ni identifiants, destinataires, dimensions, statuts, historiques ni remboursements. Les noms de rues restent volontairement fictifs : ce ne sont pas des adresses géocodées ou utilisables pour une livraison réelle.

La correction vérifie aussi l'absence de tournée liée : elle refuse de laisser une étape de livraison incohérente. Un colis étranger non reconnu comme l'une des fixtures auditées bloque la transaction, plutôt que d'être francisé aveuglément. Aucun compte, service ou schéma supplémentaire n'est créé.

Le barème de `v_TarificationColis` dépend du pays : les estimations de coût total et annuel des 50 expéditeurs concernés dans `TypologieClients` sont donc recalculées dans la même transaction, selon la formule existante, avec mise à jour de leur date de calcul. Comptages, période d'observation, statut source et classification client sont conservés ; un franchissement du seuil grand compte bloque la correction pour revue humaine. Ce sont des estimations de démonstration, pas des factures ou paiements.

Depuis la racine du dépôt, sur la base de développement Fabric existante, avec l'identité de maintenance autorisée :

```powershell
sqlcmd -S $server -d 'R4TColisExpress-45abf7f0-e176-4309-be92-2fb2b7bd6ddb' --authentication-method ActiveDirectoryAzCli -b -v CommitChanges=0 -i 'infra\fabric\migrations\003_destinations_france.sql'
sqlcmd -S $server -d 'R4TColisExpress-45abf7f0-e176-4309-be92-2fb2b7bd6ddb' --authentication-method ActiveDirectoryAzCli -b -v CommitChanges=1 -i 'infra\fabric\migrations\003_destinations_france.sql'
```

Le premier appel calcule puis **annule** la transaction. Le second persiste la correction. Conserver la sortie du second appel : elle contient les adresses et estimations avant modification. Une réexécution après succès doit annoncer zéro correction et zéro estimation recalculée. La base cible est vérifiée dans le script.

Résultat constaté sur le jeu audité après application et relecture : **4 302 colis destinés à la France**, 22 camions et 1 053 typologies conservés. Les 100 adresses et 50 estimations concernées ont été corrigées ; le barème total estimé de ces 100 colis passe de 2 000,00 € à 988,53 €. La seconde exécution ne modifie aucune ligne. Aucun montant de remboursement ni aucune facture n'est modifié.

Les données locales déjà initialisées utilisent un parcours à **Tours** ; `r4t_parcel` ne stocke actuellement pas d'adresse postale, et l'import depuis `Colis` ne recopie donc aucune adresse étrangère. Il n'y a pas de migration SQLite à appliquer ni de base d'authentification à dupliquer. Les huit points du chargement sont déjà à **Paris** : ni le lot Fabric immuable `PARIS-20261217-V1`, ni les plans enregistrés ou leurs coordonnées ne sont réécrits. Toute future importation d'adresses doit reprendre la destination française corrigée de `Colis.C15` à `C18`, sans inventer des coordonnées à partir d'une simple ville.

## Limites à ne pas masquer

- Heuristique 3D bornée : aucune preuve d'optimum global. Elle peut manquer une combinaison réalisable et ne réessaie pas tous les espaces ou ordres possibles. Les colis sont des parallélépipèdes rigides à faces alignées, pas des formes irrégulières.
- Le nombre de colis sélectionnés est un indicateur de simulation, pas une prédiction des remises réussies : la disponibilité client n'est pas encore modélisée.
- Aucun calcul d'essieux, centre de gravité, arrimage, ouverture des portes ou trajectoire sans collision du bras.
- L'origine `x = 0` est côté cabine, les portes sont à `x = longueur`. L'accès est vérifié selon un modèle conservateur d'extraction droite et les arrêts fournis ; ni les dimensions de l'ouverture réelle, ni la préhension, ni les manœuvres du bras ne sont certifiées. Aucun départ réel n'est autorisé.
- Les coordonnées sont fictives. Le trajet Azure Maps, lorsqu'il est authentifié et disponible, n'optimise pas l'ordre des arrêts et ne prouve ni présence du destinataire, ni respect des créneaux ou SLA.
- Les coûts et données sont fictifs. L'ordre des recettes n'est pas un calcul complet de rentabilité marginale.
- L'heure de clôture et le calendrier annuel ne sont pas automatisés : le lot de démonstration représente un instantané disponible et le mode est choisi explicitement.
- Les réservations et le budget sont partagés dans la base de simulation. Le raccordement au stock et aux engagements financiers réels, la réservation de renforts et les autorisations exceptionnelles restent à intégrer avant un usage opérationnel.
- Les approbations sont limitées aux plans du même utilisateur disposant du rôle superviseur ; pas encore de délégation ni de file d'approbation partagée.
- Interface responsive, mais pas de synchronisation hors connexion, scanner caméra ou pilotage robotique réel.

## Lancement local sous Windows

Prérequis : Python 3.12 et Node.js 22 récent, avec npm disponibles dans le terminal.

Depuis la racine du dépôt, première préparation :

```powershell
python -m venv .venv
& .\.venv\Scripts\python.exe -m pip install -r tests\requirements.txt
Push-Location src\terrain
npm ci --ignore-scripts
Pop-Location
```

Terminal API :

```powershell
$env:R4T_ENVIRONMENT = 'local'
$env:R4T_AUTH_MODE = 'local'
$env:R4T_SIMULATION_DB_URL = 'sqlite:///simulation.db'
$env:R4T_SIMULATION_ORDERS_SOURCE = 'generated'
$env:PYTHONPATH = (Join-Path (Get-Location) 'src\api') + ';' + (Join-Path (Get-Location) 'src')
& .\.venv\Scripts\python.exe -m uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000
```

Terminal interface :

```powershell
Set-Location src\terrain
npm run dev
```

Ouvrir `http://127.0.0.1:5173`. Le proxy Vite transmet `/api` à l'API locale. La base SQLite persiste les simulations, est ignorée par Git et ne remplace jamais silencieusement SQL Fabric.

**Ne pas exposer ce mode local sur le réseau.** Il attribue explicitement un utilisateur superviseur fictif ; il est refusé si l'environnement n'est pas `local` ou si le conteneur s'exécute dans Azure Container Apps.

## Préparation Azure : prérequis obligatoires

Le code est prêt à être intégré au pipeline existant ; cela ne signifie pas que cette version a été déployée ou testée dans Azure.

### 1. Connexion temporaire partagée pour la démo

Le mode explicite `R4T_AUTH_MODE=password` est réservé à `R4T_ENVIRONMENT=dev` ou `local`. Il utilise **le seul service Identity des applications colis**, ses comptes et ses tables `r4t_login_account`, `r4t_login_credential` et `r4t_login_session`. L'atelier ne crée ni table d'identifiants ni copie de mot de passe ; aucun second runner ou stockage de comptes n'est nécessaire.

Configurer `R4T_SIMULATION_IDENTITY_URL=https://<APIM-existante>/identity`. Une URL HTTP n'est admise qu'en environnement `local`, sur `127.0.0.1` ou `localhost` ; réutiliser l'URL de l'instance partagée déjà lancée. L'absence de service doit rester une erreur explicite, pas déclencher sa création automatique.

Le formulaire appelle un relais fixe `/api/identity/login` vers `POST /identity/login`. Le jeton opaque `r4t_demo_…`, limité à **15 minutes**, reste uniquement en mémoire du navigateur : pas de localStorage, sessionStorage, URL ou décodage JWT. Chaque appel métier fait une introspection serveur `GET /identity/whoami` via APIM ; l'identité stable de la session constitue le propriétaire du plan. Profils admis : `Workshop`, `Driver`, `Tour` ; **seul `Tour`** permet d'ouvrir l'enveloppe et d'approuver. Les contrôles de propriété, de version et de ressources restent appliqués. Un rôle ne donne pas accès aux plans d'un autre utilisateur.

`POST /api/identity/logout` relaie la révocation au service partagé et efface la session du navigateur. Une déconnexion en erreur reste signalée comme non confirmée côté serveur. Une expiration ou révocation interdit les appels suivants ; une indisponibilité, réponse invalide ou refus Identity ne donne jamais un accès superviseur local. Les mots de passe et jetons ne sont pas journalisés. Le secret privé de passerelle n'est jamais transmis au navigateur.

Ce mode ne remplace ni les identités techniques Fabric/Maps, ni les frontières Entra de `/ai` et OBO Fabric. Le mode anonyme `local` demeure interdit dans Container Apps. Les plans créés sous `local-simulator` ne sont pas automatiquement transférés à un compte temporaire.

Pour la démonstration **locale uniquement**, activer `R4T_SIMULATION_LOCAL_PROFILE_SWITCHER=1` avec l'URL HTTP loopback de l'instance partagée existante. Le bouton **« Entrer dans l’atelier »** appelle `/api/identity/workshop`, qui relaie exclusivement `POST /demo/session/atelier` au runner partagé. Ce dernier ouvre une véritable session du compte Atelier existant ; aucun mot de passe n'est copié ou envoyé par le navigateur. Les requêtes d'une autre origine, d'un hôte non loopback ou d'un client distant sont refusées. Sans activation explicite, et en Azure même si la variable est positionnée, cette route n'existe pas. Le formulaire classique reste disponible sous « Utiliser un autre compte ».

Le profil Atelier conserve les droits `Workshop`, sans approbation superviseur. Une session antérieure explicitement fournie au relais est transmise au sélecteur partagé pour révocation ; le bouton de déconnexion utilise toujours `/identity/logout`. Le sélecteur ne crée ni compte ni autorité locale de remplacement.

**État du raccordement :** le choix du profil Atelier et l'accès réel au catalogue ont été vérifiés avec l'instance locale partagée. Les tests de contrat ne créent pas de comptes supplémentaires. Le parcours complet de chargement multi-profils et le déploiement Azure restent à valider séparément ; l'accès local ne prouve pas une activation Azure.

### Option Entra, non requise pour la démo

Faire créer ou réutiliser, par un administrateur autorisé :

1. Une inscription API mono-tenant, acceptant des jetons **v2**, avec la portée déléguée `Simulation.Access` et le rôle utilisateur `Simulation.Supervisor`.
2. Une inscription SPA sans secret, dont l'URI de retour est exactement l'origine HTTPS de l'application `terrain`.
3. La permission déléguée SPA vers API et le consentement requis par le tenant.
4. L'attribution du rôle superviseur aux seuls utilisateurs habilités.

Configurer les variables GitHub d'environnement `dev` :

| Variable | Valeur |
|---|---|
| `SIMULATION_API_CLIENT_ID` | ID de l'inscription API ; audience des jetons v2. |
| `SIMULATION_SPA_CLIENT_ID` | ID de l'inscription SPA. |

Si le mode `entra` est choisi ultérieurement, la composition Terraform doit injecter tenant explicite, audience, portée et URL SQL sans mot de passe, sans remplacer la configuration de l'API IA ou des API colis. Elle n'est pas encore activée. Si les paramètres requis sont absents en mode Entra, **l'API refuse de démarrer**, plutôt que d'ouvrir un accès anonyme.

### 2. Schéma SQL et moindre privilège

Un administrateur de la base applique `src/api/schema.sql` dans la base SQL Fabric existante. Le script ne modifie aucune table métier.

Le migrateur partagé peut créer l'utilisateur `r4t-loading`, associé au **client ID**
de l'identité managée dédiée de l'atelier, et appliquer ces droits de façon
rejouable. Terraform transmet cet identifiant dans `R4T_SQL_CLIENT_IDS` uniquement
si `loading_enabled=true` ; aucun rôle workspace n'est ajouté pour l'atelier.
Une identité SQL déjà présente avec un autre SID provoque un refus explicite.
La préparation manuelle équivalente, sous un administrateur autorisé, accorde uniquement :

```sql
GRANT SELECT, INSERT, UPDATE
    ON OBJECT::dbo.TransportSimulationPlans TO [nom-de-l-identite-api];
GRANT SELECT, INSERT, DELETE
    ON OBJECT::dbo.TransportSimulationReservations TO [nom-de-l-identite-api];
GRANT SELECT, INSERT, UPDATE
    ON OBJECT::dbo.TransportSimulationDailyBudgets TO [nom-de-l-identite-api];
GRANT SELECT
    ON OBJECT::dbo.TransportSimulationLots TO [nom-de-l-identite-api];
```

Remplacer le nom par l'utilisateur SQL réellement associé à l'identité créée
par Terraform ; ce n'est pas le nom de l'inscription SPA. Ne pas attribuer
`db_owner` à l'application pour faire disparaître un problème d'accès.

`python -m app.init_store` peut créer les tables sous une identité de déploiement autorisée, mais ne prépare ni vues SQL ni lot : utiliser le script T-SQL pour ceux-ci. Ce n'est pas exécuté automatiquement par l'API en Azure. La préparation SQL administrative doit précéder son démarrage.

La connexion utilise ODBC 18, TLS avec vérification du certificat et un jeton d'identité managée renouvelé à chaque nouvelle connexion. Aucun mot de passe SQL n'est utilisé.

### 3. Images et pipeline

Les Dockerfiles suivent la convention existante : contexte de construction `src`.

```powershell
docker build -f src\api\Dockerfile.loading -t r4t-loading-api:local src
docker build -f src\terrain\Dockerfile.loading -t r4t-loading-web:local src
```

Les images s'exécutent avec des utilisateurs non-root. `terrain` écoute sur 8080 et relaie les appels vers `R4T_API_URL`, fournie par Terraform ; le navigateur n'appelle pas arbitrairement une URL d'API configurable par l'utilisateur.

**Composition dédiée, inactive par défaut :** `infra/loading.tf` n'ajoute rien tant
que `loading_enabled=false`. Son activation prévoit **deux Container Apps
supplémentaires**, à signaler avant création : `ca-loading-api-…`, interne à
l'environnement existant, et `ca-loading-web-…`, seul point d'entrée public HTTPS.
Aucun remplacement de `ca-api` IA, du portail colis `terrain`, de Fabric, d'APIM,
de Maps ou de l'ACR. Une identité managée dédiée à l'API reçoit uniquement
`AcrPull` sur le registre et `Azure Maps Data Reader` sur le compte existant ;
le frontend réutilise l'identité web existante. Les permissions SQL limitées
ci-dessus restent une étape explicite du migrateur, pas un rôle workspace large.

Paramètres de la release, sans nouvel identifiant ou mot de passe :

| Paramètre | Valeur |
|---|---|
| `loading_enabled` | `true` uniquement en dev, après revue des ressources supplémentaires. |
| `parcel_enabled`, `parcel_password_auth`, `apim_enabled` | `true` ; réutilisation obligatoire d'Identity et de la passerelle partagés. |
| `component_images["loading-api"]` | Image du registre existant `…/r4t-loading-api@sha256:<64 caractères>`, construite avec `src\api\Dockerfile.loading`. |
| `component_images["loading-web"]` | Image du registre existant `…/r4t-loading-web@sha256:<64 caractères>`, construite avec `src\terrain\Dockerfile.loading`. |
| `loading_lot_id` | Lot déjà présent ; défaut `PARIS-20261217-V1`. |

Terraform injecte l'URL HTTPS `/identity` d'APIM, le client ID Maps et l'URL SQL sans mot de passe construite depuis la base Fabric existante. La source est strictement `fabric` et le raccourci de profil local est désactivé. L'URL du backend transmise à nginx utilise son FQDN interne réel, pas une adresse publique inventée. Les sondes vérifient `/healthz` et, pour l'API, `/readyz` avec accès effectif au stockage.

L'opérateur Terraform unique prépare l'identité dédiée, fait accorder son accès à la base et les permissions SQL ci-dessus par l'administrateur autorisé, puis active les images et vérifie la readiness. Les tables et le lot doivent déjà exister. Aucune migration métier ou création de comptes n'est incluse. Le quota APIM des tentatives de login doit être distingué de celui des introspections `/identity/whoami` : chaque action du chargeur vérifie sa session, donc un plafond global de dix appels par minute bloquerait le parcours normal.

La CI ajoute la compilation et les parcours Playwright ordinateur/mobile aux tests Python existants. La CD générale conserve ses hôtes et son circuit Terraform/OIDC/registre/Container Apps ; elle n'active pas ces Dockerfiles autonomes. Ce patch est une préparation reproductible, **pas une preuve de déploiement**. Le déploiement de l'atelier attend l'opérateur root, la revue du plan canonique, les droits techniques SQL/Maps et le service Identity partagé disponible dans Azure. Aucun `terraform apply` ou changement de la base n'est déclenché par un lancement local.

Après déploiement : vérifier `/healthz`, `/readyz`, le refus d'accès sans session, la connexion partagée depuis l'origine HTTPS finale, l'expiration/révocation, les rôles et la persistance après changement de réplique. Le stockage MSSQL et le service Identity réels doivent être validés ensemble en dev : les tests locaux de contrat ne les remplacent pas. La connexion Entra n'est à vérifier que si cette option est activée.

## CAF / WAF : mesures et limites

| Axe | Mesures de cette version | Limites / suite |
|---|---|---|
| CAF : gouvernance | Réemploi des noms, tags, identités et composants Terraform existants ; paramètres Entra explicites ; aucun nouveau service payant imposé. | Inscriptions Entra, validation métier et responsabilités d'exploitation à confirmer. |
| WAF : sécurité | API fermée par défaut ; sessions temporaires introspectées auprès du seul Identity partagé, révocation et rôles serveur ; signature/issuer/audience/tenant/portée vérifiés si Entra est choisi ; contrôle de propriété ; pas de CORS permissif ni de cookies métier ; jetons en mémoire ; HTTPS en Azure ; CSP et en-têtes de protection. | Comptes temporaires limités à dev/local ; MFA/Conditional Access concerne l'option Entra ; pas de WAF réseau ou de protection DDoS applicative dédiée ajoutée. |
| WAF : fiabilité | Persistance SQL partagée en Azure, transactions, contrôle de concurrence, rejet des actions répétées, journal avec chaque transition et sauvegarde des entrées/version de politique. | Le journal n'est pas un coffre de preuve inviolable ; rétention, sauvegardes et restauration à valider avant production. |
| WAF : performances | Maximum 100 colis et 128 Kio par requête ; calcul déterministe borné ; délais HTTP ; MSAL chargé séparément ; aucune dépendance IA pour décider. | Pas de garantie de temps d'optimisation globale ; passer à un job borné si le volume augmente. |
| WAF : coûts | Réutilisation de Container Apps et Fabric ; pas d'IA invoquée ni de télémétrie robot temps réel supplémentaire. | Les seuils du simulateur ne sont pas des budgets Azure ; conserver les alertes et limites de répliques de l'infrastructure. |
| WAF : exploitation | Journaux structurés des transitions, sans corps ni jetons ; identifiant de plan corrélable ; `/healthz` et `/readyz` séparés ; erreurs SQL génériques côté client ; builds et tests dans la CI. | Pas encore d'export OpenTelemetry applicatif vers Application Insights ; les sorties standard sont collectables par Container Apps/Log Analytics. |
| Chaîne logicielle | Versions directes Python fixées, verrou npm avec empreintes, `npm ci`, compilation et conteneurs en CI. | Scan de vulnérabilités des dépendances/images et épinglage des images de base par digest à intégrer au circuit de livraison avant production. |

L'alignement CAF/WAF décrit des mesures concrètes, **pas une certification de conformité ou une autorisation de production**.

## Vérification locale

```powershell
& .\.venv\Scripts\python.exe -m ruff check src tests
& .\.venv\Scripts\python.exe -m pytest tests\unit tests\acceptance -q
Set-Location src\terrain
npm run build
npx playwright install chromium
npm run test:e2e
```

Les tests navigateur nécessitent l'API locale sur le port 8000 ; Playwright lance lui-même Vite. Ils exercent de vrais glissements souris et tactiles, annulation tactile, sélection sans glisser, commandes clavier, filtre de niveau et défilement mobile hors du camion. Les suites couvrent aussi la persistance, les versions périmées, la libération sûre des anciennes réservations, le chargement ordonné, identité/portée/rôle/propriété, cumul budgétaire unique, occupation 3D à 100 %, collisions, supports, charges, rotations, arbitrages saisonniers, refus des anciens plans 2D, dates sources variables et exposition SLA inconnue. Elles ne valident pas un robot réel ni une tournée routière.

La suite ciblée `navigation.spec.ts` utilise des réponses API synthétiques :
elle vérifie sur ordinateur et mobile l'absence de nouvel onglet et de jeton
dans le lien, le retour au portail, les prérequis affichés et la confirmation
avant abandon du brouillon. Elle ne constitue pas une recette Azure.
`PLAYWRIGHT_PORT` permet d'isoler le serveur Vite de test sans arrêter une autre
prévisualisation (5173 par défaut) ; le port de l'API des autres suites reste 8000.
