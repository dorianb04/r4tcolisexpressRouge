# Tour de contrôle — Fabric App Rayfin (`apps/tour-controle`)

## Déploiement constaté le 16 décembre 2026

| Ressource | Valeur |
|---|---|
| AppBackend | `336cc356-84b7-4422-823b-c9ce3826f4ad` — r4t-tour-controle (workspace `17750ac0-667d-4758-af2d-a8c7f9d34528`) |
| Portail Fabric | <https://app.fabric.microsoft.com/groups/17750ac0-667d-4758-af2d-a8c7f9d34528/appbackends/336cc356-84b7-4422-823b-c9ce3826f4ad?ctid=c85c5d86-e320-4e18-ac8a-a18da3f2b54d> |
| Site protégé | <https://green-hover-aa4c03682a-swedencentral.webapp.fabricapps.net> (HTTP 401 sans session) |

`rayfin up` : runtime, data, connectors, staticHosting, functions → `success`.
Preuve du connecteur : `rayfin connector inspect --name colis --entity Colis --rows 2` lit `dbo.Colis`.
**Non encore observé par l'agent** : une session SSO dans le navigateur et une invocation de fonction
déployée (aucun compte navigateur disponible). À vérifier en ouvrant le portail ci-dessus.

## Données : connexion native à `R4TColisExpress`

* Connecteur Rayfin `colis` de type `fabric-sqldatabase`, **lecture seule**, authentification
  **déléguée** (chaque lecture s'exécute sous l'identité de l'utilisateur connecté).
  Entités générées par `npm run gen:connector` depuis `rayfin/connectors/colis/metadata.json` :
  `Colis`, `Expediteurs`, `TypologieClients`, `HistoriqueColis`, `Camions`, `Entrepots`,
  `r4t_position`, `r4t_transfer`, `r4t_event`, `r4t_parcel`, `r4t_route`, `r4t_incident`,
  `r4t_tour_snapshot`, `r4t_tour_answer`. Colonnes du destinataire (nom, téléphone, e-mail, rue),
  contacts expéditeur et `r4t_event.data` **non exposés**.
* La base propre de l'app ne contient que `TourVisit` ; aucune donnée métier n'y est copiée.
* Tables additives (CON-007, `tools/sql/r4t_tour.sql`) : `dbo.r4t_tour_snapshot` (instantanés JSON
  des moteurs) et `dbo.r4t_tour_answer` (journal des actions gouvernées). Aucun objet existant modifié.

## Moteurs et temps réel

`python tools/publier_tour.py` publie l'instantané de démonstration (`docs/demo/palantir`).
`python tools/publier_tour.py --live --loop 120` recalcule toutes les 2 min sur les données Fabric :
plan de flotte (extraction SLA, `r4t_fleet`, matrice Decision-1.1 enregistrée), croyances et question
pour chaque transfert non reçu de `dbo.r4t_transfer` (`r4t_belief`), `as_of` = maintenant (UTC).
Seuls les instantanés live de plus de 30 min de la table additive sont purgés.
Positions (`r4t_position`) et transferts sont lus en direct par le connecteur (`R4T_SOURCE.live()`) ;
une position de plus de 2 min est marquée « position indisponible depuis X min ». Positions simulées
(FR-028) affichées « simulé ».

Imprévus : `dbo.r4t_incident` (collecteur des coachs) est vide tant que P0-12 n'est pas levé ;
l'interface affiche alors « imprévu de démonstration — API des coachs non raccordée (P0-12) ».

## Identité et rôles

* Connexion : SSO Fabric (Entra) via Rayfin (`initEmbeddedAuth`, puis `ensureSignedInWithFabric`),
  jetons en mémoire uniquement. **Aucun login local** : les tables `r4t_login_*` du démonstrateur ne
  sont pas utilisées, ce qui lève pour la tour l'écart temporaire NFR-004.
* Rôles = personas (`docs/raci.md`) : liaisons dans `rayfin/functions/src/role-bindings.json`
  (object id Entra ou UPN), actions par rôle dans `rayfin/functions/src/roles.ts`. Modifier puis
  `rayfin up`.
* Contrôle **côté serveur** dans chaque fonction : `capacites()`, `repondreQuestion(questionId, reponse)`,
  `validerPlan(planId)`, `refuserPlan(planId, motif)`, `validerEnlevement(missionId)`. Refus :
  « 403 — Action … refusée ». Chaque action écrit sujet, e-mail, rôle, horodatage, objet et version de
  politique dans `dbo.r4t_tour_answer` (identité de l'app = propriétaire de l'item, `ctx.Tokens.Sql`).
* `ctx.user.id` est le sujet Rayfin (`claims.sub`) : si ce n'est pas l'object id Entra, la liaison
  se fait par UPN (`claims.email`).

## Paramètres

Le registre des paramètres n'a encore **aucune version active** : la politique vient du repli
`src/r4t_ai/policy-v1.json` (`2026-12-15.v1`), publiée comme instantané `politique` et apposée sur
chaque action. Paramètres propres à la tour, à intégrer au registre : poids de rétention HYP-F16,
coût d'acquisition HYP-B15, comptes à risque (instantané `parametres`).

## Sécurité et limites connues

* Clé Azure Maps : `public/maps.config.local.js`, ignoré par git, servi uniquement par l'hébergement
  protégé. **À faire tourner après le hackathon.**
* Le connecteur est en lecture seule ; les écritures passent uniquement par les fonctions.
* La page démarre la lecture dans un délai de 9 s : hors portail Fabric, une connexion lente bascule
  sur l'instantané embarqué (marqué comme tel).

Redéploiement : depuis `apps/tour-controle`, `npm ci`, `npm --prefix rayfin/functions ci`, jeton
Azure CLI en mémoire dans `RAYFIN_TOKEN`, puis
`npx rayfin up --workspace-id 17750ac0-667d-4758-af2d-a8c7f9d34528 --tenant c85c5d86-e320-4e18-ac8a-a18da3f2b54d --yes`.
Le fichier `rayfin/functions/host.json` (ignoré) est requis : le copier depuis le modèle du CLI.
