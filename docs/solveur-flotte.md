# Solveur de flotte à l'instant t, avec relais (processus 18.0)

Le « Palantir des colis » répond à une question : à l'instant t, que doivent faire nos 22
Renault Master pour minimiser les pénalités contractuelles, sans jamais laisser un colis sans
gardien ? Le module `src/r4t_fleet` (bibliothèque standard uniquement, déterministe, < 1 s
pour 1 390 colis et 22 camions) **propose** un plan `r4t.fleet-plan.v1`. Le superviseur le
valide ou le refuse : rien n'est appliqué automatiquement (DEC-003, DEC-005, FR-012).

## Qui fait quoi

| Brique | Rôle |
|---|---|
| Modèle de décision (Decision-1.1, branche `feat/matrice-impact`) | Transforme l'incident en **matrice d'impact v1** : probabilités par corridor et par véhicule, niveaux de retard, routage de confiance. |
| `r4t_rules` | Date limite contractuelle (`compute_deadline`) et indemnité en cas de retard (`estimate_exposure`, barème v1.1, grille DEC-002). |
| `r4t_fleet` (ce module) | Calcule le plan de la vague : missions, relais, colis différés, KPI, valeur du m³, différences, « et si ». |
| Agent Tour de contrôle | Explique le plan fourni ; ne le calcule jamais. |
| Superviseur | Valide le plan (identifiant `inputs_sha256`) ou répond à la question fermée. |

## Données réelles prises en compte (lecture seule)

22 Renault Master (Paris 5, Tours 5, Marseille 4, Lyon 3, Issy-les-Moulineaux 3, Bourges 2),
1 040 kg et 3,65 m³ chacun (CON-009). 1 390 colis actifs (24,1 t, 389 m³) : la capacité
d'une vague (22,9 t, 80 m³) fait du **volume** le goulot (× 4,8), pas le poids (× 1,06).
29 % des colis restent dans leur région (dépôt le plus proche) : ils partent en direct le jour
même, sans dépôt. 34 colis dépassent un camion : signalés, jamais affectés (AC-022).

## Objectif (lexicographique) et contraintes

1. **Garde** : chaque colis a toujours un gardien (dépôt ou camion). Un relais est un transfert
   en deux temps : le camion A remet (`parcels_out`), le camion B accepte (`parcels_in`), au
   même point et à la même heure.
2. **Pénalités espérées** : Σ P(retard) × indemnité du barème (25 % particulier, 50 %
   professionnel, 75 % grand compte, sur le prix de la grille DEC-002).
3. **Kilomètres** (coût indicatif), puis **CO₂** (diesel B7, 10 L/100 km, 3,10 kgCO2e/L).
4. **Stabilité** : bonus pour garder la mission précédente d'un camion.

Contraintes dures : poids **et** volume à chaque instant de la tournée, ouverture du camion,
amplitude du chauffeur (retour au dépôt d'attache le jour même), un colis = un seul camion à la
fois, un camion déjà parti ne change de mission qu'à son **prochain arrêt** (décision 3).

## Méthode

1. **Réseau** : une navette directe entre deux dépôts si l'aller-retour tient dans
   l'amplitude, sinon un relais à Bourges ou Lyon (chaque chauffeur fait un aller-retour vers le
   point de rencontre). Plus court chemin en nombre de vagues puis en km ; chaque colis reçoit
   sa suite d'étapes (enlèvement, traction(s), livraison, ou direct même région).
2. **Valeur d'une étape** : pénalité espérée si l'étape attend une vague − pénalité si elle
   part maintenant, avec un départage minime par l'ancienneté.
3. **Affectation gloutonne** des camions : à chaque pas, l'option (tournée locale, navette,
   paire de relais) qui évite le plus de pénalité par camion ; sac à dos volumique trié par
   € évités par m³. Les tournées mixtes sont construites par insertion la moins coûteuse puis
   améliorées par 2-opt (enlèvement avant livraison et charge respectés) : les livraisons
   libèrent des m³ que les enlèvements réutilisent. Le retard espéré des corridors A>B et B>A
   s'ajoute au temps d'une traction ; au-delà de l'amplitude, le corridor est fermé pour la vague.
4. **Réparation** quand une matrice d'impact arrive : les camions partis gardent leur mission
   (modifiable au prochain arrêt, après validation), les autres sont re-planifiés avec le bonus
   de stabilité ; `diff` liste chaque changement.
5. **Valeur du m³ par corridor** : pénalité espérée évitée par 1 m³ de plus, réévaluée sur les
   colis différés du corridor (sac à dos fractionnaire, HYP-F15).

## Routage de confiance de la matrice d'impact

| Route (confiance) | Effet dans le plan |
|---|---|
| `automatic` (≥ 0,85) | Retard appliqué (espérance et variance). |
| `human_validates` (0,60 – 0,85) | Retard appliqué en espérance **et** « et si » : le plan si vrai, le plan si faux, l'enjeu en €, une seule question fermée. |
| `human_decides` (< 0,60) | Rien n'est appliqué : un humain qualifie d'abord. |

Un véhicule `p_unavailable ≥ 0,5` (route appliquée) passe en réserve. Niveaux de retard
(HYP-I01) : aucun 0 min, moins_30 15 min, 30_120 75 min, plus_120 180 min.

## Hypothèses

Toutes versionnées dans `src/r4t_fleet/policy-v1.json` (NFR-009) et listées dans chaque plan.

