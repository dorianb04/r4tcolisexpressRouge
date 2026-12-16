# Solveur de flotte à l'instant t, avec relais (processus 18.0)

Le « Palantir des colis » répond à une question : à l'instant t, que doivent faire nos 22
Renault Master pour perdre le moins de **valeur** possible, sans jamais laisser un colis sans
gardien ?

Le module `src/r4t_fleet` (bibliothèque standard uniquement, déterministe, moins d'une seconde
pour 1 390 colis et 22 camions) **propose** un plan `r4t.fleet-plan.v1`. Le superviseur le
valide ou le refuse : rien n'est appliqué automatiquement (DEC-003, DEC-005, FR-012).

## Qui fait quoi

| Brique | Rôle |
|---|---|
| Modèle de décision (Decision-1.1, `feat/matrice-impact`) | Transforme l'incident en **matrice d'impact v1** : probabilités par corridor et par véhicule, niveaux de retard et routage de confiance. |
| `r4t_rules` | Fournit la date limite contractuelle et l'indemnité de retard (barème v1.1, grille DEC-002, poids du profil). |
| Analyse du support (`docs/ROI.md` §4) | Signale les **comptes à risque** (`accounts_at_risk`), comme un indicateur et non comme une probabilité. |
| `r4t_fleet` | Calcule la vague : missions, relais, colis différés, KPI, référence FIFO, valeur du m³, différences et « et si ». |
| Agent Tour de contrôle | Explique le plan fourni, sans jamais le calculer. |
| Superviseur | Valide le plan (`inputs_sha256`) ou répond à la question fermée. |

## Objectif (ordre strict) et contraintes

1. **Garde** : chaque colis a toujours un gardien (dépôt ou camion). Un relais est un transfert
   en deux temps : le camion A remet (`parcels_out`), puis le camion B accepte (`parcels_in`),
   au même point et à la même heure.
2. **Valeur en jeu** = pénalité contractuelle + valeur de rétention du compte, s'il est à risque.
   - La pénalité est Σ P(retard) × indemnité, déjà pondérée par profil dans `r4t_rules` :
     particulier 25 %, entreprise 50 %, grand compte 75 %, fort volume 100 % du prix.
   - Valeur de rétention = (chiffre d'affaires annuel + coût d'acquisition) × 0,10. Le coût
     d'acquisition vaut 500 € par entreprise et 40 € par particulier (`ROI.md` §1, HYP-F16).
     Elle est répartie entre les colis actifs du compte (HYP-F17).
3. **Kilomètres** (coût indicatif), puis **CO₂** (diesel B7, 10 L/100 km, 3,10 kgCO2e/L).
4. **Stabilité** : bonus pour garder la mission précédente d'un camion.

Contraintes dures :

- poids **et** volume à chaque instant de la tournée ;
- passage par l'ouverture du camion ;
- amplitude du chauffeur (retour au dépôt le jour même) ;
- un seul camion à la fois par colis ;
- un camion parti ne change de mission qu'à son **prochain arrêt** (décision 3).

Chaque colis porte `account_id`, `value_at_stake_eur`, `retention_share_eur` et
`expected_value_lost_eur`. Le plan expose `kpis.account_value_protected_eur` (part de
rétention servie dans la vague), `kpis.baseline_fifo` et `kpis.value_gained_vs_fifo_eur`, ainsi
que `accounts_at_risk[]` (colis planifiés, valeur protégée, comparaison avec FIFO).

## Méthode

1. **Réseau** : navette directe entre deux dépôts si l'aller-retour tient dans l'amplitude,
   sinon relais à Bourges ou à Lyon. Le chemin le plus court se compte en vagues, puis en km.
   Chaque colis reçoit sa suite d'étapes : enlèvement (« Enregistre »), traction(s), livraison,
   ou trajet direct dans la même région.
2. **Valeur d'une étape** = pénalité si elle attend une vague − pénalité si elle part
   maintenant, + part de rétention × P(étape faite dans la vague), + départage par l'ancienneté.
