# Integration HTTP IA — perimetre Nora

Cette couche **ne remplace pas l'API metier de Nicolas**. Elle n'implemente ni
stockage colis, ni paiement, ni optimiseur, ni lecture de mails, ni envoi.
Les cinq operations sont consultatives. Les applications persona et le registre
Fabric/Rayfin ont une autre frontiere de confiance.

## Contrats HTTP

Toutes les routes `/ai` exigent un access token Entra **v2**, signe RS256, du
tenant et de l'audience API exacts. La signature, `iss`, `tid`, `aud`, `exp`, `nbf`,
`iat`, `oid`, `sub`, `ver` et les roles sont controles. Les jetons ARM, Graph,
Foundry et Fabric ne constituent pas des jetons pour cette API. Aucun en-tete de
principal ni secret partage ne contourne ces controles. Le seul transport du
jeton utilisateur par APIM est soumis a la double validation decrite ci-dessous.

La racine Terraform `infra/ai-access` declare les roles ci-dessous. Leurs
attributions restent explicites, approuvees par le proprietaire ; aucun role
n'est deduit du RACI ni du compte utilise pour deployer.

| POST | Role | Corps JSON |
| --- | --- | --- |
| `/ai/claims/classify` | `R4T.Support` | `{"parcel_id":"P1","text":"..."}` |
| `/ai/parcels/P1/support-draft` | `R4T.Support` | `{"message":"..."}` |
| `/ai/parcels/P1/guard` | `R4T.Support` | `{"draft":"..."}` |
| `/ai/incidents/qualify` | `R4T.Tour` | `{"text":"..."}` |
| `/ai/incidents/I1/explain` | `R4T.Tour` | `{"optimizer_proposal":{...}}` |

Les champs supplementaires (`evidence`, `warehouses`, `roles`, etc.) sont refuses.
Le texte est limite a 20 000 caracteres ; la proposition optimiseur a 64 Kio JSON.
Les identifiants sont limites a 128 caracteres ASCII alphanumeriques, `_` et `-`.
Le serveur compose limite le corps complet a 128 Kio, meme en transfert fragmente.
Le texte et la proposition optimiseur restent des **entrees non fiables** :
aucune instruction qu'ils contiennent n'autorise une action.

Chaque resultat a cette enveloppe :

```json
{
  "advisory_only": true,
  "execution_authorized": false,
  "human_review_status": "not_recorded",
  "http_audit_event_id": "...",
  "result": {
    "audit_event_id": "...",
    "requires_human": true
  }
}
```

Le contenu de `result` est le contrat existant de `GovernedAI` : classification,
confiance, routes, raisons, garde, citations et provenance selon l'operation.
Lire **tous** ses indicateurs de risque et d'erreur. Un HTTP 200 signifie que
l'operation consultative et ses audits ont abouti, pas que le modele a reussi,
qu'un humain a approuve ou qu'un courrier est envoye. Un brouillon bloque conserve
sa garde et `sendable_text=null`. Meme un brouillon autorise par la garde n'est
pas une autorisation transactionnelle. Une explication Tour exige toujours
l'approbation humaine dans le service metier, hors de ces routes.

Erreurs : `401` jeton absent/invalide, `403` role insuffisant, `404` ressource
absente **ou non visible**, `413` corps trop volumineux, `422` entree invalide,
`503` identite non configuree, clefs Entra indisponibles, preuve/service/politique
ou audit obligatoire indisponible. Aucun detail d'exception ni corps client n'est
recopie dans les erreurs. Aucun resultat n'est retourne si la persistence
obligatoire echoue. Ne pas rejouer automatiquement les generations apres une
rupture reseau : un evenement a pu etre persiste avant la rupture.

## Brancher les services reels

Signatures dans `r4t_ai.http` :

