# Box Radar : planification logistique circulaire

> Document source pour une présentation fonctionnelle et technique.
> Rédaction assistée par IA, à relire par les responsables métier, exploitation et juridique.
> Statut : incrément implémenté dans le code ; application de la migration et déploiement
> Azure à vérifier séparément. Ne pas présenter une capacité future comme déjà opérationnelle.

## 1. Le changement de paradigme

L'atelier ne commence plus par « quel robot et quel camion voulez-vous ? ».
L'action principale devient **Proposer une tournée**. Le serveur lit le lot source,
compare les ressources décrites en base, propose un circuit et vérifie le placement 3D.
L'opérateur contrôle le résultat et les exceptions, plutôt que de composer lui-même
chaque couple robot/véhicule.

La cible est une entreprise de service logistique circulaire : respecter les promesses,
mutualiser les déplacements, récupérer des retours et éviter des transports inutiles.
La robotisation ne doit pas être confondue avec un robot autonome déjà déployé.
Cette application reste une **simulation**, sans commande de mouvement ni départ physique.

## 2. Démonstration fonctionnelle

1. Se connecter avec l'identité temporaire partagée existante.
2. Choisir la politique courante ou sensible, puis **Proposer une tournée**.
3. Lire le couple proposé, les colis retenus, les blocages et le chargement 3D.
4. Ouvrir **Trajet** pour tracer le circuit sur Azure Maps et consulter chaque arrêt.
5. Si nécessaire, déclarer un retour avec ses caractéristiques et une période autorisée,
   puis recalculer la proposition.
6. Consulter **Pourquoi cette proposition ?** ; demander une explication générative seulement
   si elle est utile. Aucune génération ni requête de matrice n'est lancée à la simple connexion.

Les contrôles manuels et le budget superviseur restent dans un panneau replié.
Les détails méthodologiques, sources et exclusions ne deviennent pas un tableau de bord
permanent. Les onglets chargement, trajet, CO₂ et commandes sont conservés.

## 3. Ce que livre cet incrément

| Capacité | Réalité et limite |
|---|---|
| Sélection robot/véhicule | Mode historique une tournée, ou plusieurs unités distinctes explicitement déclarées comme simulation et associées aux profils Fabric existants. Pas un inventaire physique vérifié. |
| Multi-camions | Jusqu'à 22 unités déclarées, tournées et chargements 3D distincts, colis affectés une seule fois ; recherche gloutonne bornée, sans optimum global garanti. |
| Explication des exclusions | Tous les colis autorisés restent visibles sur la carte, statuts et motifs au clic ; les tracés ne passent que par les arrêts effectivement desservis. Comparaisons issues d'alternatives réellement calculées, sans LLM. |
| SLA contractuel | Montant par colis : prix du transport × taux déclaré, conditions séparées. Contrat absent : « Contrat à renseigner », pas un plafond affiché comme montant exact. |
| Circuit | Matrice routière Azure Maps, puis recherche OR-Tools ; aucun remplacement silencieux par des distances à vol d'oiseau. |
| Chargement | Placement 3D, poids, préhension, fragilité, empilage et accessibilité au déchargement. Pas une certification physique du camion ou du bras. |
| Retours | Déclarations persistantes, points fixes fournis, insertion à détour mesuré dans une tournée connue et alternative du calendrier archivé à confirmer. Réserve de place et de charge ; aucun horaire ni véhicule physique promis. |
| Électricité et vélo cargo | Types référencés, mais aucune disponibilité, capacité, consommation ou autonomie inventée. Ils ne constituent pas des véhicules sélectionnables sans profil compatible. |
| Économie | Contribution indicative avant SLA, fondée sur le forfait véhicule de simulation existant. Pas un prix de revient complet. |
| Carbone | Calcul déterministe avec distances routières archivées et hypothèses carburant versionnées. Pas un bilan certifié ni une économie mesurée. |
| IA générative | Explication facultative implémentée, mais désactivée en production par choix utilisateur. Faits agrégés, validation et audit ; aucun pouvoir de décision. |
| Modèles prédictifs | Statuts et besoins documentés ; aucun modèle churn, satisfaction ou absence client n'a été entraîné pour cet incrément. |
| Météo et perturbations politiques | Non raccordées ; absence explicitement signalée, jamais convertie en risque nul. |

