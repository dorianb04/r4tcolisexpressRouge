# Rejeu de l'historique : alertes de rupture de garde

> Fichier généré par `python tools/backtest_custody.py <extraction>` : ne pas le modifier
> à la main. Politique `contract-rules-2026-12-15.v1`, bloc `alerts.custody` ; FR-004
> (extension). Analyse et choix des seuils : [moteur de règles](moteur-regles.md#alertes-de-rupture-de-garde).

## Données rejouées

| Élément | Valeur |
|---|---|
| Source | événements de suivi de la base du système existant, extraits en lecture seule |
| Événements, colis | 14 776 événements, 4 302 colis |
| Période (heure de Paris) | du mardi 01/09/2026 à 08:00 au lundi 14/12/2026 à 23:57 |
| Empreinte SHA-256 de l'extraction | `170a2113caebe2846f831c04116511beb50f3f92b0bb16e5c8cf608bbe89a932` |
| Données publiées | agrégats seulement : ni identifiant de colis, ni commentaire |

| Issue des colis | Colis |
|---|---|
| Perdus en transit (`EnTransit` → `Perdu`) | 240 |
| Perdus avant prise en charge (`Enregistre` → `Perdu`) | 43 |
| Livrés | 2 003 |
| Retournés à l'expéditeur | 283 |
| Annulés | 343 |
| En cours à la fin de l'extraction | 1 390 |

## Méthode

- Chaque colis est rejoué dans l'ordre de ses horodatages. Les heures de Paris sont converties en UTC : les durées tiennent compte du changement d'heure (HYP-006).
- Étapes « en transit » : `EnTransit` et `EnLivraison`. Pour chacune, la règle `custody_gaps` (motif « transit muet ») est évaluée à l'instant de l'événement suivant, ou à la fin de l'extraction : l'alerte a existé si le silence dépasse strictement le seuil. Elle aurait été levée au seuil, donc `silence − seuil` avant l'événement suivant (évaluation continue de la tour supposée).
- Attente avant prise en charge (`Enregistre`) : la règle existante `unpicked_parcels` (24 heures, FR-004), évaluée de la même façon.
- L'historique n'enregistre ni remise en deux temps ni tournée : les motifs « remise non confirmée » et « colis resté dans le camion » ne sont pas rejouables ici.
- Fin de l'extraction : son dernier horodatage. Un colis encore en cours n'est compté ni comme perte ni comme fausse alerte.

## Pertes en transit : seuil retenu de 6 heures

- Pertes signalées avant leur déclaration « Perdu » : 240 / 240 (100,0 %).
- Avance sur la déclaration : médiane 8 h, minimum 8 h, maximum 8 h.
- Silence avant la déclaration dans l'historique : médiane 14 h.

| Avance sur la déclaration | Pertes |
|---|---|
| 8 h à 9 h | 240 |

## Alertes sur des colis finalement livrés (fausses alertes)

- Colis livrés ayant déclenché au moins une alerte : 1 720 / 2 003 (85,9 %), pour 2 781 alertes.
- Silence médian d'une étape en transit d'un colis livré : 6 h ; étapes de plus de 6 heures : 2 781 / 5 566 (50,0 %).
- Colis retournés à l'expéditeur en alerte : 240 / 283 (84,8 %).
- Colis en cours en alerte à la fin de l'extraction : 625.

| Étape de l'alerte (colis livrés) | Alertes |
|---|---|
| `EnTransit` après la prise en charge | 1 521 |
| `EnTransit` après une présentation non aboutie | 780 |
| `EnLivraison` (en livraison) | 480 |

## Sensibilité au seuil du transit muet

| Seuil | Pertes en transit signalées | Avance médiane | Colis livrés en alerte | Alertes sur colis livrés | Colis retournés en alerte | En cours en alerte à la fin |
|---|---|---|---|---|---|---|
| 4 h | 240 / 240 (100,0 %) | 10 h | 1 960 / 2 003 (97,9 %) | 3 882 | 240 / 283 (84,8 %) | 704 |
| 6 h (retenu) | 240 / 240 (100,0 %) | 8 h | 1 720 / 2 003 (85,9 %) | 2 781 | 240 / 283 (84,8 %) | 625 |
| 8 h | 240 / 240 (100,0 %) | 6 h | 1 720 / 2 003 (85,9 %) | 2 500 | 240 / 283 (84,8 %) | 529 |
| 10 h | 240 / 240 (100,0 %) | 4 h | 1 720 / 2 003 (85,9 %) | 2 500 | 240 / 283 (84,8 %) | 462 |
| 12 h | 240 / 240 (100,0 %) | 2 h | 1 720 / 2 003 (85,9 %) | 2 320 | 0 / 283 (0,0 %) | 427 |
| 14 h | 0 / 240 (0,0 %) | — | 1 720 / 2 003 (85,9 %) | 2 140 | 0 / 283 (0,0 %) | 387 |
| 24 h | 0 / 240 (0,0 %) | — | 900 / 2 003 (44,9 %) | 1 200 | 0 / 283 (0,0 %) | 294 |

## Pertes avant prise en charge : alerte de 24 heures (FR-004)

- Pertes signalées avant leur déclaration : 0 / 43 (0,0 %).
- Colis enlevés plus de 24 heures après leur enregistrement (alerte FR-004 justifiée) : 0 / 3 444 (0,0 %).
- Colis encore en attente de prise en charge à la fin de l'extraction : 472, dont 276 depuis plus de 24 heures.

| Délai entre enregistrement et déclaration « Perdu » | Pertes |
|---|---|
| 0 h à 1 h | 15 |
| 3 h à 4 h | 28 |
