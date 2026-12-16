# Fil d'or « Le colis de Léa » : dossier de preuve rejouable (plan B)

> Généré par `tools/scenario_lea.py` à partir de faits fictifs et d'une horloge figée : ne pas modifier à la main.
> Répétition au niveau des moteurs (`r4t_rules`, `r4t_notify`, `r4t_ai.decisions`), hors ligne : aucun réseau, aucun nuage, aucune base, aucun appel de modèle (réponses fictives rejouées, signalées comme telles). Ce n'est pas encore le fil d'or de bout en bout dans le démonstrateur (AC-028).

- **Colis** : `DEMO-LEA-0001`, gros colis 50 × 40 × 30 cm, 9 kg, de Entrepôt Tours à Entrepôt Lyon (446,6 km), entre particuliers (C2C).
- **Contrat** : présentation au plus tard le mer. 06/01/2027. **Attente de Léa** : le jeu. 24/12/2026.
- **Date prévue** : ven. 18/12/2026, puis mar. 22/12/2026 après le blizzard. **Remis** le mar. 22/12/2026 au point relais choisi par Léa (« Relais fictif Lyon 1 »).

## Chronologie

| # | Étape | Quand (heure de Paris) | Acteur (rôle) | Décision | Règle ou modèle (version) | Preuve |
|---|---|---|---|---|---|---|
| 1 | Prise en charge à Tours | lun. 14/12/2026 10:00 | agent de quai, entrepôt de Tours | DEC-001 : gros colis (120 cm), 15 jours ouvrés, date limite mer. 06/01/2027 ; Léa attend le jeu. 24/12/2026 | règle contract-rules-2026-12-15.v1 | PR-1.1 |
| 2 | Tournée planifiée et validée | mer. 16/12/2026 16:05 | superviseur du dépôt de Tours | DEC-003 : navette faisable (226 kg et 1,266 m³, pour 1 040 kg et 3,65 m³), validée ; signalé au superviseur : DEMO-TRS-0005 ; date prévue ven. 18/12/2026 | affectation scenario-lea-tour-assignment.v1 (pas l'optimiseur réel) | PR-2.1 |
| 3 | Départ et positions simulées | jeu. 17/12/2026 06:00 | simulateur de flotte | aucune décision : 5 positions marquées simulées, une toutes les 30 s au rejeu | simulateur du scénario (polyligne fixe) | PR-3.1 |
| 4 | Imprévu reçu et qualifié | jeu. 17/12/2026 07:40 | responsable de la tour de contrôle | DEC-004 : météo, gravité élevée, zone LYO (Entrepôt Lyon) ; confiance 0,81 : l'agent propose, un humain valide ; reçu 2 fois, enregistré une fois | microsoft-decision-1.1, réponse fictive ; seuils 0,85 et 0,60 | PR-4.1 |
| 5 | Replanification approuvée | jeu. 17/12/2026 07:55 | responsable de la tour de contrôle | DEC-005 : version 1 refusée, version 2 approuvée ; nouvelle date mar. 22/12/2026 ; FR-013 : dans les temps, 9 jours ouvrés de marge | proposition scenario-lea-replanning.v1 (pas l'optimiseur réel) ; règle contract-rules-2026-12-15.v1 | PR-5.1 |
| 6 | Léa prévenue, elle choisit un point relais | jeu. 17/12/2026 07:56 | service de notification (règle), puis Léa | DEC-011 : 2 messages simulés (Léa, Jeanne) ; DEC-010 : 5 options, Léa choisit « Relais fictif Lyon 1 » ; adresse hors liste blanche : 0 message | notifications-2026-12-16.v1 ; notification-templates-2026-12-16.v1 | PR-6.1 |
| 7 | Promesse de remboursement bloquée | jeu. 17/12/2026 12:30 | agent du support (brouillon), garde DEC-007 | DEC-007 : brouillon promettant un remboursement bloqué (0,91 pour un seuil de 0,30) : revue humaine, rien n'est envoyé | microsoft-decision-1.1, réponse fictive ; seuil de la garde 0,30 | PR-7.1 |
| 8 | Remise en point relais, dossier clos | mar. 22/12/2026 14:10 | livreur du dernier kilomètre (rôle, sans nom) | DEC-001 : SLA respecté (présenté le mar. 22/12/2026, avant la date attendue par Léa) ; dossier clos et scellé | règle contract-rules-2026-12-15.v1 | PR-8.2 |

## Ce que montre ce dossier

| # | Exigences | Ce qui est montré |
|---|---|---|
| 1 | FR-001, FR-003, NFR-011, DEC-001 | Événement de prise en charge à deux horodatages (heure de l'événement, heure d'enregistrement) ; date limite contractuelle calculée par le moteur, comme AC-005 : début janvier, alors que Léa attend le 24 décembre. |
| 2 | FR-006, DEC-003 | Capacité du Renault Master vérifiée (1 040 kg, 3,65 m³), comme AC-022 : chaque colis dans une seule tournée, un colis trop lourd signalé au lieu d'être affecté ; proposition validée par le superviseur. |
| 3 | FR-028, AC-033, NFR-007 | Positions marquées « simulées », sans nom de chauffeur ; la tournée complète se rejoue à l'identique depuis la trace. |
| 4 | FR-010, FR-005, FR-011, DEC-004 | Le même événement reçu 2 fois n'est enregistré qu'une fois (1 doublon ignoré), comme AC-007 ; la probabilité enregistrée passe par les seuils réels de DEC-004 (0,85 et 0,60). |
| 5 | FR-012, FR-013, DEC-005 | La replanification n'est appliquée qu'après l'approbation d'une version précise (empreinte) ; la date prévisionnelle est comparée à la date limite, comme AC-024 : 1 colis de la tournée à risque, avec l'écart en jours ouvrés et la décision proposée. |
| 6 | FR-016, FR-009, FR-022, AC-009, AC-019, AC-023, NFR-006, DEC-010, DEC-011 | Nouvelle date et options par le canal simulé vers lea@example.invalid, avec l'imprévu, la décision et son décideur dans le dossier (partie notification d'AC-009) ; choix du point relais tracé (comme AC-023) ; une adresse hors liste blanche est bloquée (AC-019). |
| 7 | FR-018, DEC-007 | L'IA sait dire non : dès 0,30, le brouillon qui promet un remboursement part en revue humaine, comme AC-012 ; la réponse du modèle est une fixture rejouée. |
| 8 | FR-008, FR-022, FR-003 | Remise prouvée (photo et signature fictives), délai contractuel respecté, dossier scellé : chaque étape a sa preuve. |

Contrôles du dossier : **complet** (13 sur 13).

## Ce que ce dossier ne prouve pas

- Le fil d'or de bout en bout dans le démonstrateur (AC-028) : ici, les moteurs sont appelés directement, sans l'API, la page de suivi ni la carte de la tour de contrôle.
- La qualité du modèle de décision : les probabilités sont des fixtures rédigées pour la répétition ; seul leur passage par les seuils réels est montré.
- L'optimiseur et le recalcul réel des dates : l'affectation et les propositions de replanification sont des substituts déterministes, signalés comme tels.
- L'itinéraire réel : la polyligne est simplifiée ; seule la distance de 446,6 km vient d'Azure Maps.

## Rejouer (plan B)

```powershell
python tools/scenario_lea.py --replay docs/demo/lea-fil-dor.json --pace 1
python tools/scenario_lea.py --inbox docs/demo/lea-fil-dor.json
```

22 événements, 14 preuves, 15 décisions, 5 messages simulés, 14 positions simulées. Empreinte SHA-256 du dossier JSON : `7940a91bd0d9da4416821d0ab350f5da374652f4d90c83cf29de6adcdb811622`.