```python
create_app(*, identity: EntraSettings | None = None,
           services: ServiceBindings | None = None,
           gateway: ApimSettings | None = None) -> FastAPI

create_router(*, authenticate: EntraAuthenticator,
              services: ServiceBindings | None) -> APIRouter

build_azure_services(
    *, evidence: EvidenceProvider, warehouses: WarehouseProvider,
    ready: Callable[[], bool], policy_loader: Callable[[], dict] | None = None,
    policy_provider: Callable[[Principal], ActiveFabricPolicy] | None = None,
    journal_factory: Callable[[Principal | None], AuditJournal] | None = None,
    settings: Settings | None = None, transport: AzureTransport | None = None,
) -> ServiceBindings
```

Exemple de composition **dans l'API proprietaire**, avec ses vrais
adaptateurs, et non des implementations fictives :

```python
from r4t_ai.fabricpolicy import FabricPolicyProvider
from r4t_ai.http import EntraSettings, build_azure_services, create_app

# Autorisation + lectures metier et registre fournis par leurs proprietaires.
services = build_azure_services(
    evidence=business_evidence_provider,
    warehouses=business_warehouse_provider,
    policy_provider=FabricPolicyProvider.from_env(),
    ready=check_owner_dependencies,
)
app = create_app(identity=EntraSettings.from_env(), services=services)
```

`policy_provider(principal)` est appele a chaque requete, avant l'inference ; une
requete capture une seule version, ensuite validee par `DecisionService`.
L'alternative historique `policy_loader()` reste injectable pour un autre
adaptateur proprietaire ou des tests : choisir **exactement un** des deux.
La composition Fabric n'utilise jamais `load_policy()` ni le JSON local.
`api.main.compose_business_api(evidence=..., warehouses=..., ready=...)` fournit
ce raccordement avec les trois vrais adaptateurs metier requis.

### Fabric delegue et OBO sans secret

Le registre deploye expose `getActivePolicy()` :
`{revision, policyId, policyJson, sha256}`. Il exige un jeton **utilisateur
delegue** Power BI avec `Item.Execute.All`, du tenant proprietaire, et le droit
Execute sur l'AppBackend. Un jeton applicatif MI ne remplace jamais ce jeton.

Le chemin implemente est :

1. Verifier le jeton utilisateur de l'API et ses roles ; conserver son assertion
   uniquement en memoire pendant la requete, hors representation de `Principal`.
2. `ManagedIdentityObo` utilise une **UAMI ACA** pour obtenir une assertion de
   client `api://AzureADTokenExchange/.default`. Ce n'est pas le jeton transmis
   a Fabric : cette assertion authentifie l'application API aupres d'Entra.
3. MSAL Python `acquire_token_on_behalf_of` echange le **jeton utilisateur API**
   avec cette assertion de client, pour le scope delegue exact
   `https://analysis.windows.net/powerbi/api/Item.Execute.All`.
4. Un processus Node 24, SDK Rayfin officiel **2.1.0**, ouvre une session isolee
   `storage:false`, appelle `signInWithEntraToken`, puis uniquement
   `client.functions.getActivePolicy.invoke()`, et ferme la session.
5. Python verifie revision positive, identifiant UUID, SHA-256 des **octets UTF-8
   exacts** de `policyJson`, absence de cles JSON dupliquees/non-finies, provenance
   `fabric-apps-rayfin`, schema IA et version approuvee du modele Decision.
   Le journal de la vraie decision conserve version, revision, policy ID et hash.

Chaque requete cree son application/cache MSAL et son client SDK. Aucun jeton
utilisateur, de refresh, d'assertion ou de session n'est persiste, mis en variable
d'environnement, place dans une ligne de commande ou partage entre utilisateurs.
Le jeton delegue Fabric passe au processus SDK par **stdin** ; stdout ne contient
que la politique. Les diagnostics SDK sont supprimes, stderr n'est pas retransmis.
Le SDK gere son enveloppe et ses en-tetes officiels : aucun endpoint Python
interne invente, aucun `UserDataAuthToken`. Les redirections sont refusees et les
requetes SDK restent sous le backend configure. Une absence de consentement,
de scope, de droit Execute, de version active ou une integrite invalide donne
un echec ferme, **jamais** un repli local/app-only.

Le schema IA valide les seuils utilises ici. Les objets `tariff_grid` et `calendar`
ne sont pas interpretes ni utilises pour calculer des droits, prix ou dates.
Leurs consommateurs metier doivent les valider et refuser leurs etats
`unconfigured` ; la presence d'une politique active ne les rend pas configures.

