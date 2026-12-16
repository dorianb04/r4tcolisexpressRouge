# Moteur de règles contractuelles

> Paquet Python `src/r4t_rules/` · politique `contract-rules-2026-12-15.v1` · SLA v1.0 et barème
> v1.1 du 26/11/2026 · décisions DEC-001, DEC-002 et DEC-008 (partie structurée).

## Objet

Le moteur applique **à l'identique** les règles des deux documents du client, conservés en copie
datée dans [`docs/client/`](client/README.md) :

- la **date limite contractuelle** de chaque colis (DEC-001, FR-002, FR-003) ;
- l'**indemnité de retard** d'une réclamation (DEC-002, FR-020), avec les exclusions structurées de
  l'article 6 du SLA (DEC-008) ;
- les **alertes** : colis non enlevés au-delà de 24 heures (FR-004) et risque de dépassement après
  un imprévu (FR-013) ;
- les **ruptures de garde** (« où est le colis ? ») : remise non confirmée, colis resté dans le
  camion après sa tournée, transit muet (FR-004, extension), détaillées dans
  [Alertes de rupture de garde](#alertes-de-rupture-de-garde) ;
- le **taux de respect du SLA** par catégorie et par mois, et les totaux d'indemnités (FR-023),
  pour le futur tableau de bord.

Quatre principes guident le moteur :

1. **Fonctions pures.** Pas de base de données, de réseau, d'horloge ni de secret : mêmes entrées,
   même résultat.
2. **Paramètres versionnés** (NFR-009). Seuils, délais, taux, grille tarifaire et calendrier sont
   dans `src/r4t_rules/policy-v1.json`, jamais dans le code.
3. **Ne jamais deviner.** Une donnée manquante, une année absente du calendrier ou une grille non
   configurée donnent « non calculable » ou « à examiner », jamais une valeur supposée.
4. **Ne jamais refuser seul dans le doute** (NFR-013). La règle ne refuse une indemnité que si le
   délai est tenu ; tout cas incertain part chez un humain avec son explication.

Chaque résultat est un objet immuable dont `to_record()` produit l'entrée du journal des décisions
(NFR-008), avec une explication en français qui cite les articles appliqués.

### Calcul ne signifie pas autorisation financière

Les statuts historiques `due`, `not_due`, `to_validate` et le seuil de 20 €
décrivent le **résultat du moteur sur ses entrées**, pas les droits de l'appelant,
un accord opposable, une délégation financière ou une confirmation de paiement.
De même, `requires_human: false` ne dispense pas des autorisations et validations
du processus qui consomme le calcul. La bibliothèque n'exécute aucun versement.

L'adaptateur P16 d'aide à l'instruction, **intégré et exercé localement à
04 h 37, non publié ni déployé**, conserve cette frontière : données incomplètes
bloquent le calcul ; une grille fictive n'est jamais assimilée au prix facturé ;
les compléments saisis restent des hypothèses explicitement simulées, avec
provenance et instantané. Le résultat est consultatif et la décision financière
humaine reste requise, y compris si le moteur renvoie `due`, `not_due` ou un
montant inférieur ou égal à 20 €. Aucun des six profils de démonstration
n'acquiert un pouvoir financier. Voir le [suivi de réalisation](exploitation.md#7-orchestration-locale-après-le-bilan)
pour distinguer cet objectif de ce qui a réellement été intégré et exercé.

## Correspondance des règles

| Règle | Article | Paramètre de la politique | Exigences et critères |
|---|---|---|---|
| Petit colis si L + l + h ≤ 100 cm (100 cm exactement : petit) | SLA art. 2 | `sla.small_parcel_max_cumulative_cm` | DEC-001, FR-002 |
| Les dimensions mesurées priment sur les déclarées | SLA art. 4 | — | FR-002, AC-021 |
| International dès que les pays diffèrent, quelle que soit la distance | SLA art. 2 et 4 | — | DEC-001 |
| Délais : 2, 3, 12 ou 15 jours ouvrés ; 200 km exactement : 3 jours | SLA art. 3 | `sla.deadline_working_days`, `sla.long_distance_min_km` | FR-003, AC-001, AC-003, AC-005 |
| Délai compté à partir du lendemain de la prise en charge | SLA art. 5 | — | AC-001 à AC-005 |
| Remise strictement après 17 h 00 : jour ouvré suivant | SLA art. 5 | `sla.pickup_cutoff_local_time` | AC-002, AC-004 |
| Délai tenu si le colis est présenté au plus tard le dernier jour, même destinataire absent | SLA art. 5 | — | AC-017 |
| Jours ouvrés : lundi à vendredi hors jours fériés | SLA art. 2 et 5 | `calendar` | DEC-001 |
| Suspensions de durée connue | SLA art. 6 | — | DEC-001, DEC-008 |
| Taux : particulier 25 %, entreprise 50 %, grand compte 75 %, fort volume 100 % | Barème art. 2 et 3 | `indemnity.rates_percent`, `indemnity.flow_profiles` | AC-014, AC-016 |
| Pas de cumul, le taux le plus élevé s'applique | Barème art. 4 | — | AC-015 |
| Fort volume : plus de 1 000 colis sur les 12 mois précédant la prise en charge | Barème art. 2 et 4 | `indemnity.high_volume_more_than_parcels`, `indemnity.high_volume_lookback_months` | AC-015 |
| Indemnité forfaitaire, plafonnée à 100 % du prix HT | Barème art. 3 et 5 | `indemnity.cap_percent_of_price` | DEC-002 |
| Réclamation dans les 30 jours suivant la livraison effective | Barème art. 6 | `indemnity.claim_window_days` | AC-018 |
| Versement dans les 60 jours suivant la réclamation ; C2C : à la personne qui a payé | Barème art. 6 | `indemnity.payment_delay_days` | FR-020 |
| Pas d'indemnité si le dépassement résulte d'une exclusion | Barème art. 7 | — | DEC-008 |
| Validation humaine au-delà de 20 € | Spécification, paramètres versionnés | `indemnity.human_validation_above_cents` | DEC-002 |
| Prix du transport issu de la grille fictive | Spécification, HYP-002 | `tariff_grid` | AC-014 |
| Alerte « colis non enlevé » au-delà de 24 heures | Spécification, paramètres versionnés | `alerts.unpicked_after_hours` | FR-004, AC-006 |
| Remise non confirmée au-delà de 4 heures | Proposition de l'équipe (HYP-R09) | `alerts.custody.handover_ack_hours` | FR-004 (extension) |
| Colis resté dans le camion plus de 30 minutes après la fin de sa tournée | Proposition de l'équipe (HYP-R09) | `alerts.custody.left_on_truck_grace_minutes` | FR-004 (extension) |
| Transit muet au-delà de 6 heures, seuil calibré par le [rejeu](backtest-garde.md) | Proposition de l'équipe (HYP-R09) | `alerts.custody.silent_transit_hours` | FR-004 (extension) |
| Risque de dépassement : écart en jours ouvrés, décision proposée | Spécification | — | FR-013, AC-024 |
| Taux de respect mensuel par catégorie, engagement d'au moins 95 % | SLA art. 7 | `sla.compliance_target_percent` | FR-023, AC-027 |

## Entrées, sorties et statuts

| Fonction | Entrées principales | Sortie |
|---|---|---|
| `compute_deadline(DeadlineRequest)` | heure de prise en charge (UTC ou heure de Paris), dimensions mesurées et/ou déclarées (cm), distance routière (km), pays d'enlèvement et de livraison (ISO), suspensions | `DeadlineResult` : catégorie, code tarifaire, prise en charge réputée, date limite, champs manquants |
| `sla_met`, `sla_status` | date limite, date de première présentation | respecté, dépassé, en attente, inconnu |
| `evaluate_indemnity(IndemnityRequest)` | date limite (et date sans suspension), première présentation et son résultat structuré, livraison effective, réclamation, nature de l'expéditeur et du destinataire, grand compte, colis sur 12 mois, payeur, exclusions, commentaire libre, prix ou code tarifaire | `IndemnityResult` : statut, profil, taux, montant en centimes, échéance, bénéficiaire |
| `resolve_profile`, `estimate_exposure`, `indemnity_amount` | profil et prix | taux unique retenu, indemnité exposée |
| `high_volume_window(date de prise en charge)` | date de prise en charge | période `[début, prise en charge)` sur laquelle l'appelant compte les colis du client |
| `unpicked_parcels(RegisteredParcel..., as_of)` | enregistrement, prise en charge, annulation | `UnpickedReport`, du plus ancien au plus récent |
| `custody_gaps(CustodyParcel..., as_of)` | dernier événement de garde, détenteur et lieu, remise ouverte (`Handover`), camion, tournée terminée, tentative enregistrée | `CustodyReport` : une alerte par colis, de la plus grave à la plus ancienne |
| `assess_deadline_risk(s)(RiskRequest)` | date limite, date prévisionnelle, faits d'exposition | `RiskResult` : statut, écart, décision proposée |
| `monthly_compliance(ComplianceParcel..., month, as_of, indemnities)` | catégorie, prise en charge réputée, date limite, première présentation prouvée (livré, absent, refus, endommagé), exclusion confirmée | `ComplianceReport` par catégorie et totaux d'indemnités |

Les montants sont des **centimes entiers**, arrondis au centime le plus proche (demi-centime vers le
haut), comme dans `src/api/app/sla.py`. Les aides `IndemnityRequest.from_deadline`,
`RiskRequest.from_deadline` et `ComplianceParcel.from_deadline` reprennent le résultat de DEC-001.

| Statut | Domaine | Signification | Humain |
|---|---|---|---|
| `computed` / `not_computable` | date limite | date calculée ; sinon champs manquants ou calendrier non couvert, listés | si non calculable |
| `due` | indemnité | dépassement établi sans exclusion, montant ≤ 20 €, versement automatique possible | non |
| `to_validate` | indemnité | indemnité due mais supérieure à 20 € (DEC-002) | oui |
| `not_due` | indemnité | délai respecté (présentation au plus tard le dernier jour) | non |
| `out_of_window` | indemnité | réclamation plus de 30 jours après la livraison effective (AC-018) | oui |
| `to_review` | indemnité | doute : C2B, donnée manquante, exclusion, texte libre, présentation non prouvée, colis non livré, délai tenu seulement grâce à une suspension | oui |
| `on_time` / `at_limit` / `at_risk` / `unknown` | risque | prévision avant, le jour même ou après la date limite ; inconnu si une date manque | `at_risk`, `unknown` |

Décisions proposées pour un risque : `replan_priority_and_notify` (replanification prioritaire
validée par la tour de contrôle, DEC-005, et information des parties, DEC-011),
`keep_priority_and_monitor`, `no_action`, `complete_data`.

## Journal des décisions

`to_record()` renvoie un JSON prêt à journaliser : `decision_id` (DEC-001 ou DEC-002),
`related_decisions` (DEC-008, DEC-005, DEC-011), `requirements`, `decider: "rule"`,
`policy_version`, `registry` (provenance du registre, le cas échéant), `inputs` normalisés (heures en
UTC et en heure de Paris), `thresholds` appliqués, `outcome`, `requires_human`, `confidence: null`
(règle déterministe), `human_validation: null` (rempli par le validateur), `contract_refs`,
`hypotheses` et `explanation`. Un commentaire libre n'est jamais recopié : seuls son empreinte et sa
longueur sont journalisées. L'entrée se verse dans le journal existant :

```python
record = result.to_record()
journal.record(
    record["rule"], record["inputs"], record["outcome"],
    policy_version=record["policy_version"], deployment="r4t-rules",
    summary={"requires_human": record["requires_human"]},
    metadata={"decision_id": record["decision_id"], "thresholds": record["thresholds"]},
)
```

## Hypothèses et questions ouvertes

Chaque résultat liste les hypothèses qu'il a mobilisées. Les identifiants `HYP-0xx` viennent de la
spécification ; les `HYP-Rxx` sont propres au moteur et restent **à confirmer par les coachs**.

| ID | Hypothèse ou question | Choix du moteur |
|---|---|---|
| HYP-002 | Le prix du transport vient de la grille fictive (8, 12, 24, 20 et 40 € HT) | `tariff_grid` ; un prix facturé fourni est prioritaire |
| HYP-003 | Envoi d'une entreprise vers un particulier (B2C) | taux entreprise de 50 % (`flow_profiles.B2C`) |
| HYP-004 | Les grands comptes forment une liste explicite | indicateur `key_account` fourni par l'appelant |
| HYP-006 | Fuseau horaire | stockage en UTC, calcul en heure de Paris ; une heure sans fuseau du jeu initial est lue comme heure de Paris (pour les heures ambiguës du changement d'heure, la première occurrence) |
| HYP-007 (AC-004) | « Après 17 h 00 » | strictement après 17:00:00 ; 17:00:00 précises restent le jour même |
| HYP-008 | Unité des dimensions | centimètres |
| HYP-R01 | Prise en charge un samedi, un dimanche ou un jour férié avant 17 h 00 | datée de ce jour (lecture littérale de l'article 5) : le premier jour ouvré suivant compte déjà ; c'est la lecture la plus favorable au client |
| HYP-R02 | Suspensions de l'article 6 | chaque jour ouvré touché, même en partie, est neutralisé ; un dépassement couvert seulement par la suspension part chez un humain |
| HYP-R03 | Exclusion enregistrée alors que la présentation est déjà tardive | le SLA (art. 6, « ne s'appliquent pas ») et le barème (art. 7, « résulte de ») divergent : décision humaine |
| HYP-R04 | Délais de 30 et 60 jours | jours calendaires, dates en heure de Paris ; le 30e jour est dans le délai, le 31e hors délai |
| HYP-R05 | Envoi d'un particulier vers une entreprise (C2B) | absent du barème : décision humaine, jamais de taux supposé |
| HYP-R06 | Taux de respect de l'article 7 | colis rattachés au mois de leur prise en charge réputée ; « livrés dans le délai » lu comme « présentés dans le délai » (art. 2 et 5) ; colis exclus neutralisés (retirés du numérateur et du dénominateur, comptés à part) ; colis en attente ou non calculables encadrés par une borne basse et une borne haute |
| HYP-R07 | Arrondi | centime le plus proche, demi-centime vers le haut ; plafond tronqué au centime inférieur |
| HYP-R08 | Tentative dans le délai avec le résultat « Accès impossible », « Adresse incorrecte » ou « Autre » | la présentation à l'adresse n'est pas prouvée et l'empêchement peut venir du Client ou non : décision humaine, jamais un refus automatique |
| HYP-R09 | Seuils des ruptures de garde (remise 4 h, fin de tournée + 30 min, transit muet 6 h) | proposés par l'équipe, le transit muet calibré sur l'historique ; âge compté depuis l'heure métier (`occurred_at`) du dernier événement de garde ; à confirmer avec l'exploitation |

Questions ouvertes, sans valeur inventée :

- **Article 8 du SLA absent.** Le SLA v1.0 passe de l'article 7 à l'article 9, alors que le barème
  « complète l'article du SLA consacré aux pénalités ». Le moteur applique le barème seul ; faut-il
  attendre un article sur les pénalités ?
- **Lundi de Pentecôte.** Jour férié légal (Code du travail, art. L3133-1), souvent travaillé
  (journée de solidarité). Il figure dans le calendrier : à confirmer pour Box Radar.
- **Calendrier régional.** Seuls les jours fériés de métropole sont listés, sans le Vendredi saint ni
  le 26 décembre d'Alsace-Moselle ; un dépôt dans ces départements changerait les dates.
- **Heure limite à l'étranger.** Pour un enlèvement hors de France, la règle des 17 h 00 est
  appliquée en heure de Paris (HYP-006).
- **Fort volume.** Le barème dit « plus de 1 000 colis par an » (art. 3) et « au cours des douze mois
  précédents » (art. 2 et 4) : le moteur retient le second ; l'appelant compte les colis sur la
  période donnée par `high_volume_window`.
- **Conditions de forme.** Réclamation écrite et numéro de suivi (barème art. 6) : vérifiées en amont
  (DEC-006, DEC-012), pas par le moteur.
- **Réclamation sans livraison.** Un colis présenté en retard mais pas encore livré ne fait pas
  courir le délai de 30 jours : la réclamation part chez un humain.
- **Plafond.** Avec un taux maximal de 100 %, le plafond de 100 % ne peut pas s'appliquer ; il reste
  appliqué pour une future version du barème.

## Changer un paramètre

Jamais par le code (NFR-009, « Paramètres versionnés ») :

1. Créer `src/r4t_rules/policy-vN.json` avec un nouveau `policy_version`
   (par exemple `contract-rules-2027-01-05.v2`), sans modifier la version précédente.
2. Si un document du client change, ajouter sa copie datée dans `docs/client/` et référencer son
   SHA-256 dans `source.documents`.
3. Consigner le changement au journal des décisions et mettre à jour « Paramètres versionnés » dans
   la spécification.
4. Charger la nouvelle version dans l'application hôte (`load_policy(chemin)`, puis
   `policy=` dans les fonctions ou `build_router(policy=...)`), et rejouer tous les tests.

`load_policy` refuse tout document ambigu : propriété inconnue ou manquante, clé dupliquée, nombre
non fini, booléen à la place d'un entier, montant plus précis que le centime, date invalide.

## Alignement avec le registre des paramètres

Les blocs `tariff_grid` et `calendar` de la politique ont **exactement** le schéma du registre Rayfin
de Nora (`docs/registre-parametres.md`, `apps/parameter-registry/rayfin/functions/src/policy.ts`) :

```text
tariff_grid: { status, currency: "EUR", entries: [{ code, price_eur }] }
calendar:    { status, timezone, working_weekdays: [1..7], holidays: ["AAAA-MM-JJ"] }
```

Ils peuvent être recopiés tels quels dans un brouillon du registre (33 jours fériés pour
2026 à 2028, sous les limites de 80 dates et de 4 000 caractères). Les codes tarifaires sont ceux de
DEC-001 : `small_national_lt_200km`, `small_national_ge_200km`, `small_international`,
`big_national`, `big_international`.

```python
from r4t_rules import apply_registry, default_policy

policy = apply_registry(default_policy(), active.document, provenance=active.provenance)
```

`apply_registry` remplace la grille et le calendrier par ceux de la politique active du registre
(`ActiveFabricPolicy` de `r4t_ai.fabricpolicy`). Un composant `unconfigured`, comme dans la
proposition initiale du registre, lève `RegistryUnconfigured` : **aucune valeur n'est substituée**.
La provenance (version, révision, empreinte) est recopiée dans chaque entrée du journal. Une année
est couverte dès que le calendrier liste ses jours fériés ; hors couverture, la date limite est
« non calculable ».

## Contrat d'API

`r4t_rules.api.build_router(dependencies=(), *, policy=None, prefix="")` renvoie un `APIRouter`
FastAPI sans stockage ni secret, monté par l'API propriétaire derrière son authentification :

```python
app.include_router(build_router([Depends(auth.principal)]), prefix="/rules")
```

| Méthode | Chemin | Corps | Réponse |
|---|---|---|---|
| GET | `/policy` | — | version, provenance du registre, années couvertes, document |
| POST | `/deadline` | faits du colis | entrée de journal DEC-001 |
| POST | `/indemnity` | faits de la réclamation, avec `parcel` (date limite recalculée) ou `deadline` et `service_code` | `{deadline, indemnity}` |
| POST | `/risk` | `{parcels: [...]}` | `{results: [...]}`, du plus urgent au moins urgent |
| POST | `/unpicked` | `{as_of, parcels: [...]}` | rapport FR-004 |
| POST | `/compliance` | `{month, as_of, parcels, indemnities}` | rapport FR-023 |

Les dates suivent l'ISO 8601 ; une heure sans fuseau est lue comme heure de Paris. Une prise en
charge sans heure, un champ inconnu, un booléen à la place d'un nombre ou une combinaison ambiguë
donnent une erreur 422 avec un message en français.

Exemple (AC-001) :

```http
POST /rules/deadline
Content-Type: application/json

{"parcel_id": "COLIS-AC001", "pickup_at": "2026-12-14T10:00:00+01:00",
 "measured": {"length_cm": 30, "width_cm": 20, "height_cm": 10},
 "distance_km": 150, "pickup_country": "FR", "delivery_country": "FR"}
```

Réponse 200, abrégée :

```json
{
  "rule": "r4t_rules.deadline",
  "decision_id": "DEC-001",
  "decider": "rule",
  "policy_version": "contract-rules-2026-12-15.v1",
  "inputs": {"pickup_at_utc": "2026-12-14T09:00:00+00:00", "distance_km": 150.0},
  "thresholds": {"small_parcel_max_cumulative_cm": 100, "long_distance_min_km": 200,
                 "pickup_cutoff_local_time": "17:00:00", "working_days": 2},
  "outcome": {"status": "computed", "category": "small", "route": "national",
              "service_code": "small_national_lt_200km", "deemed_pickup_date": "2026-12-14",
              "deadline": "2026-12-16", "missing": []},
  "requires_human": false,
  "hypotheses": ["HYP-008"],
  "explanation": "Petit colis : dimension cumulée mesurée de 60 cm, au plus 100 cm (SLA v1.0, art. 2 et 4). Envoi national de 150 km (distance routière), moins de 200 km : délai maximal de 2 jours ouvrés (art. 3). Prise en charge le lundi 14/12/2026 à 10:00 (heure de Paris), au plus tard à 17 h 00 : datée du jour même (art. 5). Le délai court à compter du jour suivant la prise en charge, en jours ouvrés (du lundi au vendredi, hors jours fériés) : date limite de présentation le mercredi 16/12/2026, même si le destinataire est absent (art. 5)."
}
```

## Intégration dans le démonstrateur colis

`src/parcel_core/contract.py` relie le moteur au démonstrateur sans le modifier :

| Point d'appel | Règle | Effet |
|---|---|---|
| `operations.main.apply_command`, action `receive` depuis l'étape « Prise en charge » | `compute_deadline` (DEC-001, FR-003) | si `contract_due` est vide : calcul avec l'heure `occurred_at` de la commande ; entrée `to_record()` dans `ParcelEvent.data["_contract"]` ; idempotent (rejeu, transfert suivant ou date déjà connue : aucun recalcul) |
| `parcel_core.manage.seed` | `compute_deadline` | échéances des colis `DEMO-001` à `DEMO-003` depuis des faits fictifs et une prise en charge datée de l'initialisation (colis de Léa : 50 × 40 × 30 cm, Tours → Lyon, 15 jours ouvrés) ; distance `mobility.maps.route_distance_km` (Azure Maps) si disponible, sinon distance déclarée ; entrées imprimées par `python -m parcel_core.manage seed` |
| `tracking.main` : `GET /tracking/network`, champ `alerts` (rôles Tour et Support) | `unpicked_parcels` (FR-004, AC-006) et `assess_deadline_risks` (FR-013, AC-024) | colis non enlevés au-delà de 24 h ; colis `at_risk`, `at_limit` ou `unknown` (reçus sans date limite), avec explication, écart en jours ouvrés et décision proposée |
| `tracking.main` : `GET /tracking/network`, champ `alerts.custody` (mêmes rôles) | `custody_gaps` (FR-004, extension) | ruptures de garde des colis en « Préparation » ou « Acheminement », voir [Alertes de rupture de garde](#alertes-de-rupture-de-garde) |

Conventions :

- **`contract_due`** = fin du dernier jour de présentation, 23:59:59 heure de Paris,
  convertie en UTC naïf comme les autres colonnes. Une présentation ce jour-là reste
  `<= contract_due` ; la date se relit par `local_day(contract_due.replace(tzinfo=UTC))`.
- **Pays.** Les noms français de la base existante (`dbo.Colis.C18`,
  `dbo.Expediteurs.C24`) passent par `country_code` (« Allemagne » → `DE`) ; un nom
  inconnu donne un pays manquant, donc « non calculable ».
- **Enregistrement (FR-004).** Faute d'horodatage d'enregistrement dans
  `r4t_parcel`, l'heure retenue est celle du premier événement du colis (imports
  historiques exclus) : l'âge est une borne basse, sans fausse alerte. Les colis
  sans événement sont comptés « non évalués ».
- **Prévision (FR-013).** ETA fraîche (moins de 2 minutes) de la tournée, sinon
  créneau de référence, comme la vue de suivi.

Limites assumées de cette première intégration :

- La commande `receive` ne porte pas encore les dimensions mesurées, la distance ni
  les pays : ajouter ces champs change le contrat APIM (`infra/api/operations.openapi.json`
  à régénérer). D'ici là, un colis reçu sans date limite reste « non calculable »
  et apparaît dans les alertes de la tour (`complete_data`).
- La remesure qui change la catégorie (AC-021) se branchera sur la même commande :
  le recalcul réutilisera l'heure de prise en charge journalisée dans `_contract`.
- Les alertes sont exposées dans la réponse existante de `/tracking/network` pour
  ne pas modifier le contrat APIM ; un chemin dédié pourra suivre avec ce contrat.
- Les données synthétiques `seed-global` et le scénario hackathon gardent leurs
  échéances fictives, choisies pour leurs scénarios de retard.

## Alertes de rupture de garde

> « Où est le colis ? » · module `src/r4t_rules/custody.py` · FR-004 (extension) · paramètres
> `alerts.custody`, ajoutés le 16/12/2026 à la politique v1 · résultats du rejeu :
> [`backtest-garde.md`](backtest-garde.md).

**Pourquoi.** Dans la base du client, 283 colis sur 4 302 sont « Perdu » (6,6 %) : 240 perdus en
transit (`EnTransit` → `Perdu`), déclarés 14 heures après leur dernier événement, et 43 perdus
avant leur prise en charge (`Enregistre` → `Perdu`). Le système existant ne connaît qu'un statut,
sans détenteur ni preuve de remise : personne ne sait qui a eu le colis en dernier. Le démonstrateur
tient une chaîne de garde (un `holder` à tout instant, remise en deux temps `release` puis
`receive` ou `load`, événements à deux horodatages, preuves, manifestes de réception). Ces alertes
détectent une rupture de cette chaîne **avant** qu'un colis soit déclaré perdu.

### Règles

Une alerte par colis, le motif le plus précis l'emporte : un colis en remise ouverte n'est jugé
que sur sa remise ; un colis sur un camion dont la tournée est terminée, sur la fin de tournée
(sauf tentative enregistrée) ; tout autre colis en garde, sur son silence. Seuils stricts
(« au-delà de »), âges calculés en UTC.

| Motif | Condition dans le démonstrateur | Seuil (`alerts.custody`) | Gravité |
|---|---|---|---|
| Remise non confirmée | `Transfer` ouvert par `release`, sans `receive` ni `load` qui le clôt | `handover_ack_hours` : 4 h | élevée : maillon manquant constaté |
| Colis resté dans le camion | colis sur un camion dont la tournée est terminée (`Route.completed_at`), sans `deliver`, `fail` ni `return` depuis le `load` | `left_on_truck_grace_minutes` : 30 min après la fin | élevée : maillon manquant constaté |
| Transit muet | colis en « Préparation » ou « Acheminement » sans événement de garde | `silent_transit_hours` : 6 h | moyenne : silence anormal, maillon peut-être seulement en retard |

Chaque alerte donne le colis, le dernier détenteur connu et le lieu, le dernier événement et son
heure, l'âge, la gravité, une explication en français et trois actions déterministes : contacter
le dernier détenteur ; vérifier la réception chez le destinataire de la remise, le camion et sa
tournée, ou le manifeste de réception du dépôt ; puis laisser l'humain décider de la suite. La
décision proposée est toujours `contact_last_holder` et `requires_human` est vrai : **la règle ne
déclare jamais un colis perdu** (NFR-013) et la lecture des alertes ne modifie aucun colis.
`CustodyReport.to_record()` produit l'entrée du journal (`rule: r4t_rules.custody`, seuils,
alertes, nombre par motif, HYP-R09).

### Seuils proposés

- **Remise : 4 heures.** Dans le démonstrateur, chaque remise est locale : chargement à quai du
  dépôt vers le camion, ou navette entre dépôts de la région de Tours. Une sortie validée que
  personne n'a confirmée après une demi-vacation laisse le colis sans détenteur confirmé.
  L'historique n'enregistre aucune remise : ce seuil n'est pas rejouable.
- **Fin de tournée : 30 minutes.** Le temps de décharger et de saisir la dernière livraison ou
  tentative (photo de preuve, puis commande) à l'arrivée ; évite une alerte au moment même où la
  tournée simulée se termine. L'historique n'enregistre aucune tournée : seuil non rejouable.
- **Transit muet : 6 heures**, calibré par le [rejeu](backtest-garde.md) des 4 302 colis. Toute
  valeur sous 14 heures signale les 240 pertes en transit avant leur déclaration, avec une avance
  de `14 h − seuil`. La part de colis livrés aussi alertés est de 97,9 % sous 6 heures, puis
  stable à 85,9 % de 6 à 13 heures ; à 14 heures, plus aucune perte n'est signalée à temps.
  6 heures est donc le plus petit seuil de ce palier : l'avance la plus grande (8 heures) pour le
  taux de fausses alertes le plus bas. C'est aussi le silence médian d'une étape en transit d'un
  colis livré.

### Ce que dit le rejeu

| Seuil du transit muet | Pertes en transit signalées | Avance médiane | Colis livrés aussi alertés | Colis retournés alertés |
|---|---|---|---|---|
| 4 h | 240 / 240 | 10 h | 97,9 % | 84,8 % |
| **6 h (retenu)** | **240 / 240** | **8 h** | **85,9 %** | **84,8 %** |
| 8 h | 240 / 240 | 6 h | 85,9 % | 84,8 % |
| 12 h | 240 / 240 | 2 h | 85,9 % | 0 % |
| 14 h | 0 / 240 | — | 85,9 % | 0 % |

Lecture honnête de ces chiffres :

- **Les pertes en transit auraient toutes été signalées, 8 heures avant leur déclaration.** Les
  durées de l'historique sont très régulières (toutes ces pertes sont déclarées exactement
  14 heures après le dernier événement) : l'avance est la même pour chaque perte.
- **Le silence seul ne distingue pas un colis lent d'un colis perdu.** Dans l'historique, la moitié
  des étapes en transit des colis livrés dure plus de 6 heures, et beaucoup dépassent les
  14 heures au bout desquelles l'exploitation déclarait la perte (de 16 à 230 heures entre prise en
  charge et mise en livraison, de 8 à 184 heures avant une nouvelle présentation). Aucun seuil
  unique n'atteint un taux de fausses alertes acceptable : 1 720 colis livrés sur 2 003 auraient
  déclenché au moins une alerte (2 781 alertes). Ces colis étaient réellement sans trace pendant
  des heures, mais la vérification se serait révélée inutile.