3. **Affectation gloutonne** : à chaque pas, on retient l'option (tournée locale, navette,
   paire de relais) qui protège le plus de valeur par camion, avec un sac à dos volumique trié
   en € par m³.
   - Les tournées mixtes sont construites par insertion la moins coûteuse, puis améliorées par
     2-opt : les livraisons libèrent des m³ que les enlèvements réutilisent.
   - Le retard espéré des corridors traversés allonge la traction. Au-delà de l'amplitude, le
     corridor est fermé pour la vague : le colis reste au dépôt, avec une arrivée estimée sur
     le réseau sans incident.
4. **Référence FIFO** (HYP-F18) : même jeu de colis et même réseau, mais camions remplis dans
   l'ordre d'enregistrement. On l'évalue avec la même valeur en jeu.
5. **Réparation** : les camions partis gardent leur mission, les autres sont re-planifiés avec
   le bonus de stabilité, et `diff` liste chaque changement.
6. **Valeur du m³ par corridor** : valeur évitée par un m³ de plus (HYP-F15).

## Routage de confiance et question fermée

| Route (confiance) | Effet dans le plan |
|---|---|
| `automatic` (≥ 0,85) | Retard appliqué (espérance et variance). |
| `human_validates` (0,60 à 0,85) | Retard appliqué en espérance, et la variable devient candidate au « et si ». |
| `human_decides` (< 0,60) | Rien n'est appliqué : un humain qualifie d'abord. |

**Choix de la question.** Le « et si » recalcule le plan « si oui » et « si non » pour chaque
variable `human_validates`. Il pose **une seule** question fermée, celle dont la réponse change
le plus la valeur (valeur perdue + coût km). Les autres candidates figurent dans
`what_if.candidates`. Une question sans enjeu n'est pas posée (`ask_human: false`).

**Véhicules.** Un véhicule avec `p_unavailable ≥ 0,5` (route appliquée) passe en réserve.

**Niveaux de retard** (HYP-I01) : aucun 0 min, moins_30 15 min, 30_120 75 min, plus_120 180 min.

## Hypothèses

Toutes les hypothèses sont versionnées dans `src/r4t_fleet/policy-v1.json` (NFR-009) et
listées dans chaque plan.

| Id | Hypothèse |
|---|---|
| HYP-F01 | 30 km/h sur les 8 premiers et 8 derniers km, 80 km/h au-delà. |
| HYP-F02 | 6 min par arrêt + 1 min par colis ; 20 min de manutention au dépôt. |
| HYP-F03 | 20 min de relais (remise puis acceptation). |
| HYP-F04 | Amplitude de 12 h, 10 h de travail effectif, retour le jour même (Code du travail, utilitaire léger hors CE 561/2006). |
| HYP-F05 | Points de relais : Bourges et Lyon. |
| HYP-F06 | Paire absente de la matrice Azure Maps : vol d'oiseau × 1,3 (courts trajets) ou × 1,15 au-delà de 100 km. |
| HYP-F07 | Écart-type de 45 min par étape + 12 min par 100 km. |
| HYP-F08 | Porte arrière de 158 × 182 cm, plancher de 300 cm (CON-009). |
| HYP-F09 | « EnTransit » : colis au dépôt d'enlèvement ; « EnLivraison » : au dépôt de livraison. |
| HYP-F10 | Une étape par vague ; vagues du lundi au samedi à 7 h. |
| HYP-F11 | Colis « Enregistre » : délai compté depuis l'enregistrement. |
| HYP-F12 | Profils du barème ; destinataire inconnu = particulier ; repli à 75 %. |
| HYP-F13 | Les envois internationaux sont hors périmètre de la flotte. |
| HYP-F14 | 0,30 €/km ; CO₂ tiré de la table de simulation de Nora. |
| HYP-F15 | Valeur du m³ par réévaluation gloutonne. |
| HYP-F16 | Poids de rétention de 0,10 : c'est la part de la valeur du compte mise en jeu par une vague de retards, **pas** une probabilité de départ (non fiable selon `ROI.md` §4). |
| HYP-F17 | Part de rétention égale pour chaque colis actif du compte ; un colis différé met toute sa part en jeu. |
| HYP-F18 | Référence FIFO : allocation dans l'ordre d'enregistrement. |