## 4. Données Fabric : ce qui existe et ce qui manque

L'inventaire de cadrage a observé 4 302 colis, 22 camions, 6 entrepôts, 1 053 lignes
de typologie et aucune tentative de livraison. Ces volumes sont des observations datées
de l'investigation, pas des compteurs temps réel à recopier dans le site.

Points essentiels :

- Les décomptes de flotte et les identifiants GPS/de tournées ne prouvent pas les
  capacités physiques ni la disponibilité. Aucune correspondance qualifiée entre
  camion métier et profil 3D n'a été établie ; aucune n'est déduite d'un nom `VAN-*`.
- `TypologieClients` est rattachée à l'expéditeur (`ExpediteurId`), pas automatiquement
  au destinataire. Une typologie ne constitue ni une satisfaction mesurée ni un score de churn.
- Les estimations tarifaires ne sont pas des coûts opérationnels mesurés.
- `MontantRemboursementHT` inconnu reste inconnu : pas zéro, pas une preuve de paiement.
- Le lot de simulation existant comprend 56 colis et des points parisiens fictifs.
  Ses identifiants ne sont pas assimilés aux clés des colis métier.
- Les quelques contraintes d'exercice synthétiques ne sont pas des événements météo
  ou politiques réellement observés.

### Écritures additives préparées

| Table | Contenu et provenance |
|---|---|
| `TransportSimulationPlanningCatalogs` | Version des profils de simulation déjà utilisés et catalogue des types de véhicules. Référence insérée seulement si absente. |
| `TransportSimulationReturns` | Retours explicitement déclarés : référence, lot, arrêt, gabarit, poids, fragilité, disponibilité et autorisation. Aucun retour prérempli en base. |
| `TransportSimulationReturnReservations` | Réservation unique d'un retour lors de l'approbation d'un plan. Libération à l'annulation autorisée. |
| `TransportSimulationPlans` | Instantané des sources, ordre proposé, placements, motifs, méthode, carbone et éventuelle explication. Structure existante réutilisée. |

Le navigateur ne fournit pas les prix, profils ou probabilités à l'API automatique.
Le serveur relit le lot et le référentiel ; un lot absent ou invalide bloque le calcul.
Les données manquantes ne sont pas inventées pour rendre une démonstration plus spectaculaire.

Pour passer à l'exploitation réelle, il reste à établir des liens métier fiables et à
renseigner les capacités vérifiées, disponibilités, contrats, temps de service,
créneaux clients, horaires de départ, coûts observés et sources d'aléas.

## 5. Règles de décision et saisonnalité

Les engagements échus ou menacés et les reports restent prioritaires devant une
optimisation financière. Un robot incapable de prendre un colis ne fait pas disparaître
ce colis de la demande protégée utilisée pour comparer les ressources.

La politique courante **`value-first-v1`** applique, dans les deux modes :
contraintes bloquantes et engagements obligatoires, **valeur métier monétaire**,
**kilomètres**, puis **CO₂** comparable. Durée, retours mutualisés, nombre et marge
ne départagent qu'ensuite ; le nombre de colis ou la recette ne passent pas devant
la valeur métier. La recherche reste bornée, sans optimum global garanti.

Compatibilité : l'ancienne API sans contexte client conserve `seasonal-v1`
(nombre puis marge en sensible, marge puis nombre en courant, après les promesses).
Le mode manuel et les plans archivés ne changent pas. La nouvelle interface exige
explicitement `objective_policy: "value-first-v1"` : sans données qualifiées,
l'API répond 422 au lieu d'inventer une valeur ou de changer silencieusement d'objectif.

