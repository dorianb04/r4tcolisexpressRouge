# Notifications simulées et choix du destinataire

> Version 1 du 16/12/2026, rédigée avec l'aide d'un agent. **Proposition à valider** par l'équipe : A de l'activité 3.7 du [RACI](raci.md) (Marion) pour les règles et les textes, A de l'activité 4.6 (Nora) pour la confidentialité.
> Module : [`src/r4t_notify`](../src/r4t_notify). Politique `notifications-2026-12-16.v1`, textes `notification-templates-2026-12-16.v1`.

## 1. Rôle et périmètre

Le module décide **qui prévenir, quand et avec quel message** (DEC-011), et **quelles options proposer** au destinataire après une tentative échouée (DEC-010). Il couvre FR-009, FR-016 et FR-027, ainsi que la partie notification de AC-009, AC-019, AC-023 et AC-030.

- Il calcule et trace, mais **n'envoie rien** : `SimulatedChannel` enregistre les messages en mémoire et, seulement si l'appelant lui donne un chemin, les ajoute à un fichier JSONL. Le paquet ne contient aucun client SMTP, SMS ou HTTP ; un test l'interdit.
- Python pur : bibliothèque standard, avec `zoneinfo` pour l'heure de Paris, comme `r4t_rules`. La base des fuseaux horaires vient du système ou du paquet `tzdata`, déclaré dans `src/r4t_notify/requirements.txt` et nécessaire sous Windows. Seul `r4t_notify.api` importe FastAPI, pour un routeur optionnel ; `working_day_candidates` n'importe `r4t_rules` qu'à l'appel.
- Il ne lit ni n'écrit la base : les services colis lui passent des dictionnaires (section 7).
- Déterministe : l'heure courante (`now`) est un paramètre explicite ; les identifiants sont des empreintes SHA-256, sans aléa.

## 2. Règles DEC-011 : qui, quand, comment

| Événement | Condition | Destinataires | Gabarit |
|---|---|---|---|
| Date prévisionnelle modifiée (replanification validée, `route.approved`) | Nouvelle date différente de l'ancienne. La première date calculée n'est pas un changement (H-N3). | Destinataire, avec des alternatives s'il y en a au moins deux ; expéditeur, pour information | `forecast_change.recipient`, `forecast_change.sender` |
| Heure d'arrivée recalculée | Position fraîche et écart **strictement supérieur à 15 minutes** avec la dernière heure communiquée (à défaut, le créneau de référence), dans les deux sens (H-N1, H-N2) | Destinataire | `eta_change.recipient` |
| Tentative échouée validée | Table de la section 3 | Destinataire ou expéditeur, selon le résultat | `attempt_options.recipient`, `attempt_info.recipient`, `attempt_info.sender` |
| Choix enregistré | Choix valide (section 3) | Destinataire (confirmation), expéditeur (information minimale), **seul** le point relais choisi | `choice.recipient`, `choice.sender`, `choice.relay_point` |

**Canal.** E-mail simulé si l'adresse est sur la liste blanche ; sinon SMS simulé si un numéro fictif existe ; sinon aucun message et le blocage est journalisé. Une seule notification par partie et par événement.

**Idempotence (esprit de FR-005).** Chaque message a une clé SHA-256 de (colis, événement déclencheur, gabarit). Un événement rejoué produit les mêmes clés et les mêmes identifiants : le canal ne l'enregistre pas deux fois, même après un redémarrage, car il relit son fichier JSONL. Pour l'heure d'arrivée, l'événement déclencheur est la minute de la nouvelle estimation.

## 3. Résultat de la tentative et options proposées (DEC-010)

