# Démonstrateur de suivi des colis

## Périmètre et état de livraison

Ce guide complète le [processus métier et ses hypothèses](processus-metier-colis.md).
Il décrit le code du démonstrateur, pas un environnement Azure déjà opérationnel.

| Capacité | Réalisation | Vérification |
|---|---|---|
| Réception, contrôle apparent, sortie, réception du transfert | API Operations et portail | Scénarios locaux automatisés ; réception, contrôle et sortie depuis le profil atelier dans le navigateur |
| Chargement, remise avec photo, tentative, rappel ciblé et retour approuvé | API Operations, preuves privées et journal | Scénarios locaux automatisés ; chargement/livraison depuis le profil chauffeur et rappel/refus/retour depuis Tour vérifiés dans le navigateur |
| Accès client, expéditeur, atelier, chauffeur, superviseur et support | Entra en cloud ; profils fictifs uniquement en local | Filtrage métier et validation JWT testés localement ; connexion au tenant à valider |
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

## Frontières techniques

```mermaid
flowchart LR
    U["Portails Suivi / Terrain / Tour"] --> G["APIM partagé · JWT Entra"]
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
python tools\run_parcel_demo.py --port 8080
```

Ouvrir `http://127.0.0.1:8080`. Le lanceur écoute uniquement sur la boucle locale.
Il génère un secret de session éphémère, utilise SQLite et des trajets de test
explicitement étiquetés, sans appel Azure Maps. Les données synthétiques persistent
dans `.local` ; une relance ne remet pas les colis à leur état initial.

Les six boutons de profils sont des identités fictives locales, pas un mécanisme
de connexion cloud. Les clients/expéditeurs ne voient que `DEMO-001`, l'atelier le
dépôt de test, le chauffeur sa tournée et ses transferts attendus. Les profils
Tour et Support ont une vue globale ; Support n'a pas les actions de décision.

Pour le fil d'or : atelier → réception → contrôle → sortie vers `DEMO-T12` avec
`DEMO-TOUR` ; chauffeur → chargement → preuve photo → livraison.
Pour le retard : charger un autre colis, démarrer la tournée depuis Tour, injecter
« +22 min », attendre le prochain point et le rapprochement. Pour le rappel :
bloquer un colis chargé, constater le refus de remise, approuver le retour vers
`DEMO-TOURS`, puis le réceptionner depuis l'atelier avec une nouvelle photo.

Le même écran peut se décliner en Suivi, Tour ou Terrain via `R4T_APP`. En local,
ces espaces sont réunis volontairement dans un seul processus de démonstration ;
ce n'est pas l'architecture de déploiement.

## Reproduire le déploiement

### Voie manuelle sans identité GitHub Actions

`AZURE_CLIENT_ID` n'est nécessaire que pour l'authentification du CI/CD GitHub.
Pour un déploiement manuel, utiliser une session Azure CLI connectée au bon tenant,
`use_oidc = false` pour les fournisseurs et un backend AzureRM configuré avec
`use_azuread_auth = true`, `use_cli = true` et `use_oidc = false`.
Les valeurs de souscription, tenant et configuration d'environnement restent
obligatoires ; il ne faut pas leur substituer l'inscription API métier.

Réutiliser le backend canonique et vérifier `terraform state list` avant tout
apply. Au contrôle du 16 décembre, `dev.tfstate` ne contient que la passerelle
APIM et deux data sources : les autres ressources Azure existantes ne sont pas
encore adoptées. Conserver `apim_enabled = true`, identifier leur état propriétaire
et examiner les imports et le plan avant de déployer le reste. Le CAE existant est
en France Central et Azure Maps en North Europe malgré leurs noms `swc` :
ne pas les remplacer implicitement par des ressources en Sweden Central.

Cette voie ne contourne pas les autorisations Azure/Entra. La racine
`infra\parcel-access` déclare explicitement le principal Terraform propriétaire de
ses applications et service principals. Des inscriptions déjà créées sans
propriétaire peuvent nécessiter la reprise par un administrateur d'applications
Entra autorisé ; le refus 403 observé ne se résout pas en désactivant les rôles,
en réutilisant un mauvais identifiant ou en exposant le mode local en cloud.

### 1. Établir le bootstrap et Entra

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

Reporter les sorties `parcel_auth_audience` et `parcel_portal_client_id` dans
la configuration Terraform du bootstrap pour `dev`, et configurer :

| Variable bootstrap | Utilisation |
|---|---|
| `parcel_enabled = true` | Active les trois backends et le job de migration |
| `apim_enabled = true` | Réutilise l'APIM partagé, prérequis obligatoire |
| `parcel_auth_audience` | Client UUID de l'API métier, distinct de l'API IA |
| `parcel_portal_client_id` | Client UUID de la SPA |
| `parcel_delay_minutes` | Seuil entier, quinze par défaut |
| `parcel_eventhub_namespace` / `parcel_eventhub_name` | Métadonnées non secrètes du Custom Endpoint Fabric |

L'APIM partagé conserve ses propres prérequis IA : `api_auth_audience` et contact
éditeur valides ; ne pas leur substituer aveuglément l'inscription métier.
Le premier apply peut utiliser les images provisoires, puis le CD publie les
images applicatives. Les inscriptions Entra peuvent être créées avant ces ressources.

Après création des identités Azure, appliquer à nouveau `infra\parcel-access`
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