Le CO₂ n'est comparé qu'avec un profil disponible. Une donnée absente n'est pas
un véhicule « zéro émission ». Cette hiérarchie est explicite et lexicographique :
elle ne cache pas des poids arbitraires dans un score opaque.

Noël, Black Friday et les autres périodes à forte sensibilité doivent protéger les
promesses, les dates utiles, les clients déjà reportés et la capacité d'absorption
des incidents. Un risque de réputation ne se résume pas à un faux pourcentage de churn.
L'incrément conserve la sélection explicite courante/sensible et un défaut en base ;
il ne prétend pas détecter automatiquement tous les événements français.

L'enveloppe supplémentaire du dépôt et de la journée reste partagée :
+10 % en période courante, +25 % en période sensible, dans le plafond ouvert.
Aucune exception automatique à +40 %, aucune remise à zéro par nouveau scénario.
Son ouverture n'est plus obligatoire pour approuver une simulation : sans
enveloppe renseignée, aucun budget fictif n'est créé et aucune autorisation
financière réelle n'est accordée. Une enveloppe explicitement ouverte conserve
ses contrôles cumulés ; l'annulation ne restitue que le supplément effectivement
imputé lors de l'approbation. Réservations, rôle superviseur et gardes physiques
restent obligatoires.

Les exclusions d'engagements menacés restent bloquantes. La validation proposée
est une approbation de simulation, pas une autorisation de circulation réelle.

### Paramètres effectivement consommés et jeu client fictif déclaré

| Paramètre | Utilisation réelle dans cet incrément |
|---|---|
| Échéance, date utile, prochaine présentation | Groupes de promesses protégées P1/P2 ; échéance et reports départagent selon la politique. |
| Reports | Priorité anti-oubli P3 ; deux reports non retenus imposent un arbitrage. |
| Recette transport, forfait véhicule | Marge indicative avant SLA, affichée mais non prioritaire devant la valeur métier. |
| Taux contractuel SLA | Montant contractuel et exposition conditionnelle ; pas une probabilité de retard ni une perte attendue soustraite silencieusement de la marge. |
| Disponibilité, avarie, préhension, poids, dimensions, fragilité, empilage | Contraintes d'admissibilité et de placement, pas une note de valeur client. |
| Adresses/coordonnées, durées et distances Maps | Ordre et segments routiers ; kilomètres puis CO₂ à valeur égale, pas une certification de créneau ou d'accès routier. |
| Retours autorisés et énergie renseignée | Collecte compatible, réserve physique et carbone conditionné à un profil connu. |
| Clients fictifs, typologie, CA annuel et signal déclaré | Jeu synthétique explicitement autorisé et lié aux colis ; contrats + contribution de rétention HYP-F16/F17. |
| Churn prédit, satisfaction mesurée, météo, politique, coût complet | Non qualifiés ; aucune contribution chiffrée, jamais un risque supposé nul. |

Le classement est **lexicographique**, pas une addition de poids arbitraires. Les
contributions et comparaisons portent sur des chargements complets effectivement
calculés. Une alternative non explorée n'est pas déclarée impossible. Les traces
3D conservent jusqu'à huit sélections distinctes observées ; leur absence ne prouve
pas l'absence d'une autre solution.

Le jeu **`demo-customers-v1`** déclare six clients fictifs et une correspondance
exacte `parcel_id → customer_id` sur les 56 identifiants de démonstration.
L'ordre du JSON ne définit pas ce rattachement. Les noms d'arrêts ne sont toujours
pas assimilés à des comptes clients réels. Les autres lots ne sont pas enrichis
automatiquement à la lecture de Fabric.

