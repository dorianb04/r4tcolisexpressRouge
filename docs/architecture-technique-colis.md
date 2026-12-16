# Démonstrateur de suivi des colis

## Périmètre et état de livraison

Ce guide complète le [processus métier et ses hypothèses](processus-metier-colis.md).
Il décrit le code du démonstrateur, pas un environnement Azure déjà opérationnel.

| Capacité | Réalisation | Vérification |
|---|---|---|
| Réception, contrôle apparent, sortie, réception du transfert | API Operations et portail | Scénarios locaux automatisés ; réception, contrôle et sortie depuis le profil atelier dans le navigateur |
| Chargement, remise avec photo, tentative, rappel ciblé et retour approuvé | API Operations, preuves privées et journal | Scénarios locaux automatisés ; chargement/livraison depuis le profil chauffeur et rappel/refus/retour depuis Tour vérifiés dans le navigateur |
| Accès client, expéditeur, atelier, chauffeur, superviseur et support | Entra par défaut ; fournisseur SQL temporaire pour le démonstrateur local/dev | Connexion par mot de passe, rôles, périmètres et révocation testés localement ; connexion client/atelier vérifiée dans le navigateur ; déploiement cloud à valider |
| Carte, positions simulées, fraîcheur et dérive d'ETA | API Mobility et Tracking | Tracé local et alerte après bouchon simulé vérifiés dans le navigateur ; Azure Maps réel à valider |
| Proposition de trajet puis approbation | API Mobility et portail Tour | Scénario local automatisé ; aucune optimisation multi-arrêts annoncée |
| Collecte des imprévus des coachs | Job Collector ; conservation idempotente et boîte de qualification | Adaptateur du format JSON à confirmer avec leur Swagger et leur clé |
| Publication des positions dans Fabric RTI | Outbox SQL, producteur Event Hubs Entra, Eventstream existant | Rejeu et panne de publication testés localement ; ingestion Fabric à valider |
| Déploiement et autorisations | Terraform Azure/Fabric, racine Entra séparée, CD par images immuables | Validation et tests simulés ; aucun déploiement métier effectué lors de cette livraison |

Le préflight initial de cette livraison a trouvé le fournisseur
`Microsoft.ApiManagement` enregistré, aucune Container App dans le groupe
applicatif inspecté et aucune variable dans l'environnement GitHub `dev`.
Le chantier APIM partagé peut avancer indépendamment. Le bootstrap OIDC, les
inscriptions Entra, leurs consentements et les droits SQL/Fabric doivent être
vérifiés avant de présenter les applications comme déployées.
Une validation locale ne prouve ni le
routage APIM réel, ni l'accès SQL managé, ni un trajet Azure Maps calculé en cloud.

La tentative manuelle du 16 décembre 2026 confirme que l'accès Azure CLI au backend
Terraform fonctionne sans identité GitHub Actions. L'APIM partagé est opérationnel ;
les quatre Container Apps historiques portent encore une image d'exemple .NET.
Les inscriptions `r4t-parcel-api` et `r4t-parcel-portals` sont créées dans l'état
séparé `dev-parcel-access.tfstate`, mais leur configuration n'est pas terminée :
Entra refuse avec un HTTP 403 l'URI d'API, la création des service principals et
la correction de leur propriété. Aucun accès utilisateur ni routage métier
opérationnel n'est annoncé sur cette base partielle.

Un fournisseur SQL indépendant est désormais disponible pour éviter cette
dépendance Entra **sur les connexions métier du démonstrateur uniquement**.
Son code et sa configuration Terraform ne constituent pas une preuve de
déploiement Azure. Il ne finalise pas les inscriptions refusées et ne résout pas
la consolidation de l'état Terraform historique.

## Frontières techniques

```mermaid
flowchart LR
    U["Portails Suivi / Terrain / Tour"] --> G["APIM partagé · identité vérifiée"]
    G --> I["Identity · comptes SQL temporaires, dev seulement"]
    I --> S
    G --> O["Operations · garde, contrôles, rappels, preuves"]
    G --> T["Tracking · vues filtrées"]
    G --> M["Mobility · trajets, ETA, propositions"]
    G --> A["API IA existante · /ai · inchangée"]
    O --> S["SQL Fabric · état métier et outbox"]
    T --> S
    M --> S
    M --> MAP["Azure Maps · calcul et fond de carte"]
    O --> B["Blob privé · preuves"]
    W["Job Simulator · 30 secondes"] --> G
    W --> S
    W --> E["Eventstream existant · Entra Event Hubs"]
    E --> K["Eventhouse · positions"]
    C["Job Collector · 2 minutes"] --> S
    C --> API["API des coachs · clé dans Key Vault"]
```

Les services `src\operations`, `src\tracking` et `src\mobility` ont chacun leur
processus, image, identité et Container App. Ils réutilisent l'APIM de
`infra\apim.tf` ; `infra\apim_business.tf` ajoute les préfixes `/operations`,
`/tracking` et `/mobility` sans remplacer la policy `/ai` ni le code `src\api`.
Le mode temporaire ajoute `src\identity` et `/identity`, sans fusionner les
services ni interpréter une session SQL comme un jeton Microsoft.

La séparation permet une mise à jour ou une panne applicative indépendante.
Elle ne crée pas trois plateformes physiquement isolées : l'environnement ACA,
la passerelle et la capacité/base Fabric restent des dépendances communes.
Le dimensionnement, les sauvegardes et une isolation réseau renforcée restent à
qualifier avant toute utilisation en production.

### Source de vérité et temps réel

Les tables additives `r4t_*` enrichissent la base Fabric existante. Aucune table du
bacpac n'est renommée ou effacée. `import-existing` crée des dossiers « À réconcilier » :
il n'invente ni engagement de livraison ni garde validée à partir d'un statut ancien.
La saisie initiale des commandes et l'optimisation VRP complète sont hors de ce lot.

Les transactions SQL portent ensemble le changement métier, le journal et l'outbox.
Une version attendue et, sur SQL Server, un verrou de ligne sérialisent notamment
la remise et le rappel. Un rappel arrivé après la remise ouvre un traitement
post-livraison ; il ne réécrit pas le passé.

Les écrans interrogent toutes les dix secondes une vue SQL filtrée ; les positions
sont produites toutes les trente secondes. Ce choix fonctionne avec plusieurs
réplicas sans bus WebSocket en mémoire. La carte et l'ETA utilisent actuellement
la projection SQL, **pas une lecture vérifiée d'Eventhouse**. Eventstream/Eventhouse
reçoivent la copie analytique des positions via l'outbox.

