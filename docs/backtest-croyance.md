# Rejeu de l'historique : croyance de localisation contre règle plate de 6 heures

> Fichier généré par `python tools/backtest_croyance.py <extraction>` : ne pas le
> modifier à la main. Méthode et hypothèses : [croyance colis](croyance-colis.md).

## Données rejouées

| Élément | Valeur |
|---|---|
| Événements, colis | 14 776 événements, 4 302 colis |
| Période (UTC) | du 2026-09-01 au 2026-12-14 |
| Empreinte SHA-256 de l'extraction | `170a2113caebe2846f831c04116511beb50f3f92b0bb16e5c8cf608bbe89a932` |
| Données publiées | agrégats seulement : ni identifiant de colis, ni commentaire |

| Issue des colis | Colis |
|---|---|
| Livrés | 2 003 |
| Retournés | 283 |
| Annulés | 343 |
| Déclarés perdus | 283 |
| En cours à la fin de l'extraction | 1 390 |

## Méthode

- Chaque colis est rejoué ; chaque séjour dans un état (dernier événement → suivant)
  est un « silence ». La croyance lève une alerte dès que `anomaly_p` atteint le seuil θ :
  le silence d'alerte dépend de l'état (survie empirique et a priori de perte propres).
- **Validation croisée à deux plis par colis** : la survie utilisée pour un colis est
  ajustée sur l'autre moitié des colis (aucun colis n'évalue ses propres paramètres).
- Règle plate : alerte si le silence dépasse strictement 6 h en `EnTransit` ou
  `EnLivraison` (même périmètre que la règle « transit muet » de `alerts.custody`).
- Avance = déclaration « Perdu » − instant de l'alerte. Un colis en cours n'est compté
  ni comme perte ni comme fausse alerte.

## Résultat à rappel égal (pertes en transit)

| Indicateur | Règle plate 6 h | Croyance θ = 0,11 (retenu) |
|---|---|---|
| Pertes en transit signalées avant déclaration | 240 / 240 (100,0 %) | 240 / 240 (100,0 %) |
| Avance médiane (min – max) | 8,0 h (8,0 h – 8,0 h) | 8,0 h (8,0 h – 8,0 h) |
| Colis livrés en alerte (fausses alertes) | 1 720 / 2 003 (85,9 %) | 731 / 2 003 (36,5 %) |
| Alertes sur colis livrés | 2 781 | 731 |
| Colis retournés en alerte | 240 / 283 (84,8 %) | 240 / 283 (84,8 %) |
| Colis en cours en alerte à la fin | 625 | 502 |

Contrôle dans l'échantillon (paramètres ajustés sur tout l'historique, θ = 0,11) : pertes signalées 240 / 240 (100,0 %), colis livrés en alerte 731 / 2 003 (36,5 %).

Le seuil retenu garde le rappel **et** l'avance de la règle plate. En acceptant une avance plus courte, le minimum de fausses alertes à rappel égal est atteint pour θ = 0,16 : colis livrés en alerte 551 / 2 003 (27,5 %), avance médiane 2,0 h.

## Silence d'alerte par état (θ retenu, paramètres de tout l'historique)

| État | Séjours observés | Pertes | A priori de perte | Silence médian | Silence p90 | Alerte après |
|---|---|---|---|---|---|---|
| `delivery@unknown` | 1 000 | 0 | 0,50 % | 4,0 h | 4,0 h | 4,0 h |
| `delivery@unknown+retry` | 600 | 0 | 0,50 % | 4,0 h | 4,0 h | 4,0 h |
| `delivery@vehicle` | 1 346 | 0 | 0,50 % | 6,0 h | 24,0 h | 24,0 h |
| `delivery@vehicle+retry` | 180 | 0 | 0,50 % | 8,0 h | 8,0 h | 8,0 h |
| `registered` | 3 787 | 43 | 1,01 % | 6,0 h | 24,0 h | 24,0 h |
| `transit@depot` | 1 497 | 240 | 9,84 % | 16,0 h | — | 6,0 h |
| `transit@depot+retry` | 180 | 0 | 0,50 % | 18,0 h | 18,0 h | 18,0 h |
| `transit@unknown` | 1 000 | 0 | 0,50 % | 42,0 h | 230,0 h | 231,0 h |
| `transit@unknown+retry` | 600 | 0 | 0,50 % | 29,0 h | 184,0 h | 184,0 h |

## Sensibilité au seuil θ (validation croisée)

| θ | Pertes en transit signalées | Avance médiane | Colis livrés en alerte | Alertes sur colis livrés | Colis retournés en alerte |
|---|---|---|---|---|---|
| 0,05 | 240 / 240 (100,0 %) | 13,5 h | 1 049 / 2 003 (52,4 %) | 1 049 | 269 / 283 (95,1 %) |
| 0,10 | 240 / 240 (100,0 %) | 11,7 h | 971 / 2 003 (48,5 %) | 971 | 240 / 283 (84,8 %) |
| 0,11 (retenu) | 240 / 240 (100,0 %) | 8,0 h | 731 / 2 003 (36,5 %) | 731 | 240 / 283 (84,8 %) |
| 0,15 | 240 / 240 (100,0 %) | 2,0 h | 551 / 2 003 (27,5 %) | 551 | 0 / 283 (0,0 %) |
| 0,16 | 240 / 240 (100,0 %) | 2,0 h | 551 / 2 003 (27,5 %) | 551 | 0 / 283 (0,0 %) |
| 0,20 | 0 / 240 (0,0 %) | — | 311 / 2 003 (15,5 %) | 311 | 0 / 283 (0,0 %) |
| 0,25 | 0 / 240 (0,0 %) | — | 7 / 2 003 (0,3 %) | 7 | 0 / 283 (0,0 %) |
| 0,30 | 0 / 240 (0,0 %) | — | 2 / 2 003 (0,1 %) | 2 | 0 / 283 (0,0 %) |
| 0,40 | 0 / 240 (0,0 %) | — | 2 / 2 003 (0,1 %) | 2 | 0 / 283 (0,0 %) |
| 0,50 | 0 / 240 (0,0 %) | — | 2 / 2 003 (0,1 %) | 2 | 0 / 283 (0,0 %) |
| 0,70 | 0 / 240 (0,0 %) | — | 2 / 2 003 (0,1 %) | 2 | 0 / 283 (0,0 %) |
| 0,90 | 0 / 240 (0,0 %) | — | 0 / 2 003 (0,0 %) | 0 | 0 / 283 (0,0 %) |

## Pertes juste après l'enregistrement

- Pertes déclarées depuis l'état `registered` : 43 ; signalées avant déclaration par la croyance : 0. Elles sont déclarées
  0 à 3 h après l'enregistrement, plus vite qu'aucun silence ne peut le révéler.

## Lecture honnête

- Le gain vient du **conditionnement par l'état** : un colis sans dépôt connu ou en
  retour après présentation reste longtemps muet sans être perdu ; la croyance ne
  s'en inquiète qu'au-delà de ce que vivent les colis normaux dans cet état.
- Données synthétiques : toutes les pertes surviennent dans un seul état et sont
  déclarées exactement 14 h après le dernier événement. Sur données réelles, l'a priori
  et la survie par état doivent être réajustés ; le gain peut être plus faible.
- Le couloir (villes d'enlèvement et de livraison) ne change pas la distribution des
  silences dans cet historique : il n'est donc pas utilisé (HYP-B11).