Le score client, en euros de **valeur en jeu**, vaut :
montants contractuels des colis + contribution de rétention.
La rétention reprend la politique `2026-12-16.fleet.v1`, HYP-F16/F17 :
`(CA annuel + coût d'acquisition) × 0,10` uniquement si le jeu signale le compte
à risque ; acquisition 500 € entreprise / 40 € particulier. Elle est répartie
sur tous les colis actifs du client, centimes conservés, sans redistribution
sur le reliquat après chaque camion. Ce n'est **ni une probabilité de churn,
ni une perte attendue, ni une satisfaction mesurée**. Aucun modèle n'est entraîné.
La formule versionnée est autonome dans `app.demo_clients` ; l'image loading
n'importe pas `r4t_fleet` et ne nécessite pas sa politique à l'exécution.

Les nouveaux champs sont conservés dans le JSON du lot et les nouveaux plans,
sans table ni GRANT supplémentaire. Un contrat absent reste une inconnue ;
il ne devient pas un montant nul pour rendre le classement calculable.

### Déclaration de flotte et persistance

Le panneau « Plusieurs camions » permet d'ajouter des unités, d'éditer leur
identifiant et de sélectionner un profil existant. Cette déclaration est enregistrée
dans le JSON du plan ; elle ne crée aucun actif ni aucune disponibilité en base.
Les profils identiques réutilisent un calcul, pas une identité de camion.

À chaque étape, le moteur compare les prochains chargements possibles et choisit
le gain marginal selon la politique existante. Il retire les colis affectés avant
de calculer les tournées suivantes. Budget global : huit secondes, recherches de
profils bornées et troncature signalée. Un camion peut rester sans affectation.
Ce n'est pas le solveur inter-dépôts `r4t_fleet` : ses hypothèses de distances,
retards, rétention et gabarit ne sont pas transplantées sur des clés sans lien métier.

L'approbation réserve atomiquement l'union des colis et retours, dans les tables
existantes. L'annulation autorisée les libère ; le chargement suit la séquence
globale des camions. Les unités simulées ne sont pas des camions physiques réservés
à l'échelle de toute l'entreprise. Un robot peut préparer plusieurs camions
successivement, mais l'ordonnancement horaire des robots n'est pas calculé.

## 6. Où intervient chaque mécanisme ?

```mermaid
flowchart LR
  F[Fabric SQL : lot et profils sourcés] --> A[API protégée]
  R[Retours déclarés] --> A
  A --> M[Azure Maps : matrice routière]
  M --> O[OR-Tools : proposition d'ordre]
  O --> P[Règles et placement 3D multi-ressources]
  P --> S[Plan et provenance persistés]
  S --> U[Atelier : proposition et exceptions]
  S --> G[Foundry : explication facultative]
  G --> E[Texte consultatif validé et audité]
  E --> U
```

### Règles déterministes

Elles assurent formats, provenance, contraintes physiques, priorités saisonnières,
propriété des plans, versions, réservations, budgets et calculs arithmétiques.
Elles ne sont pas entraînées. Le périmètre et les limites sont visibles.

### Solveur d'optimisation

OR-Tools Routing cherche un circuit court en durée à partir de la matrice routière.
Le moteur compare ensuite les configurations physiques et peut étudier un nouvel
ordre sur les arrêts retenus, en recalculant le placement avant enregistrement.
On ne réordonne jamais les clients d'un chargement déjà figé sans vérifier son déchargement.

La recherche est bornée : dix points dont le dépôt, huit couples de profils au plus,
huit retours éligibles, recherche routière de 250 ms par appel et budget de placement
de cinq secondes. Les profils sont comparés avant les raffinements. Le nombre de
candidats et les recherches tronquées sont conservés. Une combinaison sans chargement
admissible n'est pas une solution. **Aucun optimum global n'est prouvé.**

### IA générative