## Ce que le solveur ne fait pas

- **Il n'applique rien** : chaque plan porte `requires_human: true` et le décideur `optimizer`.
- **Il n'évalue jamais un chauffeur** (NFR-007, AC-034) : il ne devine pas non plus une
  probabilité de départ client ; un compte à risque reste un indicateur fourni en entrée.
- **Pas de repositionnement à vide**, ni plusieurs relais le même jour.
- **Pas d'OR-Tools** (pas de roue Windows ARM64). L'interface `FleetSolver.plan` permet de le
  brancher plus tard.

## Démonstration

```powershell
python tools/plan_flotte.py <extraction_sla.psv> `
  --impact docs/demo/palantir/impact-neige-lyon.json --demo-dir docs/demo/palantir
```

Les entrées de la démonstration :

- **matrice d'impact** : `impact-neige-lyon.json`, issue de `feat/matrice-impact`
  (`impact-neige-lyon.fixture.json` sert de repli hors ligne) ;
- **comptes à risque** : `comptes-a-risque.json`, d'après `ROI.md` §4.

| Plan (jeudi 17/12/2026) | Planifiés | Différés | Relais | Valeur perdue | Gain vs FIFO | Comptes protégés | km |
|---|---|---|---|---|---|---|---|
| `plan-avant.json` (7 h 30) | 1 170 | 186 | 3 | 2 430 € | 463 € | 950 € | 6 443 |
| `plan-si-oui.json` (7 h 40, Bourges>Lyon touché) | 969 | 387 | 0 | 2 682 € | 211 € | 817 € | 3 514 |
| `plan-si-non.json` (7 h 40, Bourges>Lyon non touché) | 1 222 | 134 | 1 | 2 488 € | 384 € | 949 € | 5 464 |

34 colis hors gabarit sont signalés dans chaque plan.

- **Zara** (grand compte, Tours) : 20 colis actifs sur 22 sont planifiés, contre 13 en FIFO
  (gain de 236 €). Le colis 360 part en navette VAN-TRS-02 vers Issy-les-Moulineaux, puis il
  est livré au Plessis-Robinson le 18/12.
- **Vertbaudet** (grand compte, Saint-Mandé) : 41 colis sur 43 sont enlevés dans la vague,
  contre 34 en FIFO. Le colis 1475 est enlevé et livré en direct (Saint-Mandé → Bagnolet) par
  VAN-PAR-01. Les 2 colis restants partent à l'international.
- **Question fermée** : « La circulation est-elle perturbée sur Bourges>Lyon ? ». C'est la
  variable à plus fort enjeu (779 €). Si oui, Lyon est isolé pour les tractions et les relais
  sont annulés ; si non, le relais Marseille–Bourges à Lyon est maintenu. Tours>Lyon, que la
  matrice posait aussi, ne change rien au plan (enjeu nul) : on ne dérange donc pas l'humain
  pour cette question.

Les fichiers de démonstration ne contiennent que des agrégats : les missions, les KPI, les
200 colis à plus forte valeur perdue et les colis des comptes à risque. L'extraction et le plan
complet (`--out`) restent hors du dépôt (CON-003). Les identifiants de camions suivent la
matrice d'impact (`VAN-TRS-01`…).

## Intégration (étape suivante)

- La tour de contrôle lit `r4t.fleet-plan.v1`.
- `mobility` (Azure Maps) peut rafraîchir la matrice routière.
- L'explication passe par `POST /ai/incidents/{id}/explain`, avec le plan fourni.
- Aucune route HTTP n'est ajoutée.