### Provisionnement de l'identite IA

`infra/ai-access` gere uniquement `r4t-ai-api` et son enterprise application,
avec un etat AzureRM distinct (`dev-ai-access.tfstate`). Cette racine ne gere ni
les identites `r4t-parcel-*`, ni les Container Apps existantes, ni le service APIM.
Le principal Terraform est proprietaire explicite des deux nouveaux objets
Entra. La configuration n'accorde aucun droit annuaire au principal Terraform.

Elle declare les jetons v2, `api://<client-id>/access_as_user`, les roles
utilisateur Support/Tour, la permission **deleguee** Power BI `Item.Execute.All`
et la federation de l'UAMI API (son **object/principal ID**). Aucun secret client
n'est cree. Declarer une permission ne donne ni consentement, ni droit Execute
Fabric. `principal_roles={}` n'affecte aucun utilisateur ou groupe.

L'enterprise application accepte les jetons MI sans role pour le transport APIM :
ce n'est pas une autorisation d'appeler les fonctions IA. Le backend exige
toujours l'object ID signe de la MI APIM exacte, puis verifie separement le vrai
jeton utilisateur, son scope et son role Support/Tour. Ne pas activer
`app_role_assignment_required` sans faire evoluer ce contrat MI.

Initialiser cette racine avec le backend approuve et une cle distincte, puis
appliquer le plan examine :

```powershell
terraform -chdir=infra\ai-access init -backend-config="<backend.hcl>" -backend-config="key=dev-ai-access.tfstate"
terraform -chdir=infra\ai-access plan -var-file="<identite-ia.tfvars>" -out="<identite-ia.tfplan>"
terraform -chdir=infra\ai-access apply "<identite-ia.tfplan>"
```

Le fichier prive reprend `terraform.tfvars.example` avec les vrais identifiants.
Reporter la sortie `api_auth_audience` dans `api_auth_audience` de la racine
infrastructure et dans l'audience du client utilisateur. Un client existant doit
demander `api_scope`, dont l'ID de permission est expose par `api_scope_id` ;
aucune inscription cliente n'est ajoutee implicitement.
Ne pas appliquer globalement la racine infrastructure avec un etat partiel :
identifier d'abord l'etat proprietaire des ressources deja deployees.

**Prerequis restant sous le controle du proprietaire :**

- l'application API monolocataire doit emettre des access tokens v2 et etre
  l'audience du jeton utilisateur echange ; `R4T_OBO_CLIENT_ID` est son client ID ;
- elle doit posseder l'autorisation **deleguee** Power BI `Item.Execute.All` avec
  consentement habilite ; le client utilisateur doit disposer du consentement
  du scope API utilise, par exemple `access_as_user` ;
- l'UAMI designee doit etre affectee a ACA ; creer sur l'application API une
  federated identity credential avec issuer
  `https://login.microsoftonline.com/<tenant>/v2.0`, subject = **principal/object
  ID UAMI** (pas son client ID), audience `api://AzureADTokenExchange` ;
- l'utilisateur doit avoir Execute sur l'AppBackend et le registre doit avoir
  une activation reelle ; `externalEntraExchange:true` est declare cote registre.