Le déploiement Foundry `llm` existant est consommé sans fine-tuning ; le relevé Azure
effectué pendant cet incrément indique un modèle `gpt-6-luna`.
Le modèle `Microsoft-Decision-1.1`, également présent, n'est pas appelé pour produire
une probabilité de churn ou remplacer le solveur dans ce flux.
Le choix de mise en ligne est de conserver l'explication générative désactivée :
le solveur et les règles fonctionnent indépendamment, sans ajouter de droit Foundry.

L'explication reçoit des faits agrégés : profils, sélection, objectif, distance,
retours, marge indicative, carbone et limites. Pas d'adresse, de nom de destinataire,
de mot de passe ou de jeton. Les données sont traitées comme des données, pas des instructions.

La réponse doit respecter un schéma JSON et citer les identifiants des faits. Les chiffres
restent dans les cartes déterministes : le texte généré n'est pas autorisé à en ajouter.
La génération ne possède aucun outil de modification métier. Elle n'affecte ni sélection,
ni budget, ni formule, ni réservation. Une erreur n'est pas remplacée par un faux texte IA.
Le texte reste faillible et doit être relu ; le contrôle de schéma n'est pas une preuve
que toutes ses formulations sont exactes.

## 7. Modèles prédictifs : entraîner ou consommer ?

| Besoin | Famille pertinente | Démarrage réaliste | État actuel |
|---|---|---|---|
| Volumes et retours | Baseline statistique, séries temporelles, puis régression avec saison et événements | Construire un historique agrégé et tester une baseline avant un modèle plus complexe | Non entraîné |
| Churn | Classification supervisée, régression logistique/boosting ; éventuellement survie | Définir événement, horizon et population ; créer des observations client datées | Données et labels insuffisants |
| Échec/absence à la livraison | Classification probabiliste calibrée | Collecter les tentatives et leurs résultats, sans fuite d'information future | Historique insuffisant |
| Durée, consommation et coût | Régression, éventuellement quantiles | Consommer d'abord les estimations fournisseur et profils qualifiés ; apprendre ensuite les écarts mesurés | Régression non entraînée |
| Effet d'une action de fidélisation | Expérimentation, causalité/uplift | Observer ou expérimenter les actions et leur effet ; distinguer corrélation et causalité | Non entraîné |
| Météo | Prévision d'un fournisseur spécialisé | Consommer un service autorisé, avec date de validité et incertitude | Non raccordé |
| Explication et dialogue | LLM préentraîné | Consommer le déploiement existant avec contexte sourcé et sorties contrôlées | Invocation réussie avec l'identité de développement ; désactivé en production par choix utilisateur |
| Affectation, circuit, règles | Recherche opérationnelle et règles explicites | Résoudre un problème sous contraintes ; pas d'apprentissage nécessaire | Implémenté pour le périmètre de simulation |

Un LLM n'est pas un modèle de régression de churn. Une régression logistique est une
méthode de classification malgré son nom. Une série temporelle n'est pas nécessairement
un réseau de neurones. Une heuristique peut être déterministe sans prouver un optimum.

Avant exploitation d'un modèle appris : séparation temporelle et par client des jeux,
comparaison à une baseline, calibration, analyse des erreurs, surveillance de dérive,
version du modèle et des features, validation métier et protection des données.
On réentraîne selon les mesures de dérive et la performance, pas seulement selon un calendrier.

## 8. Retours : mutualisation sans fausse promesse

Le premier mécanisme privilégie les collectes à un point déjà livré.
Une période autorisée et des caractéristiques physiques sont obligatoires.
Une zone latérale séparée est réservée ; le poids de tous les retours retenus est
conservativement déduit de la charge disponible dès le départ.
L'ordre d'introduction des retours est vérifié pour ne pas bloquer les autres livraisons.
Cette approche est prudente et peut rejeter des combinaisons pourtant réalisables
avec une étude physique plus avancée.

La réservation du retour et celle des colis sont atomiques avec l'approbation :
un même retour ne peut être engagé sur deux plans actifs. Une proposition seule
ne réserve rien. Aucun clic ne confirme une collecte réelle.

