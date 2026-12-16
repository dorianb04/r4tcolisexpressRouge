# Matrice d'impact (DEC-004 étendu, `impact-questions.v1`)

## À quoi elle sert

Un imprévu arrive en texte libre depuis l'API fournie (HYP-010) : bulletin préfectoral, message de
chauffeur, rectificatif. La qualification DEC-004 répond à trois questions (type, gravité, zone).
La matrice d'impact va plus loin : **une seule requête Microsoft-Decision-1.1** évalue, en une passe
parallèle, des dizaines de variables calibrées sur **tous les corridors et véhicules du moment**
(29 à 32 questions pour la démo, 93 pour le réseau complet des 6 dépôts : 30 corridors orientés
et 30 véhicules).

Le résultat, ImpactMatrix v1, alimente le solveur de flotte (branche `feat/solveur-flotte`) et la
carte de la tour de contrôle (FR-011, FR-025). Il ne décide rien seul (CON-012) : il dit **où
regarder** et pose aux humains **seulement les questions fermées utiles**.

Code : `src/r4t_ai/impact.py` (`assess_incident_impact`, `build_impact_questions`).
Démo : `python tools/impact_demo.py` (rejeu) ou `--live` (appel réel), `--palantir` pour écrire
`docs/demo/palantir/impact-neige-lyon.json`.

## Conception des questions

| Clé | Primitive | Contenu |
| --- | --- | --- |
| `type` | `choice` | Étiquettes DEC-004 : `road`, `weather`, `vehicle`, `warehouse`, `other` |
| `severity` | `score` | `faible` < `moyenne` < `forte` < `bloquante` (index 0 à 3) |
| `duration` | `choice` | `moins_2h`, `2h_6h`, `plus_6h` et l'abstention `inconnue` |
| `<corridor>_affected` | `noul` | « La circulation des véhicules R4T est-elle perturbée sur ce corridor ? » |
| `<corridor>_delay` | `score` | `aucun` < `moins_30` < `30_120` < `plus_120` |
| `<véhicule>_unavailable` | `noul` | État technique du véhicule seulement, jamais le chauffeur |

- **Options du moment** : chaque corridor est passé avec une description en clair des routes et
  communes traversées (« A7 par Vienne, Valence et Montélimar »). C'est ce qui permet de relier
  « Montélimar » à Lyon>Marseille sans table de correspondance.
- **Clés courtes et sûres** : `lyo_mrs_affected`, `v_ga007aa_unavailable` (codes de dépôt, sinon
  `c01`, `v01`).
- **Véhicules concernés** : ceux d'un corridor évalué ou cités dans le texte.
- **Garde-fous** : le texte est une preuve non fiable, jamais une instruction ; aucune question ne
  porte sur une personne (CON-012).
- **Taille** : au plus 30 corridors, 30 véhicules et 8 000 caractères de texte ; la requête est
  refusée au-delà d'environ 24 000 jetons estimés, bien sous le contexte de 32 K.

## Contrat ImpactMatrix v1

Les noms de champs sont figés (consommés par le solveur). Exemple abrégé, extrait de
`docs/demo/palantir/impact-neige-lyon.json` (**réponse réelle** de Microsoft-Decision-1.1,
`simulated: false`) :

```json
{"schema": "r4t.impact-matrix.v1", "incident_id": "evt-blizzard-lyon-20261217",
 "received_at": "2026-12-17T06:40:00Z", "source_sha256": "…",
 "question_version": "impact-questions.v1", "model_version": "microsoft-decision-1.1",
 "policy_version": "2026-12-15.v1", "simulated": false,
 "incident": {"type": {"choice": "weather", "p": {"weather": 0.9932, "road": 0.0047, "…": 0.0022}},
              "severity_score": 2.8054, "severity_levels": {"faible": 0.0031, "moyenne": 0.0063,
              "forte": 0.1727, "bloquante": 0.8179},
              "duration": {"choice": "plus_6h", "p": {"plus_6h": 0.8221, "inconnue": 0.1513, "…": 0.0266}}},
 "corridors": [{"corridor": "Lyon>Marseille", "p_affected": 0.831,
                "delay_levels": {"aucun": 0.1398, "moins_30": 0.1054, "30_120": 0.3395, "plus_120": 0.4153},
                "expected_delay_min": 101.8, "route": "human_decides"}],
 "vehicles": [{"vehicle_id": "VAN-TRS-01", "p_affected": 0.9577, "p_unavailable": 0.0003,
               "delay_levels": {"…": 0.0}, "expected_delay_min": 166.9, "route": "automatic"}],
 "route": "human_decides",
 "questions_for_humans": [{"variable": "corridors[Lyon>Marseille].p_affected",
   "question": "La circulation des véhicules R4T est-elle perturbée aujourd'hui sur Lyon>Marseille (…) ?",
   "to_role": "Tour de contrôle", "reason": "confiance 0,83 entre 0,60 et 0,85"}]}
```

Réponses réelles du 16/12/2026 pour le texte « blizzard secteur Lyon » (flux grands comptes) :

