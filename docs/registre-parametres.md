# Registre des paramètres — exploitation Nora

## État réellement constaté le 15 décembre 2026

Le registre est une **Fabric App Rayfin 2.1.0 réellement déployée**, pas une Power Apps Code App,
ni le fichier Python local rebaptisé en registre de production.

| Ressource | Identifiant / adresse |
|---|---|
| Tenant | `c85c5d86-e320-4e18-ac8a-a18da3f2b54d` |
| Workspace capacité Sweden Central | `17750ac0-667d-4758-af2d-a8c7f9d34528` — R4TColisExpress |
| AppBackend | `223d55aa-d759-4c4d-8f8a-349381c11996` — r4t-parameter-registry |
| Base SQL **propre au registre** | `6c9add75-276f-4ed5-a84c-991686f89191` — r4t-parameter-registry |
| Functions | `4620199b-31b6-48bf-a46e-01b5fcb31400` |
| Interface protégée | <https://elfin-lily-b1d8f912c0-swedencentral.webapp.fabricapps.net> |
| Portail | <https://app.fabric.microsoft.com/groups/17750ac0-667d-4758-af2d-a8c7f9d34528/appbackends/223d55aa-d759-4c4d-8f8a-349381c11996?ctid=c85c5d86-e320-4e18-ac8a-a18da3f2b54d> |

Base backend HTTPS :

```text
https://swedencentral.pbidedicated.windows.net/v1/tenants/c85c5d86-e320-4e18-ac8a-a18da3f2b54d/workspaces/17750ac0-667d-4758-af2d-a8c7f9d34528/appbackends/223d55aa-d759-4c4d-8f8a-349381c11996/BaaSService/
```

Le déploiement CLI a confirmé `runtime`, `data`, `staticHosting`, `functions: success`.
La lecture REST de l'élément a confirmé son type AppBackend et son identifiant ; le statut
management répond HTTP 200. L'adresse web affiche effectivement l'écran Fabric
« This app is private ». Ces vérifications **ne prouvent pas** une ouverture de session utilisateur,
une lecture des tables ni une invocation SQL applicative.

La mise à jour de l'interface SSO a été publiée **sur le même item**, par
`rayfin up staticapp deploy --skip-build`, déploiement `deploy-20261215214951-e860850a`.
Aucun schéma, rôle, consentement, compte ou paramètre Entra n'a été changé.
Après publication, les métadonnées confirment `auth.enabled`, `auth.fabric.enabled`,
`externalEntraExchange`, `data.enabled`, `functions.enabled`, `staticHosting.enabled` à `true`,
`staticHosting.anonymousAccess` à `false`, et la base propre
`6c9add75-276f-4ed5-a84c-991686f89191`.
Une requête navigateur anonyme (`Accept: text/html`) reçoit HTTP 200 et l'écran
« This app is private » ; une requête sans cet en-tête reçoit HTTP 401
`Authentication required`. Ce sont des contrôles d'hébergement protégé, pas une session applicative.

Attention : `rayfin up status --json` a associé dans son champ `database` la première base
du workspace, celle des colis (`45abf7f0-e176-4309-be92-2fb2b7bd6ddb`).
Ne pas utiliser ce champ comme instruction de connexion. La liste REST des éléments confirme
la base distincte du registre ci-dessus. Aucun connecteur, aucune chaîne de connexion à la base
des colis, aucun appel Foundry ni aucune lecture de mails n'ont été ajoutés dans cette application.

## Ouverture native dans Fabric : action minimale

1. Ouvrir le lien **Portail** ci-dessus, qui fixe le tenant propriétaire avec `ctid`,
   dans une session Fabric du tenant Box Radar. Le compte doit disposer de
   **Run and interact / Execute** sur cet item ; un responsable habilité peut accorder
   cette permission sans accorder l'administration du workspace.
2. Dans Fabric, le SDK officiel récupère la session de la fenêtre hôte au démarrage
   (`initEmbeddedAuth`) : aucune fenêtre de connexion n'est ouverte automatiquement.
   Une identité non vérifiée n'est pas publiée pendant cette initialisation.