Le produit cible peut proposer un créneau gratuit compatible avec le réseau,
à accepter par le client, plutôt qu'un horaire libre générateur d'un trajet dédié.
L'incrément ne garantit pas encore un horaire : il manque départ, service et disponibilités.
### Enlèvement à domicile et détour accepté

Le parcours ciblé est désormais : déclarer le colis, choisir un point existant ou
fournir le nom et les coordonnées fixes du domicile, puis demander une recherche
depuis la carte avec un **détour maximal en mètres saisi par l'opérateur**.
Ce seuil est un paramètre de la demande, pas une constante métier supposée validée.
Aucun géocodage, déplacement arbitraire d'adresse ou point synthétique de secours.

`POST /api/plans/{id}/pickup-proposal` reçoit `version`, `return_id` et
`max_detour_m`. Il examine les tournées du plan autorisé, pas une flotte GPS en
temps réel. Pour chacune, il conserve toutes ses livraisons, ajoute les collectes
déjà proposées et le point demandé, utilise la matrice Azure Maps, optimise l'ordre
par OR-Tools et refait le placement 3D avec compartiment et charge retour réservés.
Les opérations livrer puis collecter et la charge avant/après chaque arrêt sont
archivées. Une perte de livraison ou une insertion non chargeable est refusée.
La recherche est bornée, sans preuve d'optimum ou d'infaisabilité globale.

Le détour est `max(0, distance avec insertion − distance du circuit de référence)`,
les deux distances étant évaluées sur **la même matrice fournisseur**. Parmi les
candidats sous le seuil, celui au plus faible détour est proposé. Une collecte
au même point qu'une livraison peut conserver la géométrie : l'opération au même
arrêt est alors explicitée. Un nouveau point retenu appartient effectivement au
tracé, y compris sans livraison à cet arrêt.

Une insertion acceptée crée un **nouveau brouillon limité à la tournée retenue**,
trace son parcours et indique le camion déclaré, le détour et les opérations.
Le plan source et les autres tournées ne sont jamais réécrits ou annulés ;
l'approbation humaine et les réservations atomiques restent nécessaires.
Un plan ayant commencé son chargement nécessite une révision humaine, hors de
ce parcours de replanification.

Au-delà du seuil ou sans candidat trouvé, aucune proposition n'est persistée.
La prochaine présentation **déjà archivée dans le calendrier** peut être affichée
comme date alternative à confirmer, en signalant si elle est hors de la période
déclarée. Ce n'est pas une disponibilité camion. Sans date connue, aucune date
n'est inventée. Horaires, temps de service, pauses et disponibilité physique
restent non confirmés ; aucun créneau gratuit ou départ réel n'est promis.

Les droits de rétractation, délais, garanties et gratuités contractuellement promises
ne sont pas modifiés. Les exceptions et services payants éventuels exigent une validation
métier/juridique adaptée. Ce document n'est pas un avis juridique.

## 9. Économie et consommation responsable

Aujourd'hui : `marge indicative = recettes transport retenues − forfait véhicule − supplément`.
L'exposition SLA et son plafond prudent restent séparés : **un plafond n'est pas une perte attendue**.

La cible nécessite un coût complet : énergie, personnel ou prestation, robot, maintenance,
amortissement, assurance, péages, arrêts, retours, incidents et capacité immobilisée.
Les pénalités ne doivent pas être comptées deux fois avec les compensations et le churn.
Une action de rétention n'a une valeur économique attribuable qu'avec une estimation
défendable de son effet, pas seulement parce qu'un client semble « à risque ».

Pistes à expérimenter, non présentées comme déjà développées :

- Rendez-vous de quartier ou de site permettant de mutualiser les arrêts.
- Retours vers réparation, reconditionnement ou réemploi local, avec accord des parties.
- Conseil avant achat pour éviter une mauvaise référence et son transport retour.
- Récompense de flexibilité qui n'est pas seulement un coupon poussant à acheter davantage.
- Apprentissage des échecs de prise robot et amélioration des conditionnements.

