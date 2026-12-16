# Croyance de localisation des colis (« Palantir des colis »)

> Moteur `src/r4t_belief/` (bibliothèque standard seulement, déterministe). Contrat de sortie
> **Belief v1** (`r4t.belief.v1`), rendu par la fiche colis de la tour de contrôle.
> Rejeu chiffré : [backtest-croyance.md](backtest-croyance.md). Démonstration :
> [`docs/demo/palantir/`](demo/palantir/).

## Pourquoi

Le système doit savoir à chaque instant **où** est chaque colis, **qui** le détient et **avec
quelle certitude**. Un colis n'a plus seulement un statut : il a une **croyance**, une
distribution de probabilité sur des lieux et des détenteurs, mise à jour par chaque signal.
**Le silence est lui-même un signal** : l'incertitude croît avec le temps sans nouvelles.

La règle plate « transit muet » de 6 h (`alerts.custody`) signale les 240 pertes en transit de
l'historique 8 h avant leur déclaration, mais elle alerte aussi sur **85,9 %** des colis
finalement livrés : le silence seul ne sépare pas un colis lent d'un colis perdu. La croyance
conditionne le silence par **l'état de garde** : à rappel et avance égaux, **36,5 %** des colis
livrés passent en alerte (731 alertes contre 2 781), en validation croisée.

On ne déclare **jamais** un colis perdu par règle : on détecte la montée de l'incertitude et on
pose **une** question fermée à **la bonne personne**, seulement quand sa réponse compte.

## Entrée : l'événement générique

| Champ | Sens |
|---|---|
| `parcel_id` | identifiant du colis |
| `kind` | `registered`, `picked_up`, `transfer_released`, `transfer_received`, `loaded`, `unloaded`, `out_for_delivery`, `delivery_attempt`, `delivered`, `returned`, `cancelled`, `declared_lost`, `scan`, `position`, `planned` |
| `at`, `recorded_at` | heure de l'événement et heure d'enregistrement (UTC) ; un événement n'est connu qu'à partir de `recorded_at` |
| `place_kind`, `place_id` | lieu de l'observation (`depot`, `vehicle`, `recipient`, `relay`, `sender`, `unknown`) : le détenteur après l'événement |
| `actor_kind`, `actor_id` | qui rapporte (facultatif ; jamais de sujet personnel repris de `parcel_core`) |
| `source` | provenance lisible (affichée dans `evidence`) |
| `to_kind`, `to_id` | extension : destinataire attendu d'un `transfer_released` |
| `expected_at` | extension : mouvement prévu porté par `planned` (départ de tournée…) |

- `position` (camion) est une preuve affichée, pas une nouvelle du colis : un camion qui roule
  ne dit pas que le colis est à bord.
- `planned` ne prouve pas la présence ; il reporte le début du silence au mouvement prévu
  (HYP-B13).

### Adaptateurs (lecture seule)

**Historique du système existant** (`legacy_events`, extraction `colis_id|etat|horodatage|…`) :

