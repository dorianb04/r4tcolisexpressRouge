# Tableau de bord du SLA et indicateurs de référence

> Généré par `tools/sla_dashboard.py` à partir d'une extraction en lecture seule de la base `R4TColisExpress` (`tools/sql/extraction_sla.sql`) ; ne pas éditer à la main.
> Données arrêtées au 14/12/2026 à 23 h 59 (heure de Paris, fin des données) · règles `contract-rules-2026-12-15.v1` · FR-023, AC-027, FR-004, DEC-001, DEC-002.

## 1. Indicateurs de référence

Les indicateurs de la spécification (« Indicateurs de réussite ») mesurés par le moteur de règles sur tout le jeu de données.

| Indicateur | Base de la spécification | Mesuré | Cible |
|---|---|---|---|
| Colis avec date limite (GOAL-002) | 0 % | 3444 sur 3444 colis pris en charge (100,0 %) | 100 % |
| Colis non enlevés visibles (FR-004, AC-006) | 0 sur 276 | **276** colis en attente depuis plus de 24 h, le plus ancien enregistré le 27/11 | 276 sur 276 |
| Respect du SLA, petit colis (GOAL-003) | non calculable | 541 dans le délai, 87 en retard sur 932 (58,0 % au moins) | au moins 95 % par mois |
| Respect du SLA, gros colis (GOAL-003) | non calculable | 1676 dans le délai, 0 en retard sur 2512 (66,7 % au moins) | au moins 95 % par mois |

## 2. Respect du SLA par catégorie et par mois (article 7)

Taux = colis présentés dans le délai / colis pris en charge dans le mois (date de prise en charge réputée). Engagement : au moins 95 % par catégorie et par mois. La borne basse compte comme hors délai les colis encore en cours ou non calculables ; la borne haute les compte comme dans le délai.

```mermaid
xychart-beta
    title "Petit colis : taux mensuel (barres) et engagement 95 % (ligne)"
    x-axis ["2026-09", "2026-10", "2026-11", "2026-12"]
    y-axis "Colis présentés dans le délai (%)" 0 --> 100
    bar [77.1, 57.8, 32.0, 54.5]
    line [95, 95, 95, 95]
```

```mermaid
xychart-beta
    title "Gros colis : taux mensuel (barres) et engagement 95 % (ligne)"
    x-axis ["2026-09", "2026-10", "2026-11", "2026-12"]
    y-axis "Colis présentés dans le délai (%)" 0 --> 100
    bar [100.0, 100.0, 41.7, 53.8]
    line [95, 95, 95, 95]
```

| Mois | Catégorie | Pris en charge | Dans le délai | En retard | En cours | Non calculable | Borne basse | Borne haute | Engagement |
|---|---|---|---|---|---|---|---|---|---|
| 2026-09 | petit colis | 153 | 118 | 35 | 0 | 0 | 77,1 % | 77,1 % | ❌ non tenu |
| 2026-09 | gros colis | 343 | 343 | 0 | 0 | 0 | 100,0 % | 100,0 % | ✅ tenu |
| 2026-10 | petit colis | 116 | 67 | 49 | 0 | 0 | 57,8 % | 57,8 % | ❌ non tenu |
| 2026-10 | gros colis | 372 | 372 | 0 | 0 | 0 | 100,0 % | 100,0 % | ✅ tenu |
| 2026-11 | petit colis | 25 | 8 | 3 | 14 | 0 | 32,0 % | 88,0 % | ❌ non tenu |
| 2026-11 | gros colis | 48 | 20 | 0 | 28 | 0 | 41,7 % | 100,0 % | à confirmer |
| 2026-12 | petit colis | 638 | 348 | 0 | 290 | 0 | 54,5 % | 100,0 % | à confirmer |
| 2026-12 | gros colis | 1749 | 941 | 0 | 808 | 0 | 53,8 % | 100,0 % | à confirmer |

## 3. Indemnités de retard (barème v1.1)

Aucune réclamation n'est enregistrée dans les données : aucune indemnité n'est due, en attente de validation ni validée. Le tableau donne l'**exposition**, ce que coûterait chaque retard s'il était réclamé dans les 30 jours (grille fictive de la spécification ; validation humaine au-delà de 20,00 €).

| Typologie du client | Colis en retard | Exposition | Dont validation humaine | Non chiffrés |
|---|---|---|---|---|
| a confirmer | 1 | 0,00 € | 0 | 1 |
| grand compte | 86 | 744,00 € | 0 | 0 |
| **Total** | **87** | **744,00 €** | | |

## 4. Distances et dates limites non calculables

La règle ne devine jamais (DEC-001) : une donnée manquante rend la date limite « non calculable ». Distances des petits colis nationaux :

| Origine de la distance | Colis |
|---|---|
| itinéraire routier le plus court | 913 |

Aucune date limite non calculable.

## 5. Méthode et hypothèses

| Code | Hypothèse |
|---|---|
| HYP-005 | La prise en charge est datée par le premier passage « EnTransit » : les données n'ont pas de scan d'enlèvement. |
| HYP-006 | Les dates de la base sont lues comme des heures de Paris. |
| H-DIST | Distance : itinéraire routier le plus court (Azure Maps, voiture) entre les centres des communes d'enlèvement et de livraison, les adresses exactes n'étant pas géocodées. À défaut, borne à vol d'oiseau : 200 km ou plus si la distance à vol d'oiseau atteint 200 km, moins de 200 km si 1,5 fois cette distance reste sous 200 km, sinon date limite non calculable. |
| H-PRES | La première présentation est la première issue d'une mise en livraison : livré, destinataire absent, accès impossible ou refus. Un colis perdu ou retourné sans présentation n'est jamais présenté. |
| H-PROFIL | Profil du barème lu dans dbo.TypologieClients : « particulier » donne un envoi entre particuliers (25 %), « grand compte » un envoi entre entreprises d'un grand compte (75 %) ; « a confirmer » n'est pas chiffré. Le volume annuel estimé tient lieu des colis des douze mois précédents (aucun client ne dépasse 1 000). |
| H-PRIX | Prix du transport : grille fictive de la spécification (HYP-002). La vue dbo.v_TarificationColis tarife autrement (5 € pour un petit colis en France, le poids en euros pour un gros colis, 20 € à l'international) : écart à soumettre aux coachs. |
| H-EXPO | Aucune réclamation n'est enregistrée et dbo.Colis.MontantRemboursementHT est vide : l'exposition est ce qui serait dû si chaque retard était réclamé dans les 30 jours, sans exclusion de l'article 6. Ce n'est ni une dette constatée ni une décision. |
| H-ATTENTE | Seuls les colis encore « Enregistre » attendent leur enlèvement ; un colis annulé ou perdu avant sa prise en charge n'est pas en attente. |

Distances : itinéraire le plus court (Azure Maps Route Directions, mode voiture, routeType=shortest) entre les centres des communes (geo.api.gouv.fr), calculé le 16/12/2026. Les règles du contrat (SLA v1.0, barème v1.1), le calendrier et la grille sont des données versionnées (`contract-rules-2026-12-15.v1`, NFR-009), détaillées dans [`moteur-regles.md`](moteur-regles.md).

Régénérer, avec un accès en lecture à la base :

```bash
sqlcmd -S <serveur> -d <base> --authentication-method ActiveDirectoryAzCli -W -s "|" -w 4000 -i tools/sql/extraction_sla.sql -o extraction.psv
python tools/sla_dashboard.py --extract extraction.psv --write
```