Mesurer simultanément service, marge, déplacements évités à service équivalent,
émissions absolues, transport des clients et effet rebond. Aucun pourcentage de ROI,
de réduction carbone ou de baisse d'effectifs n'est inventé.

## 10. Trajet et carbone : deux opérations distinctes

La matrice de planification fournit distances et durées en trafic historique,
sans horaire de départ prétendument connu. Son instantané est conservé dans le plan.
Le calcul carbone automatique somme ces segments routiers, retour compris,
sans ajouter le coefficient géographique de 25 % des anciens plans manuels.

Le bouton de la carte demande ensuite une géométrie routière à Azure Maps, dans l'ordre
déjà vérifié. Il ne modifie pas le plan ; une nouvelle estimation fournisseur peut différer
de la matrice archivée. Ni le tracé ni le CO₂ ne deviennent une preuve de livraison.

Formules existantes :
`litres = kilomètres × L/100 km ÷ 100` ;
`kgCO₂e = litres × kgCO₂e/L`.

Les profils carburant sont des hypothèses versionnées de simulation, pas des données
constructeur ou des facteurs ADEME certifiés par l'application.
Fabrication, emballage, entrepôt et robot ne sont pas inclus.
Un retour chargé n'est plus étiqueté « retour à vide ».
Les transports ultérieurs des colis exclus ne sont pas comptés :
comparer des chargements incomplets ne démontre pas une réduction à service équivalent.

## 11. API et exploitation

| Méthode et route | Rôle |
|---|---|
| `GET /api/planning/catalog` | Référentiel et état explicite des familles prédictives |
| `POST /api/plans/automatic` avec `{}` ou politique explicite | Lire le lot canonique, calculer puis persister une proposition |
| Même route avec `trucks: [{id, vehicle_profile_id}, …]` | Proposition multi-camions déclarés, sans prix ni capacités fournis par le navigateur |
| `POST /api/plans/{id}/route?truck_id=…` | Tracé de la seule tournée sélectionnée, appartenant au plan autorisé |
| `GET /api/returns` | Lire les retours du propriétaire pour le lot courant |
| `POST /api/returns` | Déclarer un retour sur un arrêt connu ou un nouveau point fixe explicitement géolocalisé |
| `POST /api/plans/{id}/pickup-proposal` | Mesurer le détour, créer une nouvelle proposition d'insertion sous le seuil demandé, ou afficher une date du calendrier connu à confirmer |
| `POST /api/plans/{id}/explanation` avec version | Demander une explication générative, sans rejouer une écriture métier |
| API de plans manuels et transitions existantes | Compatibilité, budgets, approbation, chargement simulé et annulation |

Les plans restent isolés par propriétaire et les écritures sont versionnées.
La carte distingue les collectes retenues, les demandes non retenues avec leur
motif archivé et les demandes courantes absentes du snapshot (« non évalué,
recalcul nécessaire »). Relire les demandes ne réécrit pas le plan ni son circuit.
Les sessions sont conservées en mémoire navigateur, sans jeton dans l'URL.
Les routes documentées ici sont protégées ; la publication d'OpenAPI n'est pas nécessaire
pour rendre l'API utilisable.

### Ordre de livraison Azure

1. Revoir puis appliquer `src/api/schema.sql` avec l'identité de déploiement autorisée.
   Ne pas lancer de DDL au démarrage de l'API.
2. Générer l'insertion du référentiel existant avec
   `python -m app.init_store --export-planning-catalog` après configuration du chemin Python,
   puis appliquer ce SQL et relire le résultat. Cette commande d'export n'écrit pas en base.
