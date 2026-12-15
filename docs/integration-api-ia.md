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
principal transmis par un proxy ni secret partage ne contourne ces controles.

Les roles d'application proposes ci-dessous doivent etre declares et attribues
par **Dorian** ; le code ne cree aucune inscription ou attribution Entra.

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
           services: ServiceBindings | None = None) -> FastAPI

create_router(*, authenticate: EntraAuthenticator,
              services: ServiceBindings | None) -> APIRouter

build_azure_services(
    *, evidence: EvidenceProvider, warehouses: WarehouseProvider,
    policy_loader: Callable[[], dict], ready: Callable[[], bool],
    journal_factory: Callable[[Principal | None], AuditJournal] | None = None,
    settings: Settings | None = None, transport: AzureTransport | None = None,
) -> ServiceBindings
```

Exemple de composition a realiser **dans l'API proprietaire**, avec ses vrais
adaptateurs, et non des implementations fictives :

```python
from r4t_ai.http import EntraSettings, build_azure_services, create_app

# Autorisation + lectures metier et registre fournis par leurs proprietaires.
services = build_azure_services(
    evidence=business_evidence_provider,
    warehouses=business_warehouse_provider,
    policy_loader=load_active_validated_policy,
    ready=check_owner_dependencies,
)
app = create_app(identity=EntraSettings.from_env(), services=services)
```

`policy_loader()` est appele a chaque requete, avant l'inference ; une requete
capture une seule version validee par `DecisionService`. Le lecteur du registre
doit lever une erreur si aucune politique active autorisee n'est disponible :
pas de repli implicite sur une politique locale. Un cache versionne eventuel
releve du lecteur proprietaire.

**Limite Fabric Apps confirmee le 15/12/2026 :** le registre deploye expose la
fonction `getActivePolicy`, dont le resultat est
`{revision, policyId, policyJson, sha256}`. Son invocation exige un jeton
**delegue** Fabric/Power BI avec `Item.Execute.All` et le droit Execute sur
l'element. L'echange direct d'un jeton applicatif/service principal, y compris
celui de l'identite managee Container Apps, n'est pas pris en charge.
`build_azure_services` ne pretend donc pas lire ce registre sous l'identite
managee et n'implemente ni contournement par secret ni repli silencieux.
Le mode d'acces de l'API a la politique active reste une **decision
d'architecture humaine bloquante**. Un futur adaptateur delegue devra verifier
la structure de `policyJson`, son empreinte `sha256` et sa version, puis retourner
la politique validee ; la seule disponibilite du site SSO ne leve pas ce blocage.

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
python -m pytest tests\unit\test_http.py tests\acceptance\test_http_governance.py -q
python -m uvicorn api.main:app --app-dir src --host 127.0.0.1 --port 8080 --no-access-log
docker build -f src\api\Dockerfile -t r4t-api src
```

Le contexte Docker est `src`, comme le CD existant. L'image installe les
dependances declarees, embarque le module et ses ressources sans `pyproject.toml`
racine, s'execute sans root et n'embarque ni secret ni donnees d'audit. Ajouter
`-r ../src/api/requirements-test.txt` dans `tests/requirements.txt` est le
branchement requis pour les tests CI (le proprietaire du manifeste le fait).
Les tests utilisent des preuves synthetiques et des doublures de transport,
jamais un backend colis fictif de production. Ils ne certifient ni les droits
Azure deployes ni les performances du parcours reel.