Le producteur ne marque une position publiée qu'après acquittement Event Hubs.
Une panne laisse l'outbox rejouable. La livraison est au moins une fois :
`EventId` est stable ; un consommateur d'historique doit dédupliquer si nécessaire.
La fonction KQL existante conserve la dernière position par camion.
Les événements métier hors positions restent disponibles dans l'outbox pour de
futurs consommateurs ; ils ne déclenchent pas ici de courriels ou SMS.

## Règles effectivement appliquées

- Une sortie ouvre un transfert ; seul le dépôt destinataire ou le superviseur
  confirme la réception suivante. Le contrôle doit être refait à cette réception.
- Le chauffeur affecté voit les chargements attendus de sa tournée. Le scan de
  chargement accepte le transfert, distinctement de la validation de sortie atelier.
- Un contrôle apparent non conforme crée un blocage. Un contrôle conforme ultérieur
  ne supprime pas automatiquement ce blocage.
- Un rappel ciblé interdit sortie, chargement et livraison. La réception d'un retour
  exige instruction du superviseur et nouvelle preuve ; elle ne lève pas le rappel.
  Son action de traitement est prioritaire sur un retard plus ancien, et évolue
  après approbation du retour.
- Une photo doit être PNG/JPEG lisible, limitée à 8 Mio et 25 mégapixels. Elle est
  rattachée au colis, à son auteur et à son usage ; une preuve déjà consommée ne
  devient pas la preuve d'une autre opération. Les preuves restent privées.
- Un même identifiant de commande avec le même contenu est rejouable ; un contenu
  différent, une ancienne version ou un événement antérieur au journal est refusé.
- Le seuil d'alerte compare l'ETA fraîche à l'engagement initial, non au dernier ETA.
  Exactement quinze minutes ne déclenchent pas un seuil configuré à quinze minutes.
  Les doublons n'ouvrent pas un nouveau dossier à chaque interrogation.
- Une position âgée de plus de deux minutes n'est pas présentée comme une position
  actuelle. L'écran distingue alors le créneau de référence d'une estimation recalculée.
- Le simulateur suit une géométrie de route ; un bouchon suspend sa progression,
  sans téléporter le camion en arrière. Azure Maps calcule le trajet : ce n'est pas
  Azure Maps qui fabrique les points GPS.
- Une proposition n'est jamais appliquée avant approbation. Si la tournée a changé,
  elle doit être recalculée. La perturbation simulée est conservée après approbation :
  changer de géométrie ne prouve pas qu'on a évité le bouchon.

La géolocalisation ne constitue jamais une preuve de présence du colis ou de remise.
Les contrôles de capacité, dimensions et marchandise restent à instruire selon les
hypothèses du document métier, notamment les incohérences de la fiche du véhicule.
Le mode camion d'Azure Maps **ne vaut pas validation de ces contraintes**.

Les notifications de cette version sont des dossiers/alertes dans les vues des
personnes habilitées sur le colis. Elles ne diffusent pas les positions ni les
incidents de tous les clients à tous les profils.

## Exécuter localement

Pré-requis : Python 3.12. Depuis la racine du dépôt, sous PowerShell :

```powershell
python -m pip install -r src\parcel_core\requirements.txt
python -m pip install -r src\r4t_rules\requirements.txt
python tools\run_parcel_demo.py --port 8080
```

Ouvrir `http://127.0.0.1:8080`. Le lanceur écoute uniquement sur la boucle locale.
Le mode par défaut utilise les comptes SQL temporaires et propose six raccourcis
de profils fictifs. Le sélecteur reste visible en haut de l'écran pour changer de
persona sans ressaisir de mot de passe ; l'ancienne session est révoquée et le
dossier, les photos sélectionnées et la flotte sont effacés avant le changement.
Les droits restent issus du serveur, sans rôle fourni par le navigateur.
`--no-profile-switcher` désactive ces raccourcis et conserve uniquement la
connexion identifiant/mot de passe. Le lanceur utilise SQLite et des trajets de test
explicitement étiquetés. Sans `AZURE_MAPS_CLIENT_ID`, aucun fond Azure Maps
n'est demandé ; avec cet identifiant public et une identité Azure autorisée,
le navigateur affiche le fond Azure Maps, même pour les positions simulées.
Les données synthétiques persistent
dans `.local` ; une relance ne remet pas les colis à leur état initial.

Les identifiants sont `client`, `expediteur`, `atelier`, `chauffeur`, `superviseur`
et `support`. Les mots de passe distincts sont générés au premier démarrage dans
`%LOCALAPPDATA%\R4TColisExpress\parcel-demo-accounts.json`, hors du dépôt et de
OneDrive. Le lanceur affiche uniquement le chemin, jamais les mots de passe.
Protéger ce fichier ; ne pas le joindre à une issue ou à un message public.
`--accounts-file` permet de choisir un autre fichier privé. Le compte technique
`worker` est réservé au simulateur.

Les clients/expéditeurs ne voient que `DEMO-001`, l'atelier le
dépôt de test, le chauffeur sa tournée et ses transferts attendus. Les profils
Tour et Support ont une vue globale ; Support n'a pas les actions de décision.
Cette vue historique ne confère pas d'accès global aux nouvelles files privées :
réclamations, avis d'indemnité et qualité exigent des habilitations explicites.
Le seed local par défaut accorde aux seuls profils fictifs Tour/Support le dépôt
`DEMO-TOURS` ; aucun grant supplémentaire en environnement non local ou lorsque
des bindings, même vides, sont fournis. Le client reste limité à `DEMO-001`.
L'ancien fournisseur JWT fictif reste accessible avec `--auth-mode demo`.
Les raccourcis du mode SQL n'émettent pas ces JWT : ils créent des sessions opaques
avec les mêmes comptes que le formulaire normal. Tous les raccourcis sont
réservés au lanceur loopback ; les portails déployés ne les montent jamais.

### Incréments locaux réception, support, indemnité et qualité