3. Vérifier les seuls droits nécessaires : lecture du référentiel ; lecture/insertion des
   déclarations ; lecture/insertion/suppression des réservations ; droits existants sur les plans.
   L'initialiseur Python direct reste réservé à une identité de déploiement compatible.
4. Conserver l'autorisation de lecture de l'item Fabric, les rôles Maps et l'identité partagée.
   Vérifier séparément le droit d'invoquer le modèle Foundry depuis l'identité de l'API.
   Réutiliser les services existants ; aucune création de service implicite.
   L'explication est désactivée par défaut, côté serveur et interface.
   Ne définir `R4T_SIMULATION_GENERATIVE_EXPLANATION_ENABLED=1` qu'après accord explicite
   sur les droits et vérification effective de l'invocation depuis l'identité de production.
5. Pour cette mise à jour, les tables et droits existants sont réutilisés.
   Exporter le **payload exact** du lot de démonstration existant vers un fichier UTF-8,
   sans reformatage ni nouvelle ligne ajoutée ; puis générer le SQL avec
   `python -m app.init_store --export-demo-clients --lot-json "<snapshot.json>" --lot-id "<id existant>"`.
   L'export ne se connecte pas à la base. L'UPDATE vise uniquement ce lot et vérifie
   l'ancien payload ; une modification concurrente provoque un échec explicite.
   Appliquer avec l'identité de déploiement, relire les six clients et les 56 liens,
   puis livrer la nouvelle API/interface. Aucun ancien plan n'est modifié.
6. Construire et déployer API et interface, puis vérifier un plan authentifié, sa relecture,
   le tracé réel, les retours déclarés et la désactivation générative convenue. Une compilation locale ne prouve pas
   le déploiement ni une autorisation cloud.

La recette locale a obtenu une explication réelle du déploiement Foundry existant,
uniquement sur des faits synthétiques. L'opérateur cloud a confirmé le fonctionnement
de Route Matrix avec l'identité managée de l'API. En revanche, sa sonde Foundry a reçu
un refus 403 pour l'action `Microsoft.CognitiveServices/accounts/AIServices/agents/write`.
Aucun droit n'a été ajouté. Ce droit exigé par le point d'entrée de projet nécessite
une approbation explicite et une nouvelle recette ; il ne faut pas le présenter
comme une simple activation déjà autorisée. Le calcul logistique ne dépend pas du LLM.

## 12. Trame suggérée pour la présentation

1. Vision : du choix manuel des moyens à une proposition logistique circulaire.
2. Expérience : une action principale, exceptions lisibles et contrôles avancés repliés.
3. Décision : promesses avant rentabilité, politique adaptée aux périodes sensibles.
4. Démonstration : couple proposé, chargement 3D, carte et retour mutualisé.
5. Architecture : Fabric, API protégée, Maps, OR-Tools et moteur physique.
6. IA : règles versus solveur versus modèles prédictifs versus LLM.
7. Confiance : provenance, champs inconnus, versionnement et absence de chiffres inventés.
8. Économie : marge indicative aujourd'hui, coût complet et causalité à construire.
9. Sobriété : mutualisation, réparation et mesure des effets rebond.
10. Feuille de route : données réelles qualifiées, fenêtres horaires, flotte multi-tournées,
    motorisations alternatives, modèles entraînés puis évaluation en exploitation.

## Références externes

- [Azure Maps Route Matrix 2025-01-01](https://learn.microsoft.com/en-us/rest/api/maps/route/post-route-matrix?view=rest-maps-2025-01-01)
- [OR-Tools : problèmes de tournées](https://developers.google.com/optimization/routing)
- [ADEME : Base Empreinte](https://base-empreinte.ademe.fr/) — référentiel à qualifier, pas une certification du facteur indicatif de l'application.
- [Service Public : droit de rétractation](https://www.service-public.gouv.fr/particuliers/vosdroits/F10485)
- [Service Public : garantie légale de conformité](https://www.service-public.gouv.fr/particuliers/vosdroits/F11094)