Ces primitives sont documentees par Microsoft :
[OBO](https://learn.microsoft.com/entra/identity-platform/v2-oauth2-on-behalf-of-flow),
[application faisant confiance a une MI](https://learn.microsoft.com/entra/workload-id/workload-identity-federation-config-app-trust-managed-identity),
[echange Fabric delegue](https://learn.microsoft.com/fabric/apps/fabric-authentication).
Leur combinaison est implementee et testee hors ligne ; **aucun consentement,
echange OBO distant, Execute utilisateur ou parcours Fabric de production n'est
demontre par ces tests**. Le consentement, Execute et la politique active restent
a valider, comme les fournisseurs metier manquants ; une lecture MI directe
ne les remplace pas.

`EvidenceProvider.read(principal, kind, resource_id)` doit **autoriser l'acteur
sur cette ressource avant de lire les donnees**, puis retourner
`TrustedEvidence(kind, resource_id, data)` avec des faits metier non vides.
`kind` vaut `parcel` ou `incident`. Un retour d'une autre ressource est refuse.
Lever `ResourceNotVisible` pour une ressource absente ou interdite, sans permettre
son enumeration ; `ProviderUnavailable` en cas d'indisponibilite.
La classification controle aussi le droit sur le colis, sans faire d'une
reference extraite du texte une preuve d'identite. Le dossier peut contenir
uniquement des informations que l'acteur est autorise a consulter.

`WarehouseProvider.permitted_warehouses(principal)` retourne un dictionnaire
non vide `{id_metier: nom_metier}` des entrepots accessibles, depuis la source
de reference. Aucun nom extrait d'un message ni liste de six entrepots inventee
ne remplace cette source. `ready()` doit controler la disponibilite reelle des
adaptateurs, du registre et de l'audit ; il ne remplace jamais l'autorisation
effectuee a chaque lecture.

`build_azure_services` compose `AzureTransport`, `DecisionService`, `AgentService`
et `GovernedAI`, sans creer d'agent. Versions attendues par defaut :
`r4t-support-v1:1` et `r4t-tour-de-controle-v1:1`. Une composition manuelle de
`ServiceBindings` permet de selectionner d'autres versions nommees de ces deux
agents et d'injecter d'autres transports, journaux ou adaptateurs. Les politiques
et services sont du code de composition de confiance, jamais importes depuis une
chaine executable en variable d'environnement.

Pour monter seulement le routeur dans l'API de Nicolas :

```python
from r4t_ai.http import EntraAuthenticator, create_router

authenticate = EntraAuthenticator(EntraSettings.from_env())
app.include_router(create_router(authenticate=authenticate, services=services))
```

Dans ce dernier cas, l'API hote doit aussi appliquer la limite de corps
(`RequestSizeLimit` peut etre ajoute comme middleware), supprimer les valeurs
d'entree des erreurs de validation, proteger sa propre documentation OpenAPI,
desactiver les logs de corps/jetons et configurer `Cache-Control: no-store`.
Elle ne doit pas ajouter un chemin alternatif non garde vers les memes operations.

## Frontiere APIM production-like

Contrat confirme avec le proprietaire infrastructure :

| Variable backend | Valeur |
| --- | --- |
| `R4T_REQUIRE_APIM` | `true` quand APIM est active ; `false` par defaut hors APIM |
| `R4T_APIM_PRINCIPAL_ID` | UUID **object/principal ID** exact de la MI APIM |
| `R4T_API_TENANT_ID` | Tenant commun de l'API, de la MI et des utilisateurs |
| `R4T_API_AUDIENCE` | **UUID client ID exact** de l'API dans ce mode, pas `api://...` |

APIM valide d'abord le JWT utilisateur destine a l'API. Il **ecrase** tout
`X-R4T-User-Authorization` fourni par le client avec l'Authorization originale,
puis `authentication-managed-identity(resource="api://<API-clientUUID>")`
remplace `Authorization` par le jeton MI. L'inscription API doit demander des
access tokens v2, y compris pour cette MI ; son audience emise est l'UUID API.

Le backend refuse de lire le jeton utilisateur transmis avant d'avoir verifie
cryptographiquement le jeton MI : RS256/JWKS du tenant, issuer v2, audience exacte,
validite temporelle et `oid` egal a `R4T_APIM_PRINCIPAL_ID`, **sans claim `scp`**.
L'allowlist de cet object ID suffit : aucun role `Gateway.Invoke` ni attribution
Graph n'est exige. Un JWT utilisateur direct, une autre MI ou un en-tete seul
ne franchit pas cette verification.

Il exige ensuite exactement un `X-R4T-User-Authorization: Bearer <JWT>`, revalide
independamment sa signature, son tenant, son audience, ses dates, ses roles et
son scope delegue, et conserve **l'identite utilisateur**, jamais celle de la
passerelle, pour le metier, OBO et l'audit. Les roles de la MI ne conferent aucun
droit utilisateur. Les en-tetes d'autorisation dupliques sont refuses ; aucun de
ces jetons n'est journalise. APIM/Application Insights doivent egalement exclure
**les deux** en-tetes et les corps du tracing et du diagnostic.

Configuration incomplete/invalide en mode APIM : demarrage refuse, pas de repli
sur l'acces direct. Hors APIM, seul `Authorization` est pris en compte et le
mode local historique est conserve. `/healthz` et `/readyz` restent des sondes
directes sans donnees metier ; toute route IA et la specification OpenAPI sont
protegees. La restriction reseau de l'ingress ACA est une defense supplementaire
du proprietaire infra, pas un remplacement de cette double validation.
Les quotas/rate limits et le choix du SKU APIM appartiennent a l'infrastructure ;
ce code ne pretend pas activer des policies non prises en charge par Consumption.

### Deployer la passerelle

[`infra/apim.tf`](../infra/apim.tf) livre la passerelle **Basic v2**, choisie pour
ce dev production-like : identite systeme, HTTPS, JWT v2 du tenant/audience API,
scope delegue `access_as_user`, role Support ou Tour, limitation partagee a
10 appels/minute et par utilisateur a 5 appels/minute par defaut. Les limites
distribuees APIM sont approximatives et ne remplacent pas le traitement des 429
Foundry. Ce ne sont ni un quota journalier ni une reservation de capacite.

L'API publiee est exclusivement `/ai`. Le backend reste `<ACA>/ai` : le prefixe
n'est ajoute qu'une fois et aucun appel ne reboucle sur la passerelle. Les URL
metier `R4T_API_URL` existantes ne sont pas redirigees vers ces cinq seules routes ;
la facade des autres routes appartient a leur proprietaire. La sortie Terraform
`api_gateway_url` fournit la base APIM, ou `null` si elle est desactivee.
Les cinq routes IA directes ACA exigent quand meme la MI APIM lorsque ce mode est
actif ; les sondes ne contournent pas cette verification.

Le contrat [`ai.openapi.json`](../infra/api/ai.openapi.json) est exporte du vrai
serveur, sans les sondes, par `tools/export_ai_openapi.py`. La CI controle sa
synchronisation. APIM importe OpenAPI 3.1 sans en appliquer toutes les semantiques :
la policy impose l'authentification explicitement et laisse la validation du JSON
et des modeles a Pydantic. La limite du corps reste **128 Kio**, comme le backend.
La verification de taille APIM repose sur Content-Length ; le middleware backend
borne aussi les corps fragmentes. Aucune validation de schema APIM incomplete
n'est presentee comme une garantie metier.

Application Insights utilise la MI de la passerelle et le role
`Monitoring Metrics Publisher`, limite a cette ressource. La correlation est W3C ;
corps et en-tetes ne sont pas captures, l'IP client n'est pas journalisee, les
erreurs sont conservees et les autres traces echantillonnees a 20 %. Les URL
peuvent encore contenir des identifiants de ressource : appliquer les droits et
la retention adequats a la telemetrie et ne pas activer de tracing de jetons.

Configuration non secrete dans `environments.dev` du fichier local
`infra/bootstrap/terraform.tfvars`, a partir de l'exemple fourni. Le bootstrap
publie les variables GitHub correspondantes au niveau du depot et de
l'environnement `dev` : le job PR doit lire les memes valeurs que le CD dev.
Ne pas creer une seconde passerelle hors Terraform ni saisir des valeurs
divergentes directement dans GitHub.

| Champ `environments.dev` du bootstrap | Variable GitHub |
| --- | --- |
| `apim_enabled = true` | `APIM_ENABLED=true` |
| `apim_publisher_email` | `APIM_PUBLISHER_EMAIL` : contact equipe |
| `api_auth_audience` | `API_AUTH_AUDIENCE` : UUID API v2 |
| `fabric_registry_backend_url` | `FABRIC_REGISTRY_BACKEND_URL` |
| `fabric_registry_publishable_key` | `FABRIC_REGISTRY_PUBLISHABLE_KEY` : cle publique SDK |
| `fabric_skip_capacity_state_validation` | `FABRIC_SKIP_CAPACITY_STATE_VALIDATION` : garde ARM Active, opt-in |

Le bootstrap/action transmet ces valeurs a Terraform puis a ACA, y compris les
client IDs OBO/API/UAMI et le principal ID APIM. Cela **ne cree pas** l'inscription
Entra, la FIC, les consentements ni les fournisseurs metier. APIM reste desactive
par defaut pour ne pas engager de cout sans configuration explicite. Le test de
fumee du CD exige maintenant `/readyz` pour l'API : une composition non branchee
ne peut plus etre annoncee disponible grace a son seul `/healthz`.

Basic v2 represente environ **0,27 USD/heure, soit 197 USD/730 heures en plus du
reste du socle**, hors taxes, franchises et eventuels depassements. Le budget
Azure de 300 reste une alerte, pas un plafond garanti. Ce niveau dispose d'un SLA
mais pas de l'integration reseau privee de Standard v2 : ce n'est pas une
certification de production ni une promesse d'isolation reseau.

**Etat distant au 16/12/2026 : cinq operations IA publiees et vraie image active.**
La passerelle Basic v2 expose les cinq POST documentes ci-dessus sous
`https://apim-dev-swc-r4t-clxp-0f36.azure-api.net/ai`.
La release Terraform ciblee a cree l'API, sa policy, son logger, son diagnostic
et le droit technique de publication des metriques, puis mis a jour l'ACA API.
Elle n'a detruit aucune ressource ni redeploye les applications persona ou les jobs.

La plateforme peut etre creee avant l'inscription Entra de l'API. Le controle
de l'UUID et des jetons v2 reste obligatoire sur
`azurerm_api_management_api.ai` : cette separation n'autorise ni audience de
remplacement ni publication anonyme.

L'etat principal utilise maintenant le backend Azure prive `tfstate/dev.tfstate`.
La reprise par imports des ressources configurees existantes est terminee :
**57 instances de ressources gerees**, incluant les cinq creations de cette
release, sans ecrasement de l'etat APIM. Les elements historiquement hors de cette
racine restent hors gestion. Les definitions KQL ont ete exportees avant et apres
la release : `DatabaseProperties.json` et `DatabaseSchema.kql` sont strictement
identiques. Aucune definition Eventstream n'a ete republiee.
Le bootstrap minimal a cree le stockage
d'etat, son conteneur prive et le droit de donnees de l'operateur limite a ce
conteneur. Son etat local est aussi sauvegarde dans le blob `bootstrap.tfstate`
du meme conteneur ; la copie a ete verifiee. Reprendre ces etats existants avant
de completer le bootstrap ou l'adoption, plutot que repartir d'un etat vide.

Cette operation n'a pas installe OIDC ni applique le bootstrap des variables
GitHub. La propagation de `FABRIC_SKIP_CAPACITY_STATE_VALIDATION` est maintenant
prevue dans le bootstrap et l'action d'initialisation, mais doit etre configuree
par le proprietaire avant reprise de la CD. Conserver `apim_enabled = true`
et les identifiants existants dans les prochaines executions sur cet etat.
La CD reste suspendue. Le plan global conserve des mises a jour des trois webs,
des deux jobs, d'Eventstream et de la carte, exclues de cette release.
La policy APIM presente aussi un ecart de serialisation XML apres lecture par
Azure (indentation et guillemets des expressions), sans changement de regle
dans le plan examine. Ne pas appliquer globalement ces ecarts sans revue.

La racine `infra/ai-access` a cree ses quatre ressources dans
`tfstate/dev-ai-access.tfstate`, sans modifier les applications metier :

| Sortie | Valeur |
| --- | --- |
| `api_auth_audience` | `63a10b3a-7687-42a5-88ea-5d982d70067f` |
| `api_scope` | `api://63a10b3a-7687-42a5-88ea-5d982d70067f/access_as_user` |
| `api_scope_id` | `54889933-851e-5d3e-b17d-2b66495f5dfd` |

L'application et l'enterprise application ont un proprietaire explicite, et la
FIC designe la MI API existante. Aucune attribution utilisateur, aucun
consentement Fabric ni client utilisateur n'a ete ajoute implicitement.
Ces identifiants ne prouvent pas un parcours OBO ou IA fonctionnel.

Le backend ACA `ca-api-clxp-dev-0f36`, revision active `0000003`, utilise
`crdevswcr4tclxp0f36.azurecr.io/r4t-api@sha256:b6cae790aff83c30456cc7f676aca2b54f32feffa15f20bbf3675dd0fe6a40bf`.
Cette image Python remplace uniquement le placeholder de l'API. Les valeurs
reelles du serveur/catalogue SQL, d'Eventhouse, du backend Fabric/Rayfin, de
l'audience et de la MI APIM sont transmises par Terraform, sans endpoint invente.
L'historique de reprise du socle est dans
[`deploiement.md`, section 5](deploiement.md).

La republication demandee le 16/12 a produit le build ACR `dtn` depuis
`dc1c87ee17e05d0e4c6980a356045e3aab52c8f0`. Le plan Terraform examine a modifie
uniquement l'image de l'API : environnement et identite inchanges, aucune autre
ressource modifiee. La nouvelle revision recoit 100 % du trafic ; le plan cible
suivant ne propose aucun changement. Cela ne valide pas un plan global.

Les lectures HTTP sur cette revision active donnent `/healthz` **200**
(`{"status":"alive"}`), `/readyz` **503**. Les POST anonymes vers
`/ai/claims/classify` sont refuses **401**, sur APIM comme directement sur ACA,
y compris avec un `X-R4T-User-Authorization` forge. Ces refus ne valident pas
un parcours avec de vrais jetons utilisateur et MI.

Le host Python `api.main:app` compose maintenant les adaptateurs de preuves
metier SQL, l'autorisation par acteur Entra, Fabric OBO, Foundry et l'audit.
Cela ne prouve ni la compatibilite du schema SQL live, ni les droits de lecture,
ni une politique active. Le catalogue Fabric expose `dbo.Entrepots(Id, C02)`
avec les noms explicitement fictifs du jeu d'amorcage, mais ne contient pas
encore `dbo.r4t_access`. Aucun droit utilisateur ne peut etre deduit de ces
six entrepots. La readiness reste fermee tant que les vraies autorisations et
les autres dependances obligatoires ne sont pas disponibles.

Avant reprise de la CD, finaliser avec les proprietaires les ACL metier, les
attributions utilisateur approuvees, les consentements, Execute et la politique
active, puis revoir le plan complet. Verifier ensuite les vrais jetons/roles/MI,
les tailles et 429, puis un parcours delegue avec donnees metier autorisees.

## Audit et exploitation

Par defaut `build_azure_services` exige `AI_AUDIT_BLOB_ENDPOINT` et
`AI_AUDIT_CONTAINER`. Il cree un `BlobAuditJournal` par acteur verifie, avec
`actor="entra:"+principal.object_id`, puis persiste un evenement de correlation
HTTP sous `service:r4t-http`. L'identite objet Entra reste dans le stockage prive
d'audit, jamais dans les sorties utilisateur ; la correlation HTTP utilise son
empreinte. Les deux persistences doivent reussir avant de retourner le resultat.
Si seule la seconde echoue, le premier evenement peut deja exister.
`journal_factory(principal)` est le point d'injection pour un stockage equivalent ;
`journal_factory(None)` fournit le journal de correlation. Un journal JSONL local
est possible pour des tests, mais **n'est pas un audit central durable**.

Les journaux conservent les empreintes, la version de politique et les decisions,
pas les corps des courriels ni les brouillons. Le stockage des resultats a afficher
aux operateurs releve du dossier metier autorise ; aucun navigateur anonyme ou
lecteur d'evenements d'audit n'est expose ici. Aucune route d'approbation humaine
n'est inventee : `human_validation` reste `null`. Les vrais ecrans et evenements
de revue doivent etre relies a la ressource et a l'evenement initial autorises par
Nicolas/Marion, jamais a un simple booleen fourni dans le corps d'une requete.

Variables non secretes :

- `R4T_API_TENANT_ID` : UUID canonique du tenant ;
- `R4T_API_AUDIENCE` : UUID de l'application API ou `api://<UUID>`, selon le jeton
  d'acces de son inscription ; ce n'est pas l'identifiant de l'application web ;
- `AI_AUDIT_BLOB_ENDPOINT`, `AI_AUDIT_CONTAINER` : stockage d'audit prive ;
- `R4T_OBO_CLIENT_ID` : client ID application API, identique a son audience
  (ou a la partie UUID de l'audience URI hors mode APIM) ;
- `R4T_OBO_MANAGED_IDENTITY_CLIENT_ID` : **client ID UAMI ACA** utilisee comme
  credential federe, distinct du principal ID configure dans la FIC ;
- `R4T_FABRIC_BACKEND_URL` : URL AppBackend HTTPS exacte de
  [registre-parametres.md](registre-parametres.md), jamais l'URL du site statique ;
- `R4T_FABRIC_PUBLISHABLE_KEY` : cle **publique** de routage obtenue dans les
  metadonnees de deploiement, pas un secret ni une autorisation ;
- `R4T_REQUIRE_APIM`, `R4T_APIM_PRINCIPAL_ID` : controles precedents ;
- les variables `FOUNDRY_*`, `AI_SEARCH_*`, `AZURE_CLIENT_ID`, `AZURE_TENANT_ID`
  decrites dans [ia-nora.md](ia-nora.md) ;
- `PORT` : port HTTP du conteneur, `8080` par defaut.

L'identite managee ACA porte les droits Foundry/Search et Blob. En local, le
transport utilise Azure CLI dans le tenant configure. Le SSO Fabric du registre
est distinct du jeton de l'appelant API.

`src/api/main.py` est un **hote non configure volontairement** : il charge
l'identite mais aucun adaptateur metier n'existe dans ce perimetre. Ajouter des
variables ne cree pas magiquement les fournisseurs manquants. Remplacer sa
composition dans le code avec les contrats ci-dessus avant une mise en service.
Sans cela `/healthz` retourne 200 (processus vivant), `/readyz` retourne 503 et
aucune operation IA n'est disponible. Le CD doit sonder **la readiness** avant
de considerer le parcours fonctionnel ; son seul smoke test `/healthz` n'y suffit
pas. L'inscription Entra/audience, les roles et les fournisseurs reels restent
des prerequis externes, pas des succes demontres par les tests.

Le serveur compose expose seulement `/openapi.json`, protege par les memes
jetons et roles ; aucun Swagger/ReDoc externe, CORS generique, formulaire admin
anonyme, route d'envoi ou d'application n'est active.

Depuis la racine :

```powershell
python -m pip install -r tests\requirements.txt -r src\api\requirements-test.txt
python -m pytest tests\unit\test_http.py tests\unit\test_fabricpolicy.py tests\acceptance\test_http_governance.py -q
npm --prefix src\api\fabric-client ci --ignore-scripts
npm --prefix src\api\fabric-client test
python -m uvicorn api.main:app --app-dir src --host 127.0.0.1 --port 8080 --no-access-log
docker build -f src\api\Dockerfile -t r4t-api src
```

Le contexte Docker est `src`, comme le CD existant. L'image multi-stage Python
3.12 / Node 24 installe les dependances declarees et le lockfile SDK 2.1.0,
embarque le module et ses ressources sans `pyproject.toml` racine, s'execute sans
root et exclut fichiers d'environnement, caches et journaux via
`Dockerfile.dockerignore`. Elle n'embarque ni secret ni donnees d'audit. Ajouter
`-r ../src/api/requirements-test.txt` dans `tests/requirements.txt` est le
branchement requis pour les tests CI (le proprietaire du manifeste le fait).
MSAL est une dependance directe dans `src/api/requirements.txt` ; aucun manifeste
racine n'est modifie. Les tests Fabric Python sont dans
`tests/unit/test_fabricpolicy.py` ; les tests SDK utilisent le runner Node natif.
Les tests utilisent des preuves synthetiques et des doublures de transport,
jamais un backend colis fictif de production. Ils ne certifient ni les droits
Azure deployes ni les performances du parcours reel.