Sur la branche d'intégration nocturne, pas encore publiée/déployée, les sections
suivantes complètent le portail existant. Ce sont des sous-parcours partiels ;
les [preuves datées et limites](matrice-processus-ia.md) et le
[statut unique d'exploitation](exploitation.md#7-orchestration-locale-après-le-bilan)
précisent la révision réellement vérifiée.

| Profil / section | Parcours et limite |
|---|---|
| Atelier ou Tour — Réception dépôt | Ouvrir la section repliée, figer dépôt/fenêtre/attendus, réceptionner par les commandes colis habituelles, puis clôturer après fin de fenêtre. Une réception tardive reste possible et rend l'instantané périmé sans le réécrire. Poids/contrôles restent inconnus. |
| Client — Réclamation de retard, puis Support/Tour — Instruction | Une réclamation exige les conditions de retard du dossier, pas un dossier artificiellement ouvert par le support. Attribution, faits, revue distincte, communication simulée, confirmation du seul demandeur et clôture factuelle ne valent jamais indemnisation. Une base fraîche standard contient des échéances futures : une file vide est normale. |
| Support/Tour — Avis d'indemnité dans la réclamation | Les données manquantes restent explicites. Les hypothèses sont simulées, l'avis privé est audité et devient périmé si les faits changent. Prix, profil ou exclusions absents ne sont pas remplacés par des valeurs financières par défaut. Aucun paiement. |
| Support/Tour — Qualité | Ouvrir la section et déclarer un écart sourcé ; définir action et critère avant exécution. Action et vérification exigent une référence événement/preuve serveur du même colis, non une pièce déclarative inventée. Le contrôleur distinct vérifie puis peut clore ; échec et récurrence permettent réévaluation. Aucun confinement ni levée de blocage. |
| Tous — Réseau / CO₂ | Lien local `/network`, demande et facteurs fictifs versionnés, trois scénarios. Comparatifs bloqués si référence ou alternative non admissible ; aucune économie réelle ou certification annoncée. |

Une réception autorisée crée une référence événement utilisable dans le contrôle
qualité. Un constat d'action terminé ne prouve pas automatiquement l'efficacité :
celle-ci reste une déclaration humaine distincte, sourcée et auditée. Changer de
profil efface les détails privés du DOM ; masquer un panneau seul ne serait pas
un contrôle d'accès. Les droits et transitions sont aussi vérifiés par le serveur.

### Navigation commune vers l'Atelier

Le portail commun propose aussi une entrée **Atelier de chargement et CO₂** aux
profils Atelier, Chauffeur et Superviseur connectés si `R4T_LOADING_WORKSHOP_URL`
est configurée. Terraform la renseigne avec l'URL de `loading-web` lorsque
l'Atelier existant est activé ; aucune nouvelle application n'est créée pour ce
lien. URL HTTPS obligatoire (HTTP loopback permis en local seulement), sans
identifiant, requête ni fragment. L'ouverture dans une nouvelle fenêtre ne
transfère aucun jeton ; l'Atelier conserve sa propre vérification de connexion
et d'habilitation. Sans URL, ou après déconnexion/changement vers un autre
profil, l'entrée et sa destination sont retirées. Ce lien ne déploie pas l'Atelier.

### Scan à la remise

Chaque transition de garde (réception, contrôle, sortie, chargement, livraison,
tentative, retour) se saisit dans le portail commun (`src/portal`, image
`src/terrain/Dockerfile` avec `R4T_APP=terrain`) ; l'Atelier React ne porte pas ces
commandes. Les profils Atelier, Chauffeur et Superviseur y disposent d'un bouton
**« Scanner un colis »** : caméra arrière (`getUserMedia`, `facingMode: environment`)
et décodage par l'API native `BarcodeDetector` (QR code, Code 128, EAN-13, Data
Matrix selon le navigateur), sans dépendance ajoutée. La caméra s'arrête dès la
première lecture valide, à la fermeture, sur Échap, au masquage de l'onglet et au
changement de profil. Le dossier s'ouvre avec la prochaine action autorisée mise en
évidence et focalisée : **aucune commande n'est envoyée automatiquement**. L'agent
confirme ; les preuves photo restent exigées comme avant.

`src/portal/static/parcel-code.js` n'accepte, par liste blanche, que la référence
du démonstrateur (`DEMO-001`, `GLOBAL-012` : 2 à 12 lettres, tiret, 3 à 6
chiffres), l'identifiant de suivi historique `dbo.Colis.C01` (GUID de 36 caractères,
mis en majuscules comme à l'import) ou un lien `http(s)` dont le chemin ou un
paramètre contient exactement une de ces références. EAN produit, lien ambigu ou
avec identifiants, caractères de contrôle et contenu de plus de 512 caractères sont
refusés. Le texte lu n'est jamais inséré dans la page ni transmis, et le lien jamais
ouvert : seule la référence normalisée sert à la lecture existante
`GET /tracking/parcels/{id}`, avec le jeton de l'utilisateur. Un colis inconnu ou hors
périmètre reçoit la même réponse « Colis introuvable » qu'aujourd'hui. Aucune route
ni champ d'API n'est ajouté. L'image n'est ni conservée ni envoyée : le décodage a
lieu dans le navigateur.

`BarcodeDetector` est disponible sur Chrome Android, Samsung Internet et Opera
Android, et sur Chrome macOS/ChromeOS ; pas sur Safari iOS, Firefox ni Chrome
Windows/Linux. La caméra exige un contexte sécurisé : HTTPS déployé ou
`http://127.0.0.1` en local. Un téléphone qui ouvre le lanceur local par l'adresse
réseau en HTTP n'y a pas accès. Dans ces cas, ou si l'accès est refusé, le dialogue
l'explique en français et propose une saisie manuelle soumise à la même analyse.
Un en-tête `Permissions-Policy: camera=()`, comme celui de l'Atelier React,
désactiverait aussi la caméra ; le portail n'en pose pas. Le portail ne génère pas
de QR code (pas de bibliothèque tierce) : pour un essai, en produire un hors du dépôt,
par exemple `python -m pip install segno` dans un environnement séparé puis
`segno "DEMO-004" --scale 10 --output demo-004.png`, et l'afficher sur un autre écran.

Le décodage réel n'a pas été vérifié sur téléphone dans cette livraison : le parcours
a été vérifié dans Chromium avec une caméra simulée et un détecteur simulé.
Perspective RFID, non implémentée : un portique au quai émettrait la même commande
`receive` ou `load` que le scan, avec `source=rfid` dans les données de l'événement ;
une lecture RFID seule ne vaudrait pas preuve de remise, comme la géolocalisation.

### Scénario hackathon reproductible, strictement local

L'option suivante prépare quatre colis **entièrement fictifs** et des preuves
locales isolées pour les parcours ci-dessus, sans manipulations SQL manuelles,
appel Foundry/Maps ni accès cloud. Depuis la racine du dépôt :

```powershell
python tools\run_parcel_demo.py --scenario hackathon --database .local\hackathon-20261216-neuf.db --auth-mode demo --port 8080
```