| État historique | Événement générique |
|---|---|
| `Enregistre` | `registered` chez l'expéditeur |
| `EnTransit` (après l'enregistrement) | `picked_up` au dépôt `entrepot_id`, ou lieu inconnu |
| `EnTransit` (après `EnLivraison`) | `unloaded` (retour après présentation) |
| `EnLivraison` | `out_for_delivery` dans le camion `camion_id`, ou lieu inconnu |
| `Livre`, `Retourne`, `Annule`, `Perdu` | `delivered`, `returned`, `cancelled`, `declared_lost` |

Les commentaires (une douzaine de phrases types) ne sont pas utilisés.

**Démonstrateur** (`parcel_core_events(parcel, events, positions)`, typage canard, sans import
de la base) :

| `ParcelEvent.action` | Événement générique |
|---|---|
| `demo-created`, `legacy-import` | `registered` |
| `receive` | `transfer_received` au dépôt `_receipt_warehouse` |
| `inspect` | `scan` au dépôt courant |
| `release` | `transfer_released` vers `destination` (camion si `tour`, sinon dépôt) |
| `load` | `out_for_delivery` dans `truck` (clôt la remise ouverte) |
| `fail` | `delivery_attempt` (le colis reste dans le camion) |
| `deliver`, `return` | `delivered`, `returned` au dépôt `destination` |
| `Position` | `position` du camion ; `position_eta(position)` donne une ETA ponctuelle |

`Transfer` n'est pas relu : `release` et `receive`/`load` portent déjà l'ouverture et la
clôture de la remise.

## Modèle

1. **État de garde.** Le rejeu des événements donne le détenteur confirmé, la remise ouverte
   éventuelle et un état : `registered`, `transit@depot`, `transit@unknown`,
   `delivery@vehicle`, `transfer`… suffixé `+retry` après une présentation non aboutie.
2. **Survie empirique.** Pour chaque état, la courbe de Kaplan–Meier S(t) du « temps avant
   l'événement suivant » des colis normaux (livrés, retournés, annulés ; en cours = censurés),
   et l'a priori π qu'un séjour dans cet état finisse en perte déclarée. Seuls les agrégats
   sont publiés dans `src/r4t_belief/params-v1.json` (nœuds de la courbe, quantiles,
   effectifs).
3. **Anomalie.** `anomaly_p = π·G(t) / (π + (1−π)·S(t))` : un colis perdu reste muet, la perte
   survenant peu après le dernier événement (G, demi-vie 30 min) ; un colis normal suit S.
   Nulle juste après un événement confirmé, elle monte quand le silence dépasse ce que vivent
   les colis normaux **dans cet état**.
4. **Localisations.** Détenteur confirmé : `1 − anomaly_p` sur lui, le reste sur `unknown`.
   Remise ouverte : 30 % au cédant, 70 % au receveur attendu, plus la part `unknown`. En
   livraison : 30 % du doute va au destinataire (remise sans scan). Clos : livré, retourné,
   annulé (certitude) ; perte déclarée (`unknown` = 1).
5. **Entropie** (`entropy_bits`) : Shannon sur les lieux, la masse `unknown` étant répartie sur
   16 lieux possibles du réseau.
6. **À l'heure** (`p_on_time`) : `(1 − anomaly_p) × P(ETA ≤ échéance)` si une échéance
   (`datetime`, `date` ou `DeadlineResult` de `r4t_rules.compute_deadline`) et une ETA
   (instant ou quantiles `{0.1: …, 0.5: …, 0.9: …}`) sont fournies ; sinon `null`.
7. **Questions** (valeur de l'information) : dès que `anomaly_p` atteint le seuil retenu par le
   rejeu (θ = 0,11) ou que l'entropie dépasse 2 bits, une question fermée par lieu observable
   (quai du dépôt, chauffeur du camion, destinataire, expéditeur ou relais via la tour),
   classées par réduction d'entropie attendue (réponse erronée 5 % du temps) × enjeu en euros
   (`account_stake(stake_from_exposure(r4t_rules.estimate_exposure(...)), account)` : pénalité,
plus la valeur de rétention d'un compte à risque ; 1 si inconnu) ; trois au plus.
   **CON-012** : les questions portent sur le colis (« est-il ici ? »), jamais sur le
   comportement d'une personne ; aucun sujet personnel n'est repris des événements.
8. **Une réponse est un signal** : « oui, étagère B » devient un `scan` au dépôt et la
   croyance se referme.

## Contrat Belief v1

Champs (ne pas renommer) : `schema`, `parcel_id`, `as_of`, `locations[]` (`place_kind`,
`place_id`, `p`), `holder_confirmed` (`kind`, `id`, `since` ou `null`), `open_transfer`
(`from`, `to`, `released_at` ou `null`), `silence_h`, `anomaly_p`, `entropy_bits`, `p_on_time`
(`null` sans échéance ou ETA), `questions[]` (`to_role`, `target_id`, `question`,
`expected_entropy_reduction_bits`, `stake_eur`, `score`), `evidence[]` (`kind`, `at`, `source` :
huit derniers événements et dernière position). Extension : `account` (bloc du compte
expéditeur fourni par l'appelant, `account_id`, `name`, `segment`, `annual_revenue_eur`,
`at_risk`, ou `null`).

Exemple (colis Zara n° 710, 5 h après une remise déclarée mais non confirmée, simulée) :

```json
{"schema": "r4t.belief.v1", "parcel_id": "710", "as_of": "2026-12-15T14:20:00Z",
 "locations": [{"place_kind": "unknown", "place_id": "", "p": 0.8024},
               {"place_kind": "depot", "place_id": "Entrepôt Lyon Saint-Priest", "p": 0.1383},
               {"place_kind": "vehicle", "place_id": "VAN-TRS-07", "p": 0.0593}],
 "holder_confirmed": {"kind": "vehicle", "id": "VAN-TRS-07", "since": "2026-12-15T04:50:00Z"},
 "open_transfer": {"from": {"kind": "vehicle", "id": "VAN-TRS-07"},
                   "to": {"kind": "depot", "id": "Entrepôt Lyon Saint-Priest"},
                   "released_at": "2026-12-15T09:20:00Z"},
 "silence_h": 5.0, "anomaly_p": 0.8024, "entropy_bits": 4.1009, "p_on_time": 0.1976,
 "questions": [{"to_role": "Quai", "target_id": "Entrepôt Lyon Saint-Priest",
   "question": "Le colis 710 est-il physiquement présent sur votre quai (Entrepôt Lyon Saint-Priest) ?",
   "expected_entropy_reduction_bits": 0.3814, "stake_eur": 7252.9, "score": 2766.4881}, "…"],
 "evidence": [{"kind": "transfer_released", "at": "2026-12-15T09:20:00Z",
   "source": "remise déclarée par le chauffeur au quai de Lyon (simulé)"}, "…"],
 "account": {"account_id": "10", "name": "Zara", "segment": "grand compte",
             "annual_revenue_eur": 6737.9, "at_risk": true}}
```

## Démonstration : le grand compte Zara

Générées par `python tools/demo_croyance.py` (identiques à chaque exécution, vérifiées par les
tests ; `--check-extraction <evenements.psv>` vérifie que les événements réels recopiés sont
ceux de l'extraction). Chaque croyance porte le bloc `account` de Zara (compte 10, grand
compte, 6 737,90 € de chiffre d'affaires annuel, à risque) et l'enjeu des questions vaut
pénalité contractuelle + valeur de rétention du compte (HYP-B15) : 15 € + 7 237,90 € =
7 252,90 €.

- `docs/demo/palantir/croyance-zara-360.json` : le colis n° 360 cité dans la menace de
  résiliation de Zara (Tours → Le Plessis-Robinson, gros colis, date limite 07/01/2027).
  **Réel** : enregistré le 14/12 à 11:47, pris en charge à l'entrepôt 6 à 19:47, toujours en
  transit à la fin de l'extraction (23:57, anomalie 0,10). **Simulé** : aucune nouvelle
  jusqu'au jeudi 17/12 ; l'anomalie franchit le seuil à 6 h de silence (0,12, première
  question au quai de l'entrepôt 6), puis 0,17 le 15/12 au matin, 0,41 à 24 h, 0,56 quand
  Zara menace de résilier (16/12 10:12) et 0,77 le 17/12 à 8 h ; `p_on_time` tombe de 1,0 à
  0,23. La question à poser : « Le colis 360 est-il physiquement présent sur votre quai
  (entrepôt 6) ? ».
- `docs/demo/palantir/croyance-sans-nouvelles.json` : un autre colis Zara en transit (n° 710,
  Tours → Saint-Priest ; réel jusqu'à la prise en charge à l'entrepôt 2). **Simulé** : le
  chauffeur déclare l'avoir remis au quai de Lyon Saint-Priest, sans réception confirmée ;
  l'anomalie passe de 0 à 0,13 (+1 h), 0,33 (+3 h) puis 0,80 (+5 h) ; la meilleure question va
  au quai de Lyon ; la réponse « oui, étagère B » rétablit la certitude (99,8 %).

## Hypothèses

| Id | Hypothèse | Pourquoi |
|---|---|---|
| HYP-B01 | Les horodatages de l'historique sont l'heure de Paris, convertie en UTC | Même lecture que le rejeu des ruptures de garde (HYP-006) |
| HYP-B02 | Un événement daté avant l'enregistrement du colis est une erreur de saisie, ignorée | Un colis de l'historique porte un « Retourne » 13 jours avant son enregistrement |
| HYP-B03 | Une remise en deux temps se confirme normalement en minutes (médiane 10 min, 90 % en 1 h, 99 % en 4 h), a priori de perte 2 % | Aucune remise en deux temps dans l'historique ; à réajuster sur les données du démonstrateur |
| HYP-B04 | Un état jamais observé retombe sur un état voisin (sans `+retry`, même détenteur), sinon sur une survie large (médiane 24 h) | Ne jamais rester sans modèle, ni inventer une précision absente |
| HYP-B05 | Au-delà du plus long silence observé, la survie est divisée par deux à chaque silence médian de l'état | Prolongement prudent et explicable de la courbe empirique |
| HYP-B06 | La survie ne descend jamais sous un demi-colis sur n + 1 ; l'a priori de perte est lissé (+0,5 / +1) et jamais sous 0,5 % | « Jamais vu sur n colis » n'est pas « impossible » ; aucun état n'est réputé sans perte |
| HYP-B07 | En livraison, 30 % du doute va au destinataire (remise non scannée) | Rend la question au destinataire possible ; à mesurer |
| HYP-B08 | Une échéance en date vaut la fin de ce jour, heure de Paris | Les dates limites du moteur de règles sont des jours calendaires |
| HYP-B09 | L'ETA est linéaire entre quantiles et prolongée par la pente voisine | Distribution minimale suffisante pour `p_on_time` |
| HYP-B10 | La masse `unknown` est répartie sur 16 lieux du réseau pour l'entropie | Ordre de grandeur du réseau de démonstration (dépôts et camions) |
| HYP-B11 | Le couloir (villes d'enlèvement et de livraison) n'est pas utilisé | Il ne change pas la distribution des silences dans l'historique |
| HYP-B12 | Démonstration : ETA autour du jour prévu (10 % à 9 h, médiane 14 h, 90 % le lendemain 19 h), le lendemain de la prise en charge pour le n° 360 | L'historique ne donne pas d'ETA |
| HYP-B13 | Un mouvement prévu (`planned`) reporte le début du silence à l'heure prévue | Un colis qui attend une tournée planifiée n'est pas « sans nouvelles » |
| HYP-B15 | Enjeu d'une question = pénalité contractuelle (`estimate_exposure`) + valeur de rétention du compte s'il est à risque : chiffre d'affaires annuel + 500 € de coût d'acquisition d'un client | Perdre un grand compte coûte bien plus que la pénalité d'un colis ; un compte qui n'est pas à risque ne met pas son chiffre d'affaires en jeu sur un colis |
| HYP-B16 | Démonstration Zara : les identifiants d'entrepôt de l'historique sont repris tels quels (« entrepôt 6 », « entrepôt 2 ») ; les lieux de la suite simulée (navette VAN-TRS-07, quai de Lyon Saint-Priest) sont fictifs ; distance routière approchée (235 et 440 km) pour la date limite | La correspondance identifiant → ville n'est pas stable dans la base (voir notifications) ; pour un gros colis, la distance ne change pas le délai |
| HYP-B14 | Un colis perdu l'est peu après son dernier événement (demi-vie 30 min), puis reste muet ; la réponse humaine est fausse 5 % du temps ; cédant 30 % / receveur 70 % pendant une remise ouverte | Certitude juste après un événement confirmé ; le cédant a déclaré la remise |

## Limites

- Historique synthétique : toutes les pertes surviennent dans `transit@depot` et sont déclarées
  exactement 14 h après le dernier événement. Le gain mesuré vient du conditionnement par
  l'état ; sur données réelles, π et S doivent être réajustés (`--write-params`) et le gain peut
  être plus faible.
- Les 43 pertes juste après l'enregistrement sont déclarées en 0 à 3 h : aucun silence ne peut
  les révéler avant.
- Pas encore de saisonnalité (nuit, week-end) ni de dépendance au couloir : un dépôt fermé la
  nuit compte comme du silence, sauf mouvement prévu (`planned`).
- L'attente d'un colis au dépôt avant une tournée planifiée est du silence tant qu'aucun
  `planned` ni scan d'inventaire ne la couvre.
- Les réponses humaines sont traitées comme un `scan` ; une réponse « non » n'est pas encore
  modélisée comme événement (elle doit au moins être journalisée pour la tour).

## Branchement (étape d'intégration)

1. Dans la fiche colis : `parcel_core_events(parcel, events, positions)` puis
   `believe(events, now, default_params(), deadline=compute_deadline(...), eta=position_eta(last_position), stake_eur=account_stake(stake_from_exposure(estimate_exposure(...)), account), account=account)`
   et `.to_dict()` ; aucune nouvelle route HTTP n'est nécessaire. En Python, `belief.state`
   (état de garde) et `belief.alert` (seuil θ atteint) aident au tri sans sortir du contrat.
2. Émettre `planned` (avec `expected_at`) quand une tournée est validée ou replanifiée.
3. Les réponses aux questions deviennent des événements (`scan` au lieu confirmé) ; la
   croyance se recalcule.
4. Liste de la tour : trier par `anomaly_p` puis par meilleur `score` de question ; ne montrer
   les questions qu'aux rôles destinataires (`to_role`).

## Reproduire

```bash
python tools/backtest_croyance.py <evenements.psv> --write-params   # rejeu + paramètres
python tools/demo_croyance.py --check-extraction <evenements.psv>  # instantanés de démo
python -m pytest tests/unit/test_belief.py -q
```

L'extraction reste hors dépôt ; seuls les agrégats sont publiés.