3. Si le transfert n'aboutit pas, le bouton de connexion explicite relance le flux
   officiel et affiche le message d'erreur. Hors portail, ce clic peut ouvrir le broker
   Fabric ; si le navigateur interne le bloque, utiliser le navigateur habituel.
   **Le SSO Fabric natif ne nécessite pas une nouvelle inscription Entra.**
4. Après connexion, l'interface indique séparément la lecture des versions,
   des activations et des fonctions/rôles. Une panne Functions ne masque plus les
   données effectivement lisibles ; une lecture d'activations échouée n'affirme
   ni l'absence de version active ni l'inactivité des versions affichées.
5. Si les fonctions répondent mais qu'aucun rôle applicatif n'est attribué, le mode
   **lecture seule** est explicite. L'accès au portail ne confère pas le droit d'écrire.
   Le sujet SSO de la session est visible pour une attribution contrôlée par le responsable.

Les jetons restent uniquement en mémoire (`storage: false`, `multiTabSync: false`) :
pas de stockage local de session, pas de jeton saisi ou affiché par l'interface.
Les changements de session sont observés et l'observateur est désinscrit au démontage ;
une ancienne lecture ne peut remplacer les résultats d'une actualisation plus récente.
Le tenant est propagé dans les coordonnées publiques de diagnostic, y compris sans
configuration runtime injectée.
**Aucune ouverture de session SSO ni lecture SQL distante réussie n'a encore été observée
par cette validation** ; les contrôles ci-dessus ne doivent pas être présentés comme une recette métier.

## Authentification : blocage concret, pas de contournement

Le déploiement a utilisé exclusivement la session Azure CLI déjà ouverte sous
`Alans@DIAx15157562.OnMicrosoft.com`, via `RAYFIN_TOKEN` en mémoire.
Aucun changement de compte, connexion interactive, consentement, élévation de droits ou
stockage de jeton dans le dépôt n'a été exécuté.

1. Le jeton Fabric existant permet les opérations de gestion, mais ne contient pas
   `Item.Execute.All`. L'échange applicatif officiel a échoué :
   **`AUTH_FAILED: Entra authentication failed.`**
2. L'acquisition du scope délégué
   `https://analysis.windows.net/powerbi/api/Item.Execute.All` avec la même session a échoué :
   **AADSTS65002**, consentement entre l'application Microsoft Azure CLI
   `04b07795-8ddb-461a-bbee-02f9e1bf7b46` et la ressource Power BI
   `00000009-0000-0000-c000-000000000000` soumis à préautorisation par le propriétaire de l'API.
   Horodatage `2026-12-15 21:09:14Z`, corrélation `877e8260-4d05-47d8-b989-998cd39f1764`.
   Répéter `az login` avec ce scope n'est pas une résolution garantie.

### Action exacte du responsable Entra