Choisir un **nom de base inexistant à chaque nouvelle démonstration**. Le lanceur
refuse une base, un sidecar SQLite ou un répertoire `<database>.proofs` déjà
présent ; il ne reprend, n'efface et ne remet à zéro aucune donnée existante.
Les preuves sont privées dans ce répertoire associé. Les dates sont calculées
relativement au lancement ; le terminal annonce les références et hypothèses.
`--auth-mode demo` utilise uniquement les profils fictifs loopback, sans fichier
de mots de passe. Omettre cette option conserve le mode password et les comptes
locaux privés habituels ; sans `--scenario`, les trois colis et la base historiques
restent inchangés. Cette option ne doit jamais être utilisée comme une migration
ou un fournisseur d'identité cloud.

| Étape de présentation | Actions et résultat attendu |
|---|---|
| Client — `DEMO-001` | Le seul colis visible est livré fictivement, avec preuve locale, mais après sa date SLA. Ouvrir le dossier et **Demander une indemnisation** ; la demande n'est pas précréée à la place du client. L'ETA de référence reste distincte de l'échéance contractuelle. |
| Support — instruction P15/P16 | Ouvrir **Instruire la réclamation**. Calculer l'avis avec les champs vides : **Incomplet**, pas un montant nul. Pour un scénario conditionnel : prix **803 centimes**, expéditeur Entreprise, destinataire Particulier, grand compte Non, volume **0 explicite**, payeur Expéditeur, exclusions Aucune **hypothèse simulée**. Résultat illustratif : **4,02 € conditionnels** ; les faits financiers restent incomplets. Aucun accord ni paiement. |
| Support/Tour/Client — volet factuel P15 | Support attribue et prépare les faits ; le Superviseur distinct examine ; Support communique en simulation ; le demandeur Client confirme l'information/livraison ; Support peut clore le seul volet factuel si tous les garde-fous sont satisfaits. L'indemnisation reste une décision humaine séparée. |
| Atelier — réception P06 | Ouvrir le manifeste `5e06cda9-6e72-5e71-80dc-0bc441005a75` : `DEMO-002` reçu, `DEMO-003` absent, `DEMO-004` inattendu. Clôturer, puis ouvrir `DEMO-003` et **Réceptionner** : réception acceptée et ancien instantané périmé, non réécrit. |
| Support/Tour — qualité P22 | Déclarer un écart sur `DEMO-002`, déjà bloqué pour anomalie synthétique. La création UI capture le colis serveur v3 ; ensuite définir hypothèse, action et critère, puis enregistrer l'action avec l'événement d'inspection `32b069ef-3439-5e23-9897-1909a3eeee97` proposé. Le Superviseur distinct contrôle sur la preuve proposée ; **Inconnu** ne démontre pas l'efficacité. Un succès déclaré puis une clôture locale ne lèvent jamais le blocage avarie. Aucun contrôle réussi n'est préparé automatiquement. |
| Réseau / CO₂ — P23 | Ouvrir `/network`, comparer les trois scénarios synthétiques ; réduire la capacité à 900 kg et constater les comparatifs **Non comparable** pour les options non admissibles. |

Le résumé P16 distingue désormais prix **hypothétique**, montant **conditionnel**
et décision humaine. La sortie originale du moteur reste disponible, inchangée,
dans un audit technique **replié et explicitement non autoritatif** : ses
formulations génériques sur un prix facturé ou un versement ne valent ni facture,
prix validé, droit acquis, avis client ou ordre de paiement. Après changement de
version du JavaScript, forcer l'actualisation du navigateur avant la présentation.

Sur mobile, la navigation distingue « Mes colis », « Dossier » et, pour Tour ou
Support, « Tournées ». Le dossier met en avant la prochaine opération et replie
les informations secondaires et l'historique. Tous les profils disposent du même
parcours complet : Expédition, Prise en charge, Préparation, Acheminement,
Livraison. Le dossier distingue étape courante, confirmations issues des
événements, étapes à venir et étapes non tracées. « Expédition enregistrée »
atteste l'existence du dossier, pas une remise physique. Un retour autorisé ajoute
sa propre étape : la livraison non effectuée n'est jamais affichée comme réussie.
Les quatre petites cartes photo réutilisent exactement `damage_fixtures.py`
du pilote de détection : intact, écrasé, déchiré et inexploitable.
Elles sont explicitement synthétiques. Au contrôle atelier, leur sélection
déclenche une véritable inférence sur le déploiement Foundry existant `llm`,
via `DamageVision`, comme l'import d'une photo.
Une sélection charge une image comme un fichier importé, avec aperçu et retrait.
L'atelier reçoit la suggestion d'état, un commentaire modifiable et un seul bouton
« Envoyer » pour confirmer le contrôle. Une image incertaine/inexploitable ou une
panne IA ne produit jamais un constat conforme : l'envoi reste indisponible.
L'envoi humain d'une anomalie crée le blocage métier ; l'IA ne valide ni une sortie,
ni une remise. L'analyse et le contrôle sont enregistrés séparément, liés à la
photo privée, à son auteur et à la version du colis. Les API conservent le contrôle
manuel historique ; l'écran propose le parcours photo.
Les preuves de livraison, d'échec et de retour restent obligatoires.
La photo n'est pas jointe à une simple réception.
L'import PNG/JPEG reste disponible ; aucune prise de vue directe n'est annoncée.

Pour activer l'analyse locale avec l'identité Azure CLI autorisée :

```powershell
$env:R4T_DAMAGE_FOUNDRY_ENDPOINT = "https://<compte-existant>.openai.azure.com"
$env:R4T_DAMAGE_FOUNDRY_DEPLOYMENT = "llm"
python tools\run_parcel_demo.py --port 8080
```

Le service n'envoie au modèle que l'image convertie en JPEG, redimensionnée et
sans métadonnées EXIF, sans identifiant de colis, outil ou jeton utilisateur.
La preuve originale reste privée. `store=false` est conservé. En Azure,
Terraform configure la MI Operations avec le rôle d'inférence sur le compte
Foundry existant ; aucun agent ou déploiement de modèle supplémentaire n'est créé.
Ce circuit ne fait pas passer une session SQL pour Entra et n'ouvre pas `/ai`/OBO.
En dev Azure, `R4T_DEMO_GALLERY=true` active les quatre visuels publics
strictement synthétiques ; les raccourcis de connexion restent absents du cloud.

### Comparateur réseau public dans le portail dev

Le même portail propose `/network` et GET/POST `/network-demo/comparison` en
environnement `local` ou `dev`, sans nouvelle application. Les trois images
persona embarquent `r4t_network` ; le lien du portail suit la configuration
serveur. Les autres environnements n'importent ni n'exposent ces routes.

