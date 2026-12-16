# Matrice d'impact (DEC-004 étendu, `impact-questions.v1`)

## À quoi elle sert

Un imprévu arrive en texte libre depuis l'API fournie (HYP-010) : bulletin préfectoral, message de
chauffeur, rectificatif. La qualification DEC-004 répond à trois questions (type, gravité, zone).
La matrice d'impact va plus loin : **une seule requête Microsoft-Decision-1.1** évalue, en une passe
parallèle, des dizaines de variables calibrées sur **tous les corridors et véhicules du moment**
(29 à 30 questions pour la démo, 93 pour le réseau complet des 6 dépôts : 30 corridors orientés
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
`docs/demo/palantir/impact-neige-lyon.json` (réponses **écrites à la main**, `simulated: true`) :

```json
{"schema": "r4t.impact-matrix.v1", "incident_id": "evt-blizzard-lyon-20261217",
 "received_at": "2026-12-17T06:40:00Z", "source_sha256": "…",
 "question_version": "impact-questions.v1", "model_version": "microsoft-decision-1.1",
 "policy_version": "2026-12-15.v1", "simulated": true,
 "incident": {"type": {"choice": "weather", "p": {"weather": 0.88, "road": 0.08, "…": 0.04}},
              "severity_score": 2.57, "severity_levels": {"faible": 0.01, "moyenne": 0.05,
              "forte": 0.3, "bloquante": 0.64},
              "duration": {"choice": "plus_6h", "p": {"…": 0.0}}},
 "corridors": [{"corridor": "Tours>Lyon", "p_affected": 0.74,
                "delay_levels": {"aucun": 0.03, "moins_30": 0.07, "30_120": 0.3, "plus_120": 0.6},
                "expected_delay_min": 131.6, "route": "human_validates"}],
 "vehicles": [{"vehicle_id": "VAN-TRS-01", "p_affected": 0.74, "p_unavailable": 0.04,
               "delay_levels": {"…": 0.0}, "expected_delay_min": 131.6,
               "route": "human_validates"}],
 "route": "human_decides",
 "questions_for_humans": [{"variable": "corridors[Tours>Lyon].p_affected",
   "question": "La circulation des véhicules R4T est-elle perturbée aujourd'hui sur Tours>Lyon (…) ?",
   "to_role": "Tour de contrôle", "reason": "confiance 0,74 entre 0,60 et 0,85"}]}
```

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
- **HYP-I06** — Forme des réponses `noul` (`{"type": "noul", "noul": p}`) et `score`
  (`{"type": "score", "score": s, "probabilities": [...]}`) prise dans la documentation Microsoft
  Learn ; le parseur accepte aussi `probability`, une liste d'objets `{value, label, probability}`
  ou un dictionnaire par niveau. Un `score` sans distribution part chez un humain.

## Limites

- **Non vérifié en direct** : l'appel réel du 16/12/2026 a été refusé (HTTP 401
  `PermissionDenied`, action de données `Microsoft.CognitiveServices/accounts/AIServices/providers/action`
  manquante pour le compte utilisé). Les quatre jeux de `docs/demo/impact/*.json` sont des
  réponses **plausibles écrites à la main** ; toute matrice rejouée porte `"simulated": true`.
  Relancer `python tools/impact_demo.py --live --record` dès que le rôle d'inférence est accordé.
- **Calibration à valider** : les probabilités de Decision-1.1 sont calibrées en général, pas sur
  nos textes. Les seuils 0,85 / 0,60 doivent être vérifiés sur des imprévus étiquetés par l'équipe
  avant toute automatisation.
- **Sensibilité à la formulation** : les scores changent avec la rédaction et l'ordre des niveaux.
  Toute modification des questions change `impact-questions.v1` et impose de rejouer les exemples.
- **Pourquoi pas des règles** : sur les textes de démo, un if/else à mots-clés rate la négation
  (« l'A10 n'est finalement plus coupée »), les faits multiples (bouchon et hayon dans un même
  message) et les lieux qui ne sont pas des dépôts (Montélimar, Valence, A89).