| Résultat (FR-007) | Options proposées | Destinataire | Expéditeur | Suite |
|---|---|---|---|---|
| Livré | Aucune | — | — | Pas un échec |
| Absent | Nouvelles dates et points relais | Avis de passage et options | — | Sans réponse, le dépôt recontacte |
| Accès impossible | Nouvelles dates (avec demande de consignes d'accès) et points relais (H-N9) | Avis de passage et options | — | Idem |
| Adresse incorrecte | Aucune proposition automatique | Information | Information | Service client (humain) |
| Refus | Aucune | — (présent, il a refusé : H-N8) | Information | Procédure de retour existante (instruction approuvée) |
| Colis endommagé | Aucune | Information | Information | Service client, dossier d'avarie (FR-021) ; aucune promesse |
| Autre | Aucune | Information | — | Humain |

- **Le destinataire choisit**, le système ne choisit jamais à sa place. Les messages le disent : « Nous ne choisissons pas à votre place ».
- Au moins **2 options**, sinon aucune proposition partielle : transmission à un humain (`handoff`) et message « Le dépôt va vous contacter ». Si le destinataire n'a aucun contact utilisable, aucune offre n'est créée et un humain prend le relais.
- **Dates** : fournies par l'appelant, sous forme de liste ou de fonction `(après, nombre) -> dates`. `working_day_candidates` donne les jours ouvrés du moteur de règles (section 7). Seules les dates strictement postérieures au jour de Paris sont gardées. Trois dates au plus.
- **Points relais** : liste versionnée et **fictive**, deux par ville d'entrepôt (Paris, Lyon, Marseille, Tours, Bourges, Issy-les-Moulineaux). Contacts en `@example.invalid` uniquement. La ville se déduit du nom (`Lyon`, `Entrepot Lyon`, `Entrepot test Lyon`) ou d'un alias versionné (`DEMO-TOURS`).
- **Validation du choix**, refus en français dans tous les cas, refus journalisé :
  - l'option doit appartenir à l'offre, et l'offre ne doit pas avoir été modifiée (empreinte recalculée) ;
  - l'offre expire au bout de 48 heures, et une date doit rester postérieure au jour même ;
  - le point relais doit toujours figurer dans la politique ;
  - un seul choix par offre : le même choix rejoué est idempotent, un autre choix est refusé ;
  - les consignes d'accès accompagnent seulement une nouvelle date, 300 caractères au plus. Elles sont rendues à l'appelant, mais seule leur empreinte est journalisée.
- **Historique** : quatre commentaires sont reconnus par des préfixes versionnés :
  - « Destinataire absent : nouvelle presentation a programmer » (400) et « Destinataire absent : retour au depot, nouvelle livraison a programmer » (240) donnent `absent` ;
  - « Acces impossible : nouvelle presentation a programmer » (200) donne `acces_impossible` ;
  - « Retour expediteur apres refus du destinataire » (240, état `Retourne`) donne `refus`.

  Un motif inconnu n'est jamais deviné : `UnknownOutcome`, puis examen humain (DEC-008).

## 4. Garanties de confidentialité

**NFR-006, AC-019 : aucune adresse réelle.**

- La liste blanche est **refusée par défaut** et ne contient que `example.invalid`. Au chargement, la politique **refuse tout domaine qui n'est pas réservé** (RFC 2606 et 6761 : `.invalid`, `.test`, `.example`) : on ne peut pas y ajouter un vrai domaine par erreur.
- Le domaine doit correspondre exactement, sans tenir compte de la casse et sans sous-domaine implicite. Rien n'est normalisé en silence : une adresse avec un espace, un point final, un caractère non ASCII ou plusieurs `@` est mal formée, donc bloquée.
- Le canal revérifie chaque adresse avant d'enregistrer un message (défense en profondeur).
- Le profil de la base, consulté en lecture seule, compte 4 300 destinataires et 1 051 expéditeurs en `@example.invalid`, plus deux adresses réelles de chaque côté. Ces quatre adresses sont bloquées par construction ; aucune adresse n'est écrite dans le code ni dans la politique. 50 expéditeurs et 1 001 destinataires n'ont pas de téléphone.
- **Point d'attention pour la démonstration.** Le guide participant indique que `dbo.CreerColis` fixe le courriel du destinataire à une adresse réelle de l'entreprise cliente. Tout colis créé par l'application existante, y compris le colis de Léa, sera donc bloqué : c'est voulu. Pour la démonstration, il faut fournir une adresse `@example.invalid` dans la couche d'enrichissement, sans modifier la colonne `C14` (NFR-010).
- **SMS** : seulement si aucun e-mail n'est utilisable et si le numéro appartient à une plage fictive versionnée : `+33 0…`, impossible dans le plan de numérotation français (format du guide participant), et les plages réservées par l'ARCEP aux œuvres de fiction 01 99 00, 02 61 91, 03 53 01, 04 65 71 et 05 36 49. La plage mobile 06 39 98 n'est pas retenue : les sources la rattachent à Mayotte.
- Les adresses sont **masquées** partout (`j***@example.invalid`, `+33*******01`). Le fichier du canal ne contient que l'adresse masquée et une empreinte de boîte (`mailbox_sha256`), qui permet d'afficher une boîte simulée.

**NFR-007 : ni chauffeur ni positions.** Les messages ne contiennent que des valeurs contrôlées : référence du colis, dates, libellés versionnés et points relais fictifs. Les adaptateurs ne lisent ni `actor`, ni le camion, ni la tournée, ni les coordonnées. Le motif d'une replanification vient d'un vocabulaire fermé (`replanification`, `imprevu`, `meteo`, `route_fermee`, `trafic`), jamais du texte libre de l'imprévu.

**NFR-005 : partenaires.** Un point relais n'est informé que du colis qui lui est confié, par sa seule référence, sans les coordonnées du destinataire. L'expéditeur reçoit une information minimale (« un retrait en point relais », sans l'adresse du relais).

**Esprit de DEC-007.** Aucun texte ne promet de remboursement ni d'indemnité. Les termes interdits (`rembours`, `indemn`, `dédommag`, `compens`, `geste commercial`) sont vérifiés au chargement et à chaque rendu, sans tenir compte des accents.

**Accessibilité.** Texte brut, phrases courtes, dates en toutes lettres (« jeudi 24 décembre 2026 »), heures de Paris écrites « 14 h 30 », sens du changement en mots (« plus tard », « plus tôt »), options numérotées. Aucun emoji, aucune flèche, aucune information portée par la seule couleur. Chaque message se termine par la mention « Message simulé : aucun envoi réel. »

## 5. Journal des décisions (NFR-008, FR-022)

Chaque décision produit un enregistrement : notifier (`notify`), ne pas notifier (`not_notify`), bloquer (`blocked`), proposer des options (`options_proposed`), ne pas en proposer (`not_proposed`), transmettre à un humain (`handoff`), enregistrer ou refuser un choix (`choice_recorded`, `choice_refused`).

`DecisionRecord.to_record()` reprend les champs de `r4t_ai.audit.AuditJournal`, puis ajoute les détails du dossier de preuve :

```json
{
  "event_id": "b1d0…", "recorded_at": "2026-12-21T09:00:00+00:00",
  "actor": "service:r4t-notify", "operation": "notifications.notification",
  "input_sha256": "…", "output_sha256": "…",
  "policy_version": "notifications-2026-12-16.v1", "deployment": "r4t-notify:simulated-channel",
  "metadata": {"decision_id": "DEC-011", "route": "notify", "thresholds": {}},
  "summary": {"blocked": false, "requires_human": false},
  "human_validation": {"approved": true, "validated_by": "superviseur-lyon",
                       "decision_ref": "7f1c…", "incident_id": "INC-LYON-ROUTE-FERMEE"},
  "parcel_id": "LYON-001", "decider": "rule", "outcome": "notify",
  "reasons": ["forecast_date_changed"],
  "trigger": {"kind": "forecast_change", "event_id": "route-approved-7f1c…"},
  "inputs": {"new_date": "2026-12-23", "incident_id": "INC-LYON-ROUTE-FERMEE",
             "contact": "d***@example.invalid", "kind": "forecast_change.recipient"},
  "templates_version": "notification-templates-2026-12-16.v1",
  "audience": "recipient", "channel": "email-simulated",
  "message_id": "…", "idempotency_key": "…", "simulated": true
}
```

- Le décideur de la notification est toujours la règle (`decider: "rule"`). Le décideur de la replanification, l'humain qui l'a validée, figure dans `human_validation` : AC-009 retrouve ainsi l'imprévu, la décision, le décideur et le message.
- `evidence_entries(plan, …)` donne les lignes à ajouter au dossier du colis (décisions et messages) ; `append_jsonl(chemin, lignes)` est le seul effet de bord du paquet.
- `record.audit_kwargs()` produit les arguments acceptés par `AuditJournal.record`, pour un journal commun avec l'IA.
- Les identifiants sont déterministes : le propriétaire du journal peut dédoublonner un rejeu.

## 6. Paramètres versionnés (NFR-009)

| Paramètre | Valeur v1 | Fichier |
|---|---|---|
| Domaines autorisés | `example.invalid` | `policy-v1.json`, `allowlist.email_domains` |
| SMS et plages fictives | Activé ; `+33` suivi de `0`, `19900`, `26191`, `35301`, `46571`, `53649` | `allowlist.phone` |
| Seuil d'heure d'arrivée | Plus de 15 minutes, avance comprise | `eta_change` |
| Première date prévisionnelle | Pas de message | `forecast_change.notify_first_forecast` |
| Alternatives après replanification | Dates et points relais | `forecast_change.offer` |
| Options | 3 dates, 2 points relais, au moins 2 options, validité de 48 heures | `options` |
| Consignes d'accès | 300 caractères au plus | `choice` |
| Table des résultats | Section 3 | `outcomes` |
| Points relais fictifs et alias d'entrepôt | 12 points relais, alias `DEMO-TOURS` | `relay_points`, `warehouse_aliases` |
| Termes interdits | `rembours`, `indemn`, `dédommag`, `compens`, `geste commercial` | `forbidden_terms` |
| Textes | Messages, fragments, motifs, libellés | `templates-v1.json` |

**Pour changer un paramètre** : créer `policy-v2.json` (ou `templates-v2.json`) avec une nouvelle version, le charger avec `load_policy(chemin, chemin_textes)`, consigner le changement au journal de l'équipe, puis rejouer les tests. Aucun code ne change. Le chargement échoue (« fail closed ») dans ces cas :

- clé inconnue ou manquante ;
- domaine non réservé ;
- point relais non fictif ou contact hors liste blanche ;
- libellé de résultat ambigu ;
- versions incohérentes entre la politique et les textes ;
- texte qui promet une indemnité ou contient un emoji ;
- gabarit privé d'une valeur essentielle (nouvelle date, nouvelle heure, options).

## 7. Intégration proposée avec l'Outbox

Cette section est **une proposition** pour les propriétaires des fichiers : aucun fichier hors de `src/r4t_notify` n'a été modifié. Les formes d'événements ont été lues dans le code actuel ; le test `test_contract_with_the_real_operations_fail_command` exécute la vraie commande `fail` du service Opérations et vérifie l'adaptateur.

| Responsable | Fichier | Proposition |
|---|---|---|
| Kathalea | `src/parcel_core/worker.py` | Ajouter une tâche `R4T_JOB=notifier`, ou un appel dans la boucle du simulateur. Elle lit les lignes `r4t_outbox` et appelle `route_outbox_item(kind, payload)`. Pour `attempt`, elle charge le `ParcelEvent` et appelle `attempt_from_parcel_event` puis `plan_attempt`. Pour `replanning`, elle appelle `forecast_changes_from_route_approved` puis `plan_forecast_change` pour chaque colis. Pour `eta_check`, elle appelle `eta_change_from_tracking` puis `plan_eta_change`. Elle livre ensuite par `SimulatedChannel(path=…)` et écrit `evidence_entries(…)` dans le dossier. `published_at` sert déjà à la publication des positions : il faut un marqueur propre aux notifications (table ou colonne additive). Les clés d'idempotence rendent la reprise sans doublon. |
| Kathalea | `src/operations/main.py` | Ajouter `event_id` au contenu `parcel.changed` (une ligne), pour retrouver la tentative sans chercher le dernier `fail`. Ajouter « Colis endommagé » aux motifs acceptés (FR-007) ; la table le gère déjà. |
| Kathalea | `src/mobility/main.py` | Joindre à `route.approved` l'identifiant de l'imprévu (`incident_id`) et la liste des colis touchés, avec leurs anciennes et nouvelles dates prévisionnelles, ou laisser le recalcul FR-013 les fournir. |
| Kathalea | `src/tracking/main.py`, `src/portal` | Exposer un booléen `eta_fresh` : l'adaptateur s'appuie aujourd'hui sur le libellé « Estimation actualisée ». Conserver la dernière heure communiquée (`reference_eta` rendu par le plan). Afficher la boîte simulée (`SimulatedChannel.inbox`) et les options sur la page de suivi, pour le jury. |
| Nicolas (A 2.6) | Données | Fournir des contacts de démonstration en `@example.invalid` dans une table d'enrichissement, sans toucher `dbo.Colis`. Stocker les offres émises et les choix (`Offer.to_dict()`, option retenue). |
| Marion (A 3.7) | Page de suivi | Afficher les options numérotées et envoyer le choix (`handle_choice` ou `POST /notifications/choices`), en WCAG 2.2 AA. |
| Nora (A 4.6) | Gouvernance | Valider la liste blanche, les plages fictives et les termes interdits ; persister au besoin les décisions dans `AuditJournal` grâce à `audit_kwargs()`. |

**Composition avec le moteur de règles (fait dans ce module).** `working_day_candidates(apres, nombre, policy=None)`, dans `adapters.py`, renvoie les `nombre` jours ouvrés strictement postérieurs à `apres`. Il suit le calendrier de `r4t_rules.default_policy()` : du lundi au vendredi, hors jours fériés français de la liste versionnée du moteur, qui reste la seule source (NFR-009).

- `r4t_rules` n'est importé qu'à l'appel ; `policy` accepte une autre politique du moteur, par exemple celle du registre.
- La fonction se passe telle quelle : `candidate_dates=working_day_candidates`. Après le mercredi 23/12/2026, les trois dates proposées sont le jeudi 24, le lundi 28 et le mardi 29 décembre.
- Une année absente du calendrier lève `CalendarNotCovered` : aucune date n'est devinée et l'erreur remonte à l'appelant.

Le routeur `build_router(dependencies=[Depends(authentifier)])` expose les mêmes calculs, sans base ni secret. Il comprend `GET /notifications/policy` et `POST /notifications/forecast-changes`, `/eta-changes`, `/attempts`, `/options` et `/choices`. Les erreurs de validation ne renvoient jamais la valeur reçue. L'hôte authentifie l'appelant et conserve les offres émises : l'empreinte de l'offre détecte une modification accidentelle, pas une falsification.

```python
from r4t_notify import (Party, SimulatedChannel, append_jsonl, attempt_from_parcel_event,
                        evidence_entries, plan_attempt, working_day_candidates)

attempt = attempt_from_parcel_event(ligne_parcel_event, warehouse=colis.warehouse)
plan = plan_attempt(attempt, recipient=Party("recipient", email=contact_fictif),
                    now=maintenant, candidate_dates=working_day_candidates)
SimulatedChannel(path=".local/notifications.jsonl").deliver_plan(plan)
append_jsonl(".local/dossiers.jsonl", evidence_entries(plan))
```

## 8. Hypothèses et questions ouvertes

| ID | Hypothèse de travail | Où la changer |
|---|---|---|
| H-N1 | Une heure d'arrivée qui **avance** de plus de 15 minutes prévient aussi le destinataire : FR-027 parle de « changement », et un destinataire prévenu trop tard risque d'être absent. AC-030 ne teste que le recul. | `eta_change.notify_earlier` |
| H-N2 | La référence est la dernière heure communiquée, pas le dernier calcul : plusieurs petites dérives s'additionnent. Exactement 15 minutes ne déclenchent rien. | Code (règle) |
| H-N3 | Aucun message pour la première date prévisionnelle : FR-016 vise un changement. | `forecast_change.notify_first_forecast` |
| H-N4 | Après une replanification, le destinataire reçoit aussi des alternatives (dates, points relais), comme dans le récit (« la famille de Léa reçoit sa nouvelle date et choisit un point relais »). Sans réponse, la nouvelle date est maintenue. | `forecast_change.offer` |
| H-N5 | 3 dates, 2 points relais, au moins 2 options, offre valable 48 heures. | `options` |
| H-N6 | E-mail d'abord ; SMS seulement en secours ; un seul message par partie et par événement. | Code (règle) |
| H-N7 | Les sous-domaines de `example.invalid` ne sont pas autorisés implicitement. | `allowlist.email_domains` |
| H-N8 | Refus : le destinataire, présent, n'est pas notifié ; l'expéditeur est informé ; le retour suit la procédure existante. | `outcomes.refus` |
| H-N9 | Accès impossible : un point relais est aussi proposé, pour éviter un troisième passage. | `outcomes.acces_impossible` |
| H-N10 | L'expéditeur n'apprend pas quel relais a été choisi (minimisation). | `templates-v1.json` |
| H-N11 | Aucune date de mise à disposition en relais n'est promise. | `templates-v1.json` |

**Questions ouvertes**

- La correspondance `EntrepotId` → ville n'est pas stable : les identifiants sont générés par la base. Il faut la lire dans `dbo.Entrepots.C23` ou la verser dans les alias.
- Qui stocke les offres et les choix, et sous quelle forme dans le dossier de preuve (FR-022) ?
- Faut-il prévenir le destinataire d'un rappel (`recall.created`) ou confirmer une livraison ? Ces deux cas sont hors de ce module pour l'instant.
- Faut-il informer l'expéditeur d'une absence ?
- Faut-il des textes dans une autre langue que le français pour les destinataires à l'international ?
- Les coachs valident-ils les plages téléphoniques fictives et le domaine `example.invalid` comme seuls contacts de démonstration ?

## 9. Tests

| Fichier | Contenu |
|---|---|
| `tests/acceptance/test_notifications.py` | AC-009 (partie notification), AC-019, AC-023, AC-030 |
| `tests/unit/test_notify_recipients.py` | Liste blanche (sous-domaines, casse, point final, `@` manquant, caractères Unicode trompeurs), masquage, téléphones, choix du canal |
| `tests/unit/test_notify_policy.py` | Validation stricte de la politique et des textes ; paramètres modifiables sans code |
| `tests/unit/test_notify_rules.py` | Seuil de 15 et 16 minutes, avance et recul, dérives, dates prévisionnelles, idempotence, chaque résultat de tentative, relais (NFR-005), heure de Paris |
| `tests/unit/test_notify_options.py` | Dates candidates (liste ou calendrier), offre altérée, choix invalide ou expiré, choix unique, consignes d'accès |
| `tests/unit/test_notify_templates.py` | Tous les gabarits rendus ; ni chauffeur, ni camion, ni position, ni promesse d'indemnité |
| `tests/unit/test_notify_channel.py` | Fichier JSONL, reprise idempotente, refus hors liste blanche, dossier de preuve, compatibilité `AuditJournal`, absence de capacité d'envoi |
| `tests/unit/test_notify_adapters.py` | `ParcelEvent`, Outbox, commentaires historiques (dont le refus), suivi, contacts, jours ouvrés du moteur de règles ; contrat avec la vraie commande `fail` |
| `tests/unit/test_notify_api.py` | Routeur FastAPI : calculs, erreurs sans écho, dépendances de l'hôte |