Cet exercice est **public et entièrement synthétique**, distinct de l'Atelier
de chargement authentifié : trois scénarios figés, cinq paramètres bornés,
aucun import de colis, accès SQL/Fabric, écriture métier ou transfert de jeton.
Les alternatives non admissibles restent non comparables, sans gain affiché.
Les données métier et estimations de l'Atelier restent dans Fabric ; les photos
privées restent dans Blob Azure, référencées par les données Fabric.
La version cloud ne lit et n'enregistre aucun historique de décision dans le
navigateur. La consignation fictive historique est limitée à l'exercice local ;
elle ne constitue jamais une approbation métier. Aucun nouvel endpoint de
persistance n'est créé pour cette simulation publique.

### Retard client et suivi pendant l'acheminement

Client et expéditeur peuvent ouvrir une **demande d'indemnisation à instruire**
lorsqu'un retard prévisionnel frais est documenté, que l'échéance est dépassée,
ou qu'une livraison tardive est constatée. Un ancien GPS ne suffit pas à lui seul.
Une seule demande durable est ouverte par colis, visible dans son dossier et par
Support. Aucun montant ni paiement n'est décidé : le support vérifie notamment
recevabilité, exclusions et payeur, conformément à DEC-002.
Une dérive d'ETA n'est pas assimilée à un dépassement contractuel.

Pendant l'acheminement, le client voit le camion et sa trace GPS sur Azure Maps.
La projection est filtrée par droit sur le colis, tournée/camion actuellement
affectés et événement de chargement ; elle est bornée aux 30 dernières minutes
et 60 points. Aucun identifiant conducteur/camion, flotte globale ou arrêt futur
d'un autre client n'est fourni. Après deux minutes sans point, le marqueur courant
disparaît et le manque de fraîcheur est indiqué ; après livraison, la carte n'est
plus exposée. Le jeton de fond de carte passe par une route Mobility limitée à un
colis autorisé en acheminement, pas par l'accès global réservé à Tour/Support.

### Tour de contrôle

Le graphe relie les ateliers et camions à partir des remises réellement enregistrées.
Les pointillés signalent une réception attendue ; une sortie n'est pas comptée
comme une réception. Les nœuds comptent les présences confirmées, attentes, blocages
et alertes retard. Les étapes regroupent la situation courante, avec retours et
dossiers à réconcilier séparés ; une lecture textuelle des flux reste disponible.

Chaque tournée affiche le GPS horodaté, l'ETA, la progression du trajet simulé,
les colis à bord, à charger, livrés, restant à livrer, bloqués, en retour, au-delà
du seuil de retard et les dossiers à traiter. Le restant à livrer exclut blocages
et retours ; les quantités à charger/à bord sont distinguées. **100 % du trajet
n'est pas 100 % de livraisons** : seule une livraison confirmée avec preuve compte.
Les retards chiffrés reposent sur une télémétrie fraîche et le seuil strict configuré.

Pour le fil d'or : atelier → réception → contrôle → sortie vers `DEMO-T12` avec
`DEMO-TOUR` ; chauffeur → chargement → preuve photo → livraison.
Pour le retard : charger un autre colis, démarrer la tournée depuis Tour, injecter
« +22 min », attendre le prochain point et le rapprochement. Pour le rappel :
bloquer un colis chargé, constater le refus de remise, approuver le retour vers
`DEMO-TOURS`, puis le réceptionner depuis l'atelier avec une nouvelle photo.

Le même écran peut se décliner en Suivi, Tour ou Terrain via `R4T_APP`. En local,
ces espaces sont réunis volontairement dans un seul processus de démonstration ;
ce n'est pas l'architecture de déploiement.

### Moteur de règles contractuelles branché (DEC-001, FR-004, FR-013)