AADSTS65002 ne se corrige **pas** en accordant un consentement administrateur supplémentaire
à Azure CLI : la préautorisation entre ces deux applications Microsoft appartient au
propriétaire Microsoft de l'API, pas à l'administrateur du tenant.
La [remédiation Microsoft pour 65002](https://login.microsoftonline.com/error?code=65002)
demande d'utiliser un identifiant d'application propre au tenant.

Pour un outil de vérification **délégué** externe, le responsable habilité peut :

1. Dans **Microsoft Entra ID → Inscriptions d'applications → Nouvelle inscription**, créer
   une application **monolocataire** appartenant au tenant Box Radar, et configurer la plateforme
   cliente et son URI de redirection correspondant au client réellement utilisé
   (par exemple application bureau avec `http://localhost`, flux authorization code + PKCE).
2. Dans **Autorisations API**, ajouter **Power BI Service → Autorisations déléguées →
   Item.Execute.All**, pas une autorisation d'application.
3. Faire vérifier et approuver ce seul consentement par l'administrateur autorisé si la
   politique du tenant l'exige, puis acquérir le jeton avec le **nouveau client ID** et
   le tenant Box Radar. Ne pas réutiliser l'identifiant Microsoft Azure CLI.
4. Faire attribuer à l'utilisateur concerné **Run and interact / Execute** sur l'AppBackend
   par son propriétaire ou un responsable habilité, sans le promouvoir administrateur de workspace.

Si l'exigence est de conserver Azure CLI comme client Microsoft, ouvrir un ticket Microsoft
avec les deux application IDs, l'horodatage et la corrélation ci-dessus : seul le propriétaire
Microsoft peut examiner cette préautorisation. Aucune de ces actions n'a été exécutée
automatiquement. Une inscription dédiée reste un accès **utilisateur délégué** et ne rend
toujours pas compatible le pull par identité managée. Pour l'interface existante, essayer
d'abord le SSO Fabric normal, sans créer de nouvelle inscription.

La voie normale de l'interface est le SSO Fabric natif décrit plus haut, avec popup seulement
sur action explicite lorsque nécessaire. Le chemin externe exige un **jeton utilisateur délégué**, émis dans
le tenant propriétaire, pour l'audience Fabric/Power BI acceptée, avec `Item.Execute.All`,
ainsi que la permission **Execute** sur l'AppBackend. Les jetons app-only / service principal
et donc une identité managée Container Apps ne sont **pas acceptés** par cet échange.

**Limite d'architecture persistante** : le pull autonome par identité managée
de l'API Python n'a pas de chemin d'authentification Rayfin documenté compatible.
Ne pas installer une passerelle secrète, conserver le refresh token d'une personne, publier un
endpoint anonyme, copier les paramètres dans un autre store ou présenter le repli JSON comme
un registre de production. Le raccordement API délégué/OBO est traité séparément par
l'intégrateur API ; son implémentation ne prouve pas une connexion live à ce registre
et ne résout pas un traitement de fond sans utilisateur.

## Modèle immuable et permissions

Deux entités, dans la base du registre uniquement :

* `RegistryPolicy` / `dbo.RegistryPolicies` :
  `id` UUID, `version` unique, `payload` JSON borné à 4000 caractères, `sha256`,
  `createdAt` UTC serveur, `actor` sujet SSO serveur, `provenance`.
  Une insertion crée un brouillon ; aucun update/delete applicatif n'existe.
* `RegistryActivation` / `dbo.RegistryActivations` :
  `id` UUID, `revision` entier unique, `policyId`, `activatedAt` UTC serveur, `actor`, `reason`.
  Chaque ligne est à la fois l'activation et son événement d'audit.
  La plus grande révision détermine la version active.

Les permissions GraphQL des deux entités sont **authenticated/read seulement**.
Les fonctions d'écriture vérifient le sujet de `ctx.user.id` contre les listes serveur
`rayfin/functions/src/role-bindings.json` avant toute requête SQL.
Ces listes sont initialement vides : aucune auto-attribution, aucun rôle Nora inventé.
Un mainteneur autorisé doit y inscrire les sujets SSO vérifiés, séparément dans `authors`
et `activators`, puis redéployer. L'interface affiche à chacun son propre sujet via
`registryCapabilities`, ou via les métadonnées de sa propre session SDK si Functions
est indisponible ; ne jamais déduire ce sujet d'un jeton décodé ou d'une adresse supposée.

L'activation reçoit `expectedRevision`. Un **seul INSERT conditionnel paramétré** vérifie
la révision courante et la présence du brouillon. La contrainte unique sur `revision`
arbitre deux requêtes simultanées : pas d'écrasement silencieux. Un conflit exige une relecture
et une nouvelle décision de l'utilisateur, jamais un retry automatique avec une révision remplacée.
Un retour arrière consiste à activer une ancienne version avec une nouvelle révision.
Les identifiants d'acteurs sont des données personnelles pseudonymisées : accès interne,
usage d'audit seulement. L'immutabilité est applicative ; les administrateurs SQL restent
privilégiés, ce n'est pas un stockage WORM.

Les écritures utilisent `ctx.sql` uniquement parce que le client GraphQL ne fournit ni
validation atomique de l'activation ni écriture privilégiée préservant les entités read-only.
**Le raw SQL Functions est expérimental et doit être activé côté service pour ce tenant.**
Sa disponibilité effective et les écritures métier ne sont pas prouvées tant que la connexion
utilisateur est bloquée. Si le service renvoie « No SQL ticket was issued… », ne pas ouvrir
les mutations GraphQL : demander l'activation supportée au responsable Fabric.

## Paramètres et provenance

`src/initial-policy.json` est une **proposition non publiée**, issue des seuils initiaux de la
spécification : automatic `0,85`, human_validates `0,60`, guard_block `0,30`.
Il n'a pas été inséré ni activé à distance ; aucune approbation humaine n'est revendiquée.
La grille tarifaire et le calendrier sont explicitement `status: unconfigured`, sans tarifs,
jours ouvrés ou jours fériés inventés.

Le schéma accepte exclusivement les propriétés :

```text
policy_version, question_version, model_version, source, registry,
thresholds: { automatic, human_validates, guard_block },
tariff_grid: { status, currency: EUR, entries: [{ code, price_eur }] },
calendar: { status, timezone, working_weekdays: [1..7], holidays: [YYYY-MM-DD] }
```

`registry` vaut `fabric-apps-rayfin`. Les chaînes et collections sont bornées.
Invariants : `0 <= human_validates < automatic <= 1`, `0 <= guard_block <= 1`,
version non vide, montants positifs ou nuls au centime, codes uniques, fuseau IANA réel,
dates civiles valides, jours uniques, cohérence entre statut et contenu.
Les propriétés inconnues sont refusées. Aucune expression, script, fonction ou SQL fourni
par un utilisateur n'est évalué. Un consommateur de tarifs/calendrier doit refuser
`unconfigured`, pas lui substituer une règle prétendument approuvée.

## Contrat de lecture pour l'intégrateur API

Surface supportée : SDK TypeScript **2.1.0**, authentification utilisateur déléguée.
L'URL ci-dessus est celle du backend, pas celle du site statique.

```typescript
const client = RayfinClient.create({
  baseUrl, publishableKey,
  auth: browserSession({ storage: false, multiTabSync: false }),
  services: { functions: functionsService<AppFunctionsSchema>() },
});
try {
  await signInWithEntraToken(client.auth, { entraToken: delegatedUserToken });
  const active = await client.functions.getActivePolicy.invoke();
  // active = { revision: number, policyId: string, policyJson: string, sha256: string }
  const policy = JSON.parse(active.policyJson);
  // Vérifier SHA-256 UTF-8, le schéma et l'état configuré des composants utilisés.
  // Journaliser policy.policy_version + active.revision + active.sha256 avec la décision.
} finally {
  client.dispose();
}
```

Imports : `RayfinClient` depuis `@microsoft/rayfin-client`, `browserSession` depuis
`@microsoft/rayfin-auth`, `signInWithEntraToken` depuis `@microsoft/rayfin-auth-provider-fabric`,
`functionsService` depuis `@microsoft/rayfin-functions`, contrat généré
`rayfin/functions/src/types.ts`. Le SDK gère l'enveloppe d'invocation ; ne pas inventer un
endpoint Python stable à partir d'une route interne du SDK.
Une session distincte en mémoire par utilisateur ; jamais de client mutable partagé entre utilisateurs.
`getActivePolicy` renvoie `NO_ACTIVE_POLICY` tant qu'aucune activation n'existe,
et `REGISTRY_INTEGRITY_ERROR` si la version référencée manque ou si son hash est incohérent.
Pas de repli silencieux en production.

Autres fonctions : `registryCapabilities()` ; `createPolicyDraft({policyJson, provenance})` ;
`activatePolicy({policyId, expectedRevision, reason})`. Le motif et la provenance sont obligatoires,
les acteurs ne sont jamais des paramètres d'entrée.

## CI et reprise opérationnelle

Depuis `apps/parameter-registry`, avec Node.js 24 LTS :

```powershell
npm ci
npm --prefix rayfin/functions ci
npm test
npm run build
npm run lint
```

`npm run build:fabric` est le même build effectif, utilisé par le déploiement.
Les deux manifests/lockfiles sont propres à cette application ; aucun manifest ou CI racine
n'a été modifié. Les tests vérifient validation, autorisation, audit, version dupliquée,
activation obsolète, retour arrière, lecture active et intégrité. Ils exécutent les INSERT
sur SQLite en mémoire après adaptation des noms SQL/horloge : **pas une preuve de conformité
ni de concurrence sous charge MSSQL distante**.

**Contrôle checkout propre effectué :** copie des seuls fichiers publiables, sans
`.env`, checkpoint de déploiement, métadonnées runtime, déclaration de secrets, dépendances
ou caches de compilation ; installation des deux lockfiles avec les deux commandes `npm ci`
ci-dessus ; puis les trois scripts ont réussi avec les accès réseau Node désactivés et les
variables de configuration/authentification cloud retirées.
Résultat : **33 tests (25 backend, 8 frontend)**, build et lint réussis.
Les composants frontend couvrent l'initialisation embarquée sans popup, l'invalidation de
session et la désinscription, le lien du tenant et l'erreur de connexion explicite,
les lectures partielles de HomePage et le mode lecteur.
Il n'y a pas de test E2E navigateur, de popup SSO réel, de test HomePage complet ou
d'intégration Fabric dans cette suite locale.

Le build exécute `tsc -b rayfin/functions && tsc -b && vite build` :
il **typecheck et compile le backend Functions et ses entités référencées** (émission locale
des fichiers JavaScript et déclarations), puis typecheck et bundle le frontend.
Il ne régénère pas le contrat d'invocation SDK : `rayfin/functions/src/types.ts`, produit par
l'outil officiel, est un **fichier publiable versionné**, non un fichier ignoré requis en CI.
Aucun générateur cloud ni fichier sensible ignoré n'est nécessaire aux trois scripts.

Pour modifier les signatures Functions, exécuter `npx rayfin functions init` sans `--force` :
le CLI régénère `types.ts` sans écraser les fonctions ; ce contrat public est versionné.
Les `.env*`, `local.settings.json`, `.deployments.json`, métadonnées de runtime, déclarations
de secrets générées, builds, caches et dépendances sont exclus. Aucun secret serveur n'est
requis par l'implémentation ; le mot de passe fictif du template a été supprimé avec son
service d'authentification simulée. Ne jamais afficher de jetons ni les copier dans la documentation.

Redéploiement dans la session Azure CLI correcte, sans nouvelle connexion :

```powershell
$env:RAYFIN_TOKEN = az account get-access-token --resource https://api.fabric.microsoft.com --query accessToken -o tsv
npx rayfin up --workspace-id 17750ac0-667d-4758-af2d-a8c7f9d34528 --tenant c85c5d86-e320-4e18-ac8a-a18da3f2b54d --yes --output plain
npx rayfin up status --json
```

Préserver le checkpoint local ignoré `.deployments.json` : il contient l'identifiant confirmé
du déploiement. Sur un autre poste, réassocier explicitement **cet item**, ne pas recréer une
application par nom après un résultat incertain. Ne pas utiliser `--force`, changer la capacité
ou le dialecte, accorder des droits ou changer de compte pour contourner une erreur.
`npm run verify:live` constate le rejet sans session par le SDK (`NO_REFRESH_TOKEN` pour data
et Functions), puis tente l'échange avec le jeton en mémoire. Ce rejet client ne prouve pas
un contrôle réseau des mutations ; le jeton management actuel est insuffisant,
conformément au blocage décrit plus haut. Dernière validation locale : **33 tests, build
TypeScript/Vite et lint sans erreur ni avertissement**.

**Actions humaines restantes** : ouverture SSO avec un compte habilité ; attribution contrôlée
des rôles serveur ; test distant de la lecture et des écritures/raw SQL ; création du brouillon
initial avec provenance réelle puis activation explicite ; confirmation des tarifs/calendrier ;
recette du contrat API délégué/OBO, sans prétendre rendre compatible un pull MI autonome.

## Sources officielles consultées

* [Fabric Apps : présentation](https://learn.microsoft.com/en-us/fabric/apps/overview)
* [Création](https://learn.microsoft.com/en-us/fabric/apps/create-app)
* [Déploiement](https://learn.microsoft.com/en-us/fabric/apps/deploy-app)
* [Authentification et absence de support app-only](https://learn.microsoft.com/en-us/fabric/apps/authentication)
* [Functions et SQL dans la base propre](https://learn.microsoft.com/en-us/fabric/apps/functions)
* [Exigences du jeton délégué](https://rayfin.ai/docs/auth/entra-token)
* [Raw SQL expérimental](https://rayfin.ai/docs/functions/raw-sql)

Les références installées des packages Rayfin 2.1.0 ont également été vérifiées avant implémentation.