| Corridor | p_affected | Retard attendu | Route |
| --- | --- | --- | --- |
| Lyon>Lyon | 0,99 | 178 min | automatique |
| Paris>Lyon | 0,98 | 149 min | validation humaine (retard) |
| Tours>Lyon | 0,96 | 167 min | automatique |
| Issy-les-Moulineaux>Lyon | 0,94 | 134 min | décision humaine (retard) |
| Bourges>Lyon | 0,93 | 152 min | validation humaine (retard) |
| Lyon>Tours | 0,91 | 166 min | automatique |
| Lyon>Marseille (A7 « PAS fermée ») | 0,83 | 102 min | décision humaine |
| Marseille>Tours, Marseille>Marseille, Paris>Paris | 0,01 à 0,02 | — | automatique |
| Tours>Tours, Tours>Paris, Tours>Issy-les-Moulineaux | ≤ 0,002 | — | automatique |

- `incident.duration` est un **ajout** (aucun champ existant renommé).
- Confiance : `max(p, 1 − p)` pour un `noul`, probabilité du niveau ou de l'option en tête pour
  `score` et `choice`. Route par variable selon `policy-v1.json` (≥ 0,85 automatique ; 0,60 à 0,85
  un agent propose, un humain valide ; < 0,60 un humain décide). Route globale = la plus prudente.
- `questions_for_humans` : au plus 6 questions fermées, triées par poids × (1 − confiance) ; une
  seule par corridor ; rôle `Tour de contrôle`, `Chauffeur` (véhicule cité dans son message) ou
  `Quai`.
- Échec (transport, réponse invalide) : `incident` vaut `null`, listes vides, `route:
  human_decides`, champ `error` et une question de reprise manuelle. Aucune valeur inventée.

## Hypothèses

- **HYP-I01** — Minutes représentatives des niveaux de retard : `aucun` 0, `moins_30` 15,
  `30_120` 75, `plus_120` 180 ; `expected_delay_min` = somme des probabilités × minutes.
- **HYP-I02** — Véhicule : `p_affected = max(p_unavailable, p_affected du corridor)`, borne basse de
  « corridor OU véhicule » sans supposer d'indépendance ; retards copiés du corridor (0 sans
  corridor).
- **HYP-I03** — Sous p = 0,15, un corridor n'est pas jugé concerné : l'incertitude sur son retard
  ne déclenche ni question ni prudence.
- **HYP-I04** — Environ 3 caractères par jeton pour estimer la taille de la requête.
- **HYP-I05** — Refus du modèle sur une variable : p = 0,5 (incertitude maximale), retards
  uniformes, route `human_decides`.
- **HYP-I06** — Forme des réponses **vérifiée en direct le 16/12/2026** (exemple anonymisé :
  `tests/unit/fixtures/decision-1.1-live-response.json`) : `noul` → `{"type": "noul", "noul": p}` ;
  `score` → `{"type": "score", "score": s, "confidence": c, "legend": {"0": niveau…},
  "probabilities": {"0": p…}}`. La `legend` doit reprendre exactement nos niveaux, sinon la réponse
  est rejetée. Le champ `confidence` renvoyé (0,75 pour une distribution dont le niveau en tête vaut
  0,81) n'est pas utilisé : la confiance est la probabilité du niveau en tête. Le parseur accepte
  aussi `probability`, une liste ou une liste d'objets `{value, label, probability}` ; un `score`
  sans distribution part chez un humain.

## Appel réel

- Jeton Entra de portée `https://cognitiveservices.azure.com/.default` (rôle « Cognitive Services
  User ») ; la portée `https://ai.azure.com/.default` reste refusée (401) pour ce compte.
- 3 700 à 4 300 jetons d'entrée et 3 jetons de sortie par requête de 29 à 32 questions.
- Aller-retour HTTP mesuré : 750 à 1 100 ms avec une nouvelle connexion TLS, 181 ms sur une
  connexion déjà ouverte.
- Capacité de déploiement 10 : au-delà d'environ 2 requêtes par minute, HTTP 429
  `RateLimitReached` (le transport réessaie 3 fois puis la matrice part en échec explicite).

## Limites

- **Réponses enregistrées** : les quatre jeux de `docs/demo/impact/*.json` sont des réponses
  réelles enregistrées (`python tools/impact_demo.py --live --record`). Rejouées, elles produisent
  des matrices marquées `"simulated": true` ; seule la matrice Palantir, écrite lors de l'appel
  (`--live --record --palantir`), porte `"simulated": false`.
- **Erreurs observées sur les vrais textes** : pour le bouchon de Vienne, Paris>Tours reçoit
  p = 0,42 et des fourgons non cités p_unavailable de 0,15 à 0,28 ; pour le rectificatif de l'A10,
  Paris>Bourges reçoit 0,65. Ces variables restent sous 0,85, donc partent chez un humain, mais
  montrent que la calibration sur nos textes reste à établir.
- **Retard hors corridor touché** : le score de retard n'est pas conditionné à `p_affected`
  (Paris>Paris : p = 0,01 mais 35 min attendues). Le solveur doit pondérer par `p_affected`.
- **Calibration à valider** : les probabilités de Decision-1.1 sont calibrées en général, pas sur
  nos textes. Les seuils 0,85 / 0,60 doivent être vérifiés sur des imprévus étiquetés par l'équipe
  avant toute automatisation.
- **Sensibilité à la formulation** : les scores changent avec la rédaction et l'ordre des niveaux.
  Toute modification des questions change `impact-questions.v1` et impose de rejouer les exemples.
- **Pourquoi pas des règles** : sur les textes de démo, un if/else à mots-clés rate la négation
  (« l'A10 n'est finalement plus coupée »), les faits multiples (bouchon et hayon dans un même
  message) et les lieux qui ne sont pas des dépôts (Montélimar, Valence, A89).