Le paquet `src/r4t_rules/` est appelé tel quel par `src/parcel_core/contract.py`
(détail : [moteur de règles](moteur-regles.md#intégration-dans-le-démonstrateur-colis)).

- **Date limite à la prise en charge (FR-003).** La première réception atelier
  (`receive` depuis l'étape « Prise en charge ») calcule DEC-001 si `contract_due`
  est vide, avec l'heure `occurred_at` de la commande ; l'entrée du journal
  (`to_record()`) est versée dans les données de l'événement, clé `_contract`.
  Une réception suivante (transfert) ou un rejeu ne recalcule rien. Faute de
  dimensions, distance ou pays connus du serveur, la date reste « non calculable »
  (`contract_due` vide) et le colis est signalé à la tour, jamais une date supposée.
- **Convention de stockage.** `contract_due` est la **fin du dernier jour**
  (23:59:59, heure de Paris) convertie en UTC naïf : une présentation le dernier
  jour reste dans le délai ; la date se relit avec `r4t_rules.calendar.local_day`.
- **Données de démonstration.** `seed` calcule les échéances de `DEMO-001` à
  `DEMO-003` à partir de faits fictifs mesurés, avec une prise en charge datée de
  l'initialisation (colis de Léa : gros colis 50 × 40 × 30 cm, Tours → Lyon,
  15 jours ouvrés), la distance venant d'Azure Maps quand il est disponible ; la
  commande `seed` imprime les entrées du journal.
- **Alertes de la tour.** `GET /tracking/network` (rôles Tour et Support, inchangés)
  renvoie `alerts` : colis enregistrés sans prise en charge depuis plus de 24 h et
  colis dont la prévision (ETA fraîche, sinon créneau de référence) dépasse la date
  limite, avec explication, écart en jours ouvrés et décision proposée, affichés
  en texte dans la vue Tournées. Avis consultatifs : aucune action automatique.

## Reproduire le déploiement

### Voie manuelle sans identité GitHub Actions

`AZURE_CLIENT_ID` n'est nécessaire que pour l'authentification du CI/CD GitHub.
Pour un déploiement manuel, utiliser une session Azure CLI connectée au bon tenant,
`use_oidc = false` pour les fournisseurs et un backend AzureRM configuré avec
`use_azuread_auth = true`, `use_cli = true` et `use_oidc = false`.
Les valeurs de souscription, tenant et configuration d'environnement restent
obligatoires ; il ne faut pas leur substituer l'inscription API métier.

Réutiliser le backend canonique et vérifier `terraform state list` avant tout
apply. La reprise contrôlée a adopté 57 ressources dans `dev.tfstate` avant la
release métier. Ne pas remplacer cet état par l'ancien état local et ne pas
réinitialiser son backend à partir d'un exemple. Relire son contenu à jour avant
toute mutation. Conserver `apim_enabled = true`, les identifiants adoptés et la
garde ARM de capacité active avec `fabric_skip_capacity_state_validation = true`.
Examiner le plan avant de déployer le reste. Le CAE existant est
en France Central et Azure Maps en North Europe malgré leurs noms `swc` :
ne pas les remplacer implicitement par des ressources en Sweden Central.

Cette voie ne contourne pas les autorisations Azure/Entra. La racine
`infra\parcel-access` déclare explicitement le principal Terraform propriétaire de
ses applications et service principals. Des inscriptions déjà créées sans
propriétaire peuvent nécessiter la reprise par un administrateur d'applications
Entra autorisé ; le refus 403 observé ne se résout pas en désactivant les rôles,
en réutilisant un mauvais identifiant ou en exposant le mode local en cloud.

### Alternative temporaire : comptes SQL du démonstrateur

Avec Terraform **1.9 ou ultérieur**, activer explicitement
`parcel_enabled = true`, `apim_enabled = true` et `parcel_password_auth = true`.
Le dernier paramètre vaut `false` par défaut et est refusé pour `stg`/`pro`.
Il peut être fourni par `TF_VAR_parcel_password_auth` en manuel ou la variable
GitHub `PARCEL_PASSWORD_AUTH`, gérée par `environments.dev.parcel_password_auth`
dans le bootstrap Terraform. Il n'existe aucun basculement automatique après
un refus Entra.

Ce mode ne nécessite ni `parcel_auth_audience`, ni `parcel_portal_client_id`,
ni application/SP ou attribution de rôle dans `infra\parcel-access`.
Les prérequis Entra propres à `/ai`, à l'OBO Fabric et aux identités managées
Azure restent inchangés. Un utilisateur SQL ne reçoit pas, par ce mécanisme,
un accès à l'assistant IA ou à Microsoft 365.

Le service Identity vérifie les mots de passe en base : PBKDF2-HMAC-SHA256,
600 000 itérations, sel distinct. Le rôle et le sujet proviennent du serveur,
jamais du formulaire. Les sujets fixes `demo-*` sont distincts des `oid` Entra.
Pas d'inscription publique, de compte administrateur universel ou de mot de
passe partagé versionné. Après cinq échecs, le compte est verrouillé quinze minutes ;
APIM limite aussi les appels de connexion par adresse IP.

Les sessions sont des secrets opaques aléatoires de quinze minutes, avec cinq
sessions actives au maximum par compte. Seule leur empreinte SHA-256 est stockée
en SQL. La déconnexion, la désactivation du compte, sa date d'expiration ou une
rotation invalident les accès côté serveur. Les jetons restent uniquement en
mémoire du navigateur ; les réponses ne sont pas mises en cache. Les comptes
et secrets du démonstrateur expirent après **72 heures**, sans renouvellement
implicite lors d'un redémarrage.

APIM vérifie la session auprès d'Identity et remplace systématiquement l'en-tête
de confiance. Chaque API contrôle à nouveau la session et ses droits SQL.
Le secret passerelle reste hors du navigateur. Les comptes et sessions sont
dans les tables additives `r4t_login_account` / `r4t_login_session` ; les
empreintes des mots de passe sont dans `r4t_login_credential`, avec refus SQL
explicite pour Operations/Tracking/Mobility et les jobs historiques.
Les administrateurs SQL restent de confiance : ces refus ne limitent pas
un propriétaire de base. Vérifier également les héritages Fabric et la
réplication analytique automatique avant activation cloud ; un refus SQL
ne prouve pas l'absence de copie dans OneLake ou dans son endpoint analytique.
Identity n'obtient aucun rôle workspace Fabric et
ne reçoit que les droits SQL sur ses trois tables.

**Verrou de déploiement :** `migrate` et `rotate-accounts` refusent désormais
d'initialiser des comptes dans MSSQL tant que
`parcel_password_mirroring_excluded` reste à `false` (défaut).
Ce paramètre est une attestation d'opérateur, pas une configuration de Fabric.
La réplication automatique peut exposer les tables malgré les refus SQL OLTP.
La procédure publiée par Microsoft passe par l'éditeur Fabric :
[configurer les tables répliquées](https://learn.microsoft.com/en-us/fabric/database/sql/configure-mirroring).
Le fournisseur Terraform utilisé ne réalise pas cette exclusion.

Pour préparer cette revue sans copier de secrets dans OneLake, exécuter le job
avec `parcel_migration_command = "prepare-auth-schema"` : seules les trois
tables d'authentification vides sont créées, sans compte, empreinte ou session.
L'administrateur doit alors exclure **les trois** tables `r4t_login_*` de la
réplication, appliquer puis vérifier la configuration et l'absence de copies
analytiques. Seulement après cette vérification, attester
`parcel_password_mirroring_excluded = true`, remettre la commande sur `migrate`
et exécuter le job. Ne jamais positionner l'attestation pour contourner ce verrou.

`infra\parcel_password.tf` déclare un coffre **séparé** de celui du collecteur,
les mots de passe générés, leurs lecteurs limités au secret nécessaire et la
référence APIM. Le simulateur n'accède qu'au mot de passe Worker ; seul le
migrateur reçoit le document d'initialisation des sept comptes. Leurs valeurs
figurent dans l'état Terraform privé : protéger l'état et les plans, ne jamais
les publier ni en afficher le JSON dans les journaux.
La sortie `parcel_password_bootstrap` ne donne que le nom du coffre et du secret.
Un opérateur autorisé peut récupérer ce document dans un fichier privé via Key
Vault, pas dans Git. Aucun mot de passe n'est livré dans cette documentation.

Après publication des images immuables (dont `identity`) et la reprise de l'état
historique et la revue de réplication ci-dessus, le job `migrator` crée les tables,
les comptes hachés et leurs droits.
Exécuter ensuite explicitement `seed` pour les colis et périmètres fictifs.
Une migration ne remplace jamais silencieusement les mots de passe existants.
Pour une prolongation après les 72 heures : examiner un plan remplaçant seulement
`time_static.parcel_password[0]`, puis exécuter le job avec
`parcel_migration_command = "rotate-accounts"` ; cette opération renouvelle
l'échéance et révoque les sessions. Rétablir ensuite `"migrate"`.
Pour changer les mots de passe eux-mêmes, remplacer explicitement les ressources
`random_password.parcel_login` concernées dans le même déploiement contrôlé.
La rotation de la clé passerelle nécessite également une release coordonnée.

Ce fournisseur n'est ni Entra ni un fournisseur OIDC. Il est réservé aux données
fictives du démonstrateur. Pour le mode standard, remettre
`parcel_password_auth = false`, rétablir les inscriptions et affectations Entra,
examiner le plan de retrait du service temporaire et supprimer les comptes
temporaires selon la politique de conservation retenue.

### 1. Établir le bootstrap et Entra (mode standard)

Suivre le [guide de déploiement](deploiement.md) pour le backend Terraform distant,
l'OIDC GitHub, les rôles Azure/Fabric et les variables des environnements protégés.
Ne pas créer une seconde capacité, base ou passerelle pour contourner un droit manquant.

`infra\parcel-access` est une racine Terraform distincte, avec son propre état
`dev-parcel-access.tfstate`, car l'administrateur Entra et le déployeur applicatif
n'ont pas nécessairement les mêmes privilèges. Elle crée :

- l'inscription API métier v2 et son scope `access_as_user` ;
- les six rôles utilisateurs et les rôles applicatifs distincts Worker/Gateway ;
- l'inscription SPA sans secret, ses URI de retour et son consentement délégué ;
- les affectations explicitement fournies, sans attribuer un rôle à tous les utilisateurs.

Initialiser cette racine avec les mêmes paramètres de stockage distant que le
bootstrap, mais **une clé d'état différente**. Fournir `tenant_id`,
`redirect_uris` (URLs HTTPS des portails, terminées par `/`) et `principal_roles`
(identifiants objet des comptes/groupes de test et rôles métier).
Le consentement et les affectations applicatives requièrent un administrateur
habilité ; aucun rôle d'administration d'annuaire n'est accordé au CI par ce code.
Les clients externes du démonstrateur doivent être des comptes invités du tenant,
explicitement habilités ; ce n'est pas une authentification publique par simple numéro.

### 2. Déployer les ressources puis affecter les identités

En mode Entra, reporter les sorties `parcel_auth_audience` et `parcel_portal_client_id` dans
la configuration Terraform du bootstrap pour `dev`, et configurer :

| Variable bootstrap | Utilisation |
|---|---|
| `parcel_enabled = true` | Active les trois backends et le job de migration |
| `parcel_password_auth` | Ajoute Identity et les comptes temporaires en dev ; `false` conserve Entra |
| `apim_enabled = true` | Réutilise l'APIM partagé, prérequis obligatoire |
| `parcel_auth_audience` | Client UUID de l'API métier, distinct de l'API IA |
| `parcel_portal_client_id` | Client UUID de la SPA |
| `parcel_delay_minutes` | Seuil entier, quinze par défaut |
| `parcel_eventhub_namespace` / `parcel_eventhub_name` | Métadonnées non secrètes du Custom Endpoint Fabric |

L'APIM partagé conserve ses propres prérequis IA : `api_auth_audience` et contact
éditeur valides ; ne pas leur substituer aveuglément l'inscription métier.
Le premier apply peut utiliser les images provisoires, puis le CD publie les
images applicatives. Les inscriptions Entra peuvent être créées avant ces ressources.

En mode Entra uniquement, après création des identités Azure, appliquer à nouveau `infra\parcel-access`
avec `gateway_principal_id` égal à la sortie `apim_principal_id` et
`worker_principal_ids` contenant l'identifiant objet du simulateur.
Les backends comparent l'`oid` du JWT passerelle à cette identité système,
puis valident séparément le JWT utilisateur transmis. Un en-tête forgé ne suffit pas.
Le rôle applicatif Gateway et le rôle Worker sont affectés sur **l'API métier**.

Les backends ont un rôle workspace Viewer, complété par des droits SQL explicites
sur les tables utiles. Le job migrateur a les droits de déploiement nécessaires.
Les identités historiques du collecteur/simulateur conservent les rôles Fabric
existants : ce lot ne promet donc pas une isolation SQL parfaite de tous les jobs.
Le paramètre du tenant autorisant les service principals Fabric doit aussi être actif.

### 3. Exécuter la migration et l'initialisation explicites

Le CD construit une image par composant, conserve son digest OCI puis applique
`component_images` par Terraform. Aucun `az containerapp update --image` ne remplace
la configuration gérée. Le manifeste `release-images.json` est conservé comme
artefact de release ; le redéploiement doit fournir les mêmes digests pour réutiliser
exactement les mêmes images. Le plan d'infrastructure préserve la release existante.
Un apply manuel doit lui aussi fournir ce manifeste dans `component_images` :
sans lui, Terraform reprend les images provisoires, pas les services métier.

Le job `migrator`, défini dans Terraform, exécute normalement
`python -m parcel_core.manage migrate`. Il crée les tables `r4t_*` absentes et
les utilisateurs/droits SQL, puis le CD attend son succès avant les sondes applicatives.
Les SID des utilisateurs SQL applicatifs sont issus des **client IDs**, pas des
object IDs Entra, selon le [contrat Fabric SQL](https://learn.microsoft.com/en-us/fabric/database/sql/authentication).
Il n'effectue pas de migration destructive ou de mise à jour automatique d'un ancien
schéma `r4t_*` : toute évolution ultérieure de ce schéma devra avoir sa migration.

Pour peupler les trois colis fictifs en cloud, configurer dans Terraform
`parcel_migration_command = "seed"` et `parcel_demo_bindings`, puis exécuter
manuellement le job. Les bindings sont de la forme
`{ "<object-id-compte-test>" = ["warehouse", "DEMO-TOURS"] }`, ou `parcel` /
`DEMO-001` et `tour` / `DEMO-TOUR` selon le profil. Ne pas utiliser les identités
`demo-*` locales comme des comptes Entra. Remettre ensuite le job sur `migrate`
par Terraform. `seed` en cloud appelle réellement Azure Maps et échoue explicitement
si ce service n'est pas accessible ; aucun trajet de test n'est substitué.

`import-existing` est une autre commande explicite du même job, à n'exécuter
qu'après contrôle du schéma `dbo.Colis` du bacpac.

### 4. Brancher les flux externes et constater le résultat

Renseigner les noms non secrets du Custom Endpoint Entra Fabric dans Terraform ;
le producteur utilise l'identité managée du simulateur, pas une chaîne SAS.
Le point d'entrée doit avoir été déployé avant d'en fournir les métadonnées.
Ne pas extraire/publier ses clés pour accélérer ce raccordement.

Lancer manuellement le job Simulator pour la démonstration ; une exécution est
bornée à environ 55 minutes et cesse de produire des points pour un trajet terminé.
Le job Collector utilise `GET /events` et `x-functions-key` lu dans Key Vault.
Il accepte une liste JSON, ou un objet `events`/`value` contenant une liste,
avec un `id` chaîne stable par événement. Un format différent ou un identifiant
réutilisé avec un contenu contradictoire provoque une erreur visible, pas une
qualification inventée. La traduction du texte libre en rappel/zone/gravité reste
à raccorder au contrat des coachs et au chantier IA ; le rappel démontré ici est
une décision ciblée et tracée du superviseur.

Avant de déclarer le cloud opérationnel, constater : migration réussie,
`/readyz` des trois services, connexion des six profils réellement affectés,
refus des accès directs au backend, route issue d'Azure Maps, positions présentes
dans Eventhouse, affichage du retard et scénario de rappel/retour.
Les sondes de l'API IA conservent leur exigence propre de readiness : ce lot ne la
déclare pas prête sans ses vrais providers.

## Validation et limites

```powershell
python -m pip install -r tests\requirements.txt
python -m pytest tests\unit tests\acceptance -q
python tools\export_parcel_openapi.py
terraform -chdir=infra validate
terraform -chdir=infra test
terraform -chdir=infra\parcel-access validate
terraform -chdir=infra\parcel-access test
```

Les contrats APIM JSON sont générés depuis les vraies routes FastAPI par
`tools\export_parcel_openapi.py` ; les régénérer après modification d'API.
Les tests Terraform utilisent des fournisseurs simulés, sans créer de ressources.
Les dix images sont construites et leurs imports Python vérifiés en CI.
Le [run de validation de la livraison](https://github.com/dorianb04/r4tcolisexpressRouge/actions/runs/49672854829)
confirme les jobs `app-tests` et `terraform-static`. Son statut global reste en
échec sur les contrôles Checkov préexistants du stockage, non neutralisés ici.
Cela ne valide pas les identités, les flux ou le fonctionnement des services en
cloud. Le CD s'arrête actuellement avant Terraform faute de variable
`AZURE_CLIENT_ID` dans l'environnement GitHub `dev`.

La rétention existante des positions reste d'un jour. Un job Terraform autonome
nettoie les positions SQL et les payloads GPS de l'outbox toutes les quinze minutes,
indépendamment du simulateur et de l'API des coachs. L'expiration de messages non
publiés est signalée sans conserver leurs coordonnées. Ce n'est pas une purge exactement à
la fin de chaque tournée et doit être challengée avec les coachs. Les preuves et le
journal métier ont un cycle différent ; ne pas les purger comme des positions GPS.
Le démonstrateur utilise uniquement des données synthétiques.

## Atelier de chargement React : estimation carburant et CO₂e

L'Atelier (`src/terrain`, API `src/api/app`) possède un onglet **CO₂** à côté
du trajet et un indicateur d'impact visible au-dessus des onglets. Ce raccordement
est distinct du comparateur de trois réseaux fictifs P23 du portail :
il estime uniquement le départ du véhicule sélectionné et les colis réellement
retenus par le calculateur de chargement, sans comparaison de gains.

Les nouveaux paramètres liés au véhicule sont persistés dans
`TransportSimulationVehicleEnergyProfiles` : identifiant du catalogue, énergie,
consommation moyenne en L/100 km, facteur en kgCO₂e/L, périmètre, provenance,
statut d'hypothèse et version. Les profils initiaux sont **des hypothèses
génériques de simulation**, pas des fiches constructeur : fourgon diesel B7
10 L/100 km, compact diesel B7 7 L/100 km, facteur indicatif de 3,10 kgCO₂e/L
amont et combustion inclus. Ce facteur reste à confirmer dans Base Empreinte
pour un usage réel. Il n'est jamais additionné une seconde fois à une émission
de combustion. Les dimensions et capacités de chargement restent celles du
catalogue serveur existant ; elles ne sont pas réinterprétées par ce calcul.

À la création du plan, le programme estime la distance entre les arrêts retenus
dans leur ordre, inclut le retour à vide au dépôt, puis applique un coefficient
géographique de 1,25 explicitement affiché. **Ce n'est pas une distance routière
Azure Maps**, ni un repli après échec Maps. Le coefficient est une hypothèse,
pas une caractéristique du véhicule. Si un kilométrage routier est connu,
l'opérateur peut saisir ce seul total **aller et retour compris** dans l'onglet.
Sans coordonnées exploitables, la distance est à compléter, pas nulle.
La saisie manuelle n'invente pas de ventilation chargé/vide.

Formules décimales sans arrondi intermédiaire :
`litres = km × consommation / 100` ;
`kgCO₂e = litres × facteur`. Affichage arrondi à trois décimales.
Pas de coefficient inventé selon chauffeur, météo ou taux de remplissage.
Ralenti, réfrigération, fabrication, entrepôt et robot sont exclus.
Les colis non retenus restent dénombrés : leurs futurs transports sont hors
périmètre ; aucune économie à service équivalent n'est déduite d'un camion
moins émetteur mais moins chargé.

L'estimation et le profil utilisé sont des instantanés persistés dans le plan.
`POST /api/plans/{id}/emissions` attend sa version et, facultativement,
`total_distance_km`. L'identité et la propriété du plan sont vérifiées avant
lecture du profil. Le navigateur ne fournit jamais les facteurs.
Un recalcul incrémente la version de manière concurrente contrôlée et ajoute
une entrée au journal (acteur, version du calcul/profil, méthode et distance) ;
il ne réserve pas de colis, ne modifie pas le chargement, le budget ou les SLA.
Relire un plan ne recalcule pas silencieusement son ancienne estimation.
Profil absent/invalide, coordonnées absentes et erreur de stockage sont
explicitement distingués ; aucun résultat zéro de remplacement.

**Initialisation additive, avec l'identité de déploiement autorisée uniquement :**

```powershell
$env:PYTHONPATH = "src\api;src"
# R4T_SIMULATION_DB_URL : connexion existante autorisée, jamais un secret dans git.
python -m app.init_store
```

Cette commande crée les tables de simulation manquantes et insère les deux profils
si absents, sans écraser un profil déjà configuré. L'identité runtime cloud
ne crée et ne peuple aucune table. `src/api/schema.sql` inclut aussi le DDL
additif ; le DDL seul ne peuple pas les profils, l'initialiseur explicite reste
nécessaire. `/readyz` vérifie la présence de la table.
Un nouveau véhicule de catalogue doit recevoir un profil documenté en base ;
aucune route publique de modification des profils n'est ajoutée.

Le schéma et les profils ont été appliqués uniquement à la base locale ignorée
`.local/loading-carbon.db`. **Aucune migration, donnée ou image cloud n'a été
modifiée pour ce raccordement.** Suivi du déploiement dans le hub d'exploitation.