| Id | Hypothèse | Pourquoi |
|---|---|---|
| HYP-F01 | 30 km/h sur les 8 premiers et derniers km, 80 km/h au-delà | Utilitaire < 3,5 t, mélange urbain/route. |
| HYP-F02 | 6 min par arrêt + 1 min par colis ; 20 min au dépôt | Ordre de grandeur messagerie. |
| HYP-F03 | 20 min de relais (remise puis acceptation) | Transfert de garde en deux temps. |
| HYP-F04 | Amplitude 12 h, 10 h de travail effectif, retour le jour même | Code du travail (utilitaire léger, hors CE 561/2006). |
| HYP-F05 | Relais à Bourges et Lyon | Centraux, décision avec Dorian. |
| HYP-F06 | Vol d'oiseau × 1,3 si la paire manque à la matrice routière | Repli documenté de `distances-routieres.json` (Azure Maps). |
| HYP-F07 | Écart-type de 45 min par étape + 12 min par 100 km | Incertitude de base sans incident. |
| HYP-F08 | Porte arrière 158 × 182 cm, plancher 300 cm | Contrôle d'ouverture CON-009. |
| HYP-F09 | EnTransit au dépôt d'enlèvement ; EnLivraison au dépôt de livraison | Position fine absente de l'extraction. |
| HYP-F10 | Une étape par vague, vagues du lundi au samedi à 7 h, livraison type +5 h | Lisibilité et prudence. |
| HYP-F11 | Colis enregistré : délai compté depuis l'enregistrement | Prudent, prise en charge à venir. |
| HYP-F12 | Profils : grand compte, particulier ; destinataire inconnu = particulier ; repli 75 % | Barème v1.1, repli prudent. |
| HYP-F13 | International hors périmètre de la flotte | Remise partenaire. |
| HYP-F14 | 0,30 €/km ; CO₂ de la table TransportSimulationVehicleEnergyProfiles | Hypothèse de simulation. |
| HYP-F15 | Valeur du m³ par réévaluation gloutonne | Approximation explicable. |

## Ce que le solveur ne fait pas

- Il n'applique rien : `requires_human: true`, décideur `optimizer`.
- Il n'évalue jamais un chauffeur (NFR-007, AC-034) : seuls les véhicules et les corridors
  portent une probabilité.
- Pas de repositionnement à vide ni de relais multiples dans la même journée (version suivante).
- Pas d'OR-Tools (pas de roue Windows ARM64) : l'interface `FleetSolver.plan` permet de le
  brancher plus tard.

## Démonstration

```powershell
python tools/plan_flotte.py <extraction_sla.psv> `
  --impact docs/demo/palantir/impact-neige-lyon.json --demo-dir docs/demo/palantir
```

Matrice d'impact : `impact-neige-lyon.json`, produite par la branche `feat/matrice-impact`
(Decision-1.1, données simulées) ; `impact-neige-lyon.fixture.json` est un repli hors ligne.

| Plan (jeudi 17/12/2026) | Colis planifiés | Différés | Relais | Pénalité espérée | km | CO₂ |
|---|---|---|---|---|---|---|
| `plan-avant.json` (7 h 30) | 919 | 438 | 2 | 1 831 € | 4 716 | 1 462 kg |
| `plan-si-oui.json` (7 h 40, Tours>Lyon touché) | 815 | 542 | 0 | 1 889 € | 2 674 | 829 kg |
| `plan-si-non.json` (7 h 40, Tours>Lyon non touché) | 963 | 394 | 1 | 1 853 € | 4 079 | 1 265 kg |

34 colis hors gabarit sont signalés dans les trois plans.

- **Avant** : le colis de Léa (DEMO-LEA-0001, Tours → Lyon, 50×40×30 cm, C2C) part en relais
  VAN-TRS-03 → VAN-LYO-02 à Bourges et il est livré le 18/12.
- **Si oui** : avec la neige, plus aucune traction vers Lyon ne tient dans l'amplitude. Les
  relais sont annulés et le colis de Léa reste sous la garde du dépôt de Tours. Il repart le
  18/12 et il est livré le 19/12, avant le 24/12 qu'elle attend et la date limite du 06/01/2027.
- **Si non** : le relais de Bourges est maintenu (+24 colis par camion) et Léa est livrée le 18/12.
- **Question fermée** posée à la tour de contrôle : « La circulation est-elle perturbée sur
  Tours>Lyon ? ». L'enjeu (`stake_eur`) additionne l'écart de pénalité espérée et l'écart de
  coût kilométrique entre les deux plans (détail dans `stake_breakdown_eur`).

Les fichiers de démonstration ne contiennent que des agrégats : les missions, les KPI, les 200
colis à la pénalité espérée la plus forte et le colis de Léa. L'extraction et le plan complet
(`--out`) restent hors du dépôt (CON-003). Les identifiants de camions suivent la convention
de la matrice d'impact (`VAN-TRS-01`, `VAN-LYO-01`…).

Un corridor impraticable aujourd'hui n'est pas abandonné. Le colis reste sous la garde du
dépôt, et son arrivée estimée suit le réseau sans incident à partir de la vague suivante
(retards de l'incident conservés, par prudence).

## Intégration (étape suivante)

La tour de contrôle lit `r4t.fleet-plan.v1` ; la matrice routière peut être rafraîchie par
`mobility` (Azure Maps) ; l'explication passe par `POST /ai/incidents/{id}/explain` avec le
plan fourni. Aucune nouvelle route HTTP n'est ajoutée ici.