- **Le transit muet est donc un filet de sécurité, pas le signal principal.** Le signal principal
  est la chaîne de garde du démonstrateur : une remise non reçue ou un colis encore à bord après
  la tournée sont des maillons manquants constatés, pas des soupçons. Ces deux motifs ne sont pas
  rejouables sur l'historique ; leur efficacité reste à mesurer sur l'usage du démonstrateur.
- **Pertes avant prise en charge : aucune n'aurait été signalée par l'alerte de 24 heures**
  (0 sur 43), car elles ont été déclarées 0 à 3 heures après l'enregistrement. Ce qui manque à
  l'historique est la preuve de prise en charge : dans le démonstrateur, la première réception au
  dépôt (`receive`) est la prise en charge ; avant elle, le colis n'est pas sous la garde de R4T.
- **À la fin de l'extraction**, 625 colis en transit seraient en alerte « transit muet » et 276
  colis attendraient leur prise en charge depuis plus de 24 heures (FR-004) : à vérifier avec le
  client (enregistrements abandonnés ou coupure de l'extraction).

### Branchement dans la tour de contrôle

`parcel_core.contract.custody_facts` construit les faits depuis les tables du démonstrateur :
`Parcel` (étape, détenteur, dépôt, camion, tournée), `ParcelEvent` (dernière commande de garde
par heure métier : `receive`, `inspect`, `release`, `load`, `fail`, `deliver`, `return`),
`Transfer` (remises ouvertes, datées par leur événement `release`, de même identifiant) et
`Route.completed_at`. `tower_alerts` ajoute le champ `custody` aux `alerts` de
`GET /tracking/network` : seuils, explication, colis en garde sans événement (`not_evaluated`) et
alertes. Mêmes rôles (Tour, Support), **aucune nouvelle route** : le contrat APIM est inchangé.
Le portail affiche la section « Où est le colis ? » dans la vue de la tour, après les alertes
contractuelles : chaque ligne donne la gravité en toutes lettres, le motif, le colis, le dernier
détenteur, le lieu, le dernier événement et les actions proposées, sans information portée par la
seule couleur.

### Rejouer l'historique

L'extraction (sortie `sqlcmd` des événements, en lecture seule) reste **hors du dépôt** ; le
rapport ne contient que des agrégats et l'empreinte SHA-256 de l'extraction.

```powershell
python tools/backtest_custody.py <chemin>\evenements.psv          # régénère docs/backtest-garde.md
python tools/backtest_custody.py <chemin>\evenements.psv --output - --thresholds 4,6,8,12
```

### Limites

- Aucun calendrier d'exploitation (nuits, week-ends, horaires des dépôts) : un colis qui attend
  la nuit au dépôt déclenchera le transit muet ; à affiner dans une version 2.
- Une remise entre dépôts éloignés (ligne longue distance) demanderait un seuil par liaison ;
  4 heures vaut pour les remises locales du démonstrateur.
- Après une tentative non aboutie, le démonstrateur n'a pas de commande de retour au dépôt : le
  colis reste à bord et apparaît en transit muet 6 heures après la tentative. C'est une vraie
  rupture du processus, à corriger dans les commandes.
- Les seuils sont des propositions (HYP-R09) à recalibrer sur les premières semaines d'usage :
  c'est un paramètre de la politique, pas du code (NFR-009). Ajouter des paramètres sans modifier
  les existants laisse la politique en v1 ; changer une valeur demande une politique v2.
- Pas de chemin dédié dans `r4t_rules.api` : les alertes passent par la réponse existante de la
  tour.

## Lancer les tests

Depuis la racine du dépôt, comme la CI (Python 3.12) :

```powershell
python -m venv ..\venv-regles
..\venv-regles\Scripts\python -m pip install -r tests/requirements.txt -r src/r4t_rules/requirements.txt
..\venv-regles\Scripts\python -m ruff check src tests tools
..\venv-regles\Scripts\python -m pytest tests/unit tests/acceptance -q
```

- `tests/acceptance/test_contract_rules.py` : un test par critère (AC-001 à AC-006, AC-014 à
  AC-018, AC-021, AC-024, AC-027), nommé d'après lui.
- `tests/unit/test_rules_*.py` : cas limites (100 cm, 200 km, 17:00:00 et 17:00:01, changements
  d'heure, samedi et jour férié, heure sans fuseau, données manquantes, année non couverte, 30e et
  31e jour, 20,00 € et 20,01 €, plafond, C2B, registre `unconfigured`, jours fériés recalculés par
  la date de Pâques, empreintes des copies datées, routeur FastAPI).
- `tests/unit/test_parcel_contract.py` : branchement dans le démonstrateur (prise en
  charge, idempotence, donnée inconnue, 17 h 00, `seed`, alertes AC-006 et AC-024,
  rôles autorisés).
- `tests/unit/test_rules_custody.py`, `tests/unit/test_parcel_custody.py` et
  `tests/unit/test_backtest_custody.py` : ruptures de garde (bornes des trois seuils, priorité des
  motifs, changement d'heure, idempotence, aucune perte déclarée), par l'API de suivi, et rejeu
  sur une petite extraction en ligne.

`zoneinfo` a besoin du paquet `tzdata` sous Windows et dans les images minimales :
`src/r4t_rules/requirements.txt` l'installe, comme la CI le fait pour chaque
`src/*/requirements.txt`.
