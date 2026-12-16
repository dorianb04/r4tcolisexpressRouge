# Traçabilité des exigences

> Généré par `tools/traceability.py` — ne pas éditer à la main.
> Régénérer après toute modification de la spécification, des tests ou de la cartographie : `python tools/traceability.py --write` ; vérifier que ce fichier est à jour : `python tools/traceability.py --check`.

Sources : [`docs/specification.md`](specification.md) (version 0.3.1), tests Python de `tests/`, tests JS/TS du dépôt et [`tests/traceability-map.json`](../tests/traceability-map.json).

Un test est relié à un identifiant par son nom (`test_ac012_…`, classe `TestAC012`), sa docstring (« AC-012 ») ou une entrée justifiée de la cartographie. Un critère d'acceptation est **automatisé** dès qu'au moins un test lui est relié ; une exigence l'est dès qu'un de ses critères l'est. Un test relié directement à une exigence (« direct ») est affiché, mais n'entre pas dans les indicateurs.

Résultats des tests : non fournis, chaque test relié est « non exécuté » (`--junit test-results.xml` ajoute les statuts ; les fichiers versionnés sont générés sans).

## 1. Indicateurs

| Indicateur | Valeur | Cible (GOAL-007) | Atteinte |
|---|---|---|---|
| Exigences FR reliées à au moins un critère (spécification) | 29 / 29 (100 %) | ≥ 80 % | ✅ |
| Exigences FR reliées à au moins un critère automatisé | 18 / 29 (62,1 %) | ≥ 80 % | ❌ |
| dont exigences MUST reliées à un critère automatisé | 13 / 21 (61,9 %) | — | — |
| Fil d'or (tranche 1) : exigences FR reliées à au moins un critère | 7 / 7 (100 %) | 100 % | ✅ |
| Fil d'or (tranche 1) : exigences FR reliées à un critère automatisé | 5 / 7 (71,4 %) | 100 % | ❌ |
| Décisions DEC reliées à au moins un critère | 15 / 15 (100 %) | ≥ 80 % | ✅ |
| Décisions DEC reliées à au moins un critère automatisé | 11 / 15 (73,3 %) | ≥ 80 % | ❌ |
| Critères d'acceptation automatisés (au moins un test relié) | 22 / 36 (61,1 %) | — | — |

## 2. Couverture par tranche

### Tranche 0 — Fondations (première heure, sans code)

Aucune exigence ni décision : spécification, journal, critères d'acceptation, vérification des accès (Fabric, Foundry, API d'imprévus).

### Tranche 1 — Le fil d'or minimal

Fil d'or : GOAL-007 y vise 100 % des exigences reliées à un critère exécutable.

Exigences reliées à un critère automatisé : 5 / 7.

Décisions : DEC-001, DEC-003 (détail en section 4).

| Exigence | Priorité | Critères | Tests automatisés |
|---|---|---|---|
| FR-001 — Quand un colis est enlevé ou entre au dépôt, le système enregistre un événement de prise… | MUST | AC-002, AC-004, AC-028 | AC-002 : [`test_ac002_after_1700_on_friday_deemed_monday_and_due_thursday`](../tests/acceptance/test_contract_rules.py), [`test_ac002_pickup_after_1700_is_deemed_next_working_day_through_the_wiring`](../tests/unit/test_parcel_contract.py)<br>AC-004 : [`test_ac004_handover_at_exactly_1700_is_dated_the_same_day`](../tests/acceptance/test_contract_rules.py), [`test_ac004_pickup_at_exactly_1700_stays_on_the_same_day`](../tests/unit/test_parcel_contract.py) |
| FR-003 — Le système calcule et conserve la date limite contractuelle de chaque colis pris en… | MUST | AC-001, AC-002, AC-003, AC-004, AC-005, AC-028 | AC-001 : [`test_ac001_small_parcel_150km_due_wednesday`](../tests/acceptance/test_contract_rules.py), [`test_ac001_deadline_is_computed_at_pickup_and_stored_end_of_paris_day_in_utc`](../tests/unit/test_parcel_contract.py)<br>AC-002 : [`test_ac002_after_1700_on_friday_deemed_monday_and_due_thursday`](../tests/acceptance/test_contract_rules.py), [`test_ac002_pickup_after_1700_is_deemed_next_working_day_through_the_wiring`](../tests/unit/test_parcel_contract.py)<br>AC-003 : [`test_ac003_christmas_and_weekend_are_not_working_days`](../tests/acceptance/test_contract_rules.py)<br>AC-004 : [`test_ac004_handover_at_exactly_1700_is_dated_the_same_day`](../tests/acceptance/test_contract_rules.py), [`test_ac004_pickup_at_exactly_1700_stays_on_the_same_day`](../tests/unit/test_parcel_contract.py)<br>AC-005 : [`test_ac005_big_parcel_due_6_january_2027`](../tests/acceptance/test_contract_rules.py), [`test_ac005_big_parcel_from_tours_to_lyon_gets_15_working_days`](../tests/unit/test_parcel_contract.py)<br>direct : [`test_lea_scenario_deadline_and_risk_are_those_of_the_rules_engine`](../tests/unit/test_scenario_lea.py) |
| FR-005 — Le système n'enregistre chaque événement qu'une seule fois, même s'il est reçu plusieurs… | MUST | AC-007 | AC-007 : [`test_incident_ingestion_is_idempotent_and_rejects_ambiguous_updates`](../tests/unit/test_parcel_process.py)<br>direct : [`test_command_replay_conflict_old_version_and_old_event`](../tests/unit/test_parcel_process.py), [`test_lea_scenario_incident_received_twice_is_ingested_once`](../tests/unit/test_scenario_lea.py) |
| FR-006 — Le système propose des tournées faisables par entrepôt, en respectant la capacité du… | MUST | AC-022, AC-028 | AC-022 : [`test_ac022_no_tour_exceeds_capacity_and_unfit_parcel_is_reported`](../tests/unit/test_fleet_solver.py)<br>direct : [`test_lea_scenario_tour_respects_the_truck_capacity_and_flags_the_oversized_parcel`](../tests/unit/test_scenario_lea.py) |
| FR-007 — Quand un chauffeur enregistre une tentative, le système exige un résultat structuré… | MUST | AC-008 | — |
| FR-008 — Quand un chauffeur enregistre une tentative, le système exige au moins une preuve… | MUST | AC-008 | direct : [`test_s1_custody_then_delivery_requires_distinct_receipt_and_private_proof`](../tests/unit/test_parcel_process.py) |
| FR-022 — Le système tient pour chaque colis un dossier de preuve : événements, preuves, décisions… | MUST | AC-009, AC-028 | AC-009 : [`test_ac009_validated_replanning_gives_each_recipient_a_new_date_and_a_full_trace`](../tests/acceptance/test_notifications.py)<br>direct : [`test_lea_scenario_every_step_has_a_proof_and_a_journaled_decision`](../tests/unit/test_scenario_lea.py) |

### Tranche 2 — L'imprévu et la carte en direct

Exigences reliées à un critère automatisé : 6 / 10.

Décisions : DEC-004, DEC-005, DEC-011, DEC-013, DEC-015 (détail en section 4).

| Exigence | Priorité | Critères | Tests automatisés |
|---|---|---|---|
| FR-010 — Le système interroge l'API d'imprévus toutes les 2 minutes et conserve chaque événement… | MUST | AC-007 | AC-007 : [`test_incident_ingestion_is_idempotent_and_rejects_ambiguous_updates`](../tests/unit/test_parcel_process.py) |
| FR-011 — Quand un imprévu est reçu, le système le qualifie (type, gravité, zone) et identifie les… | MUST | AC-009 | AC-009 : [`test_ac009_validated_replanning_gives_each_recipient_a_new_date_and_a_full_trace`](../tests/acceptance/test_notifications.py)<br>direct : [`test_one_request_asks_every_corridor_and_only_concerned_vehicles`](../tests/unit/test_impact.py) |
| FR-012 — Quand un imprévu touche des tournées, le système propose une replanification et ne… | MUST | AC-009, AC-028 | AC-009 : [`test_ac009_validated_replanning_gives_each_recipient_a_new_date_and_a_full_trace`](../tests/acceptance/test_notifications.py)<br>direct : [`test_replan_is_proposed_then_approved_without_cancelling_the_incident`](../tests/unit/test_parcel_process.py), [`test_lea_scenario_replanning_applies_and_notifies_only_the_approved_version`](../tests/unit/test_scenario_lea.py) |
| FR-013 — Le système recalcule la date prévisionnelle des colis touchés et signale ceux qui… | MUST | AC-024 | AC-024 : [`test_ac024_forecast_after_deadline_is_at_risk_with_working_day_gap_and_proposal`](../tests/acceptance/test_contract_rules.py), [`test_ac024_tower_sees_parcel_whose_forecast_exceeds_its_deadline`](../tests/unit/test_parcel_contract.py)<br>direct : [`test_lea_scenario_deadline_and_risk_are_those_of_the_rules_engine`](../tests/unit/test_scenario_lea.py) |
| FR-016 — Quand la date prévisionnelle d'un colis change, le système prévient les parties… | MUST | AC-009, AC-019, AC-028 | AC-009 : [`test_ac009_validated_replanning_gives_each_recipient_a_new_date_and_a_full_trace`](../tests/acceptance/test_notifications.py)<br>AC-019 : [`test_ac019_no_notification_path_even_for_low_risk_real_address`](../tests/acceptance/test_ai_governance.py), [`test_ac019_sender_outside_the_fictitious_domains_never_receives_a_notification`](../tests/acceptance/test_notifications.py)<br>direct : [`test_lea_scenario_messages_are_simulated_fictitious_and_reveal_no_driver`](../tests/unit/test_scenario_lea.py), [`test_lea_scenario_replanning_applies_and_notifies_only_the_approved_version`](../tests/unit/test_scenario_lea.py) |
| FR-024 — Pendant une tournée, le système reçoit la position de chaque camion toutes les 30… | MUST | AC-031 | — |
| FR-025 — Le système affiche à la tour de contrôle une carte en temps réel des camions, des… | MUST | AC-031, AC-034 | — |
| FR-027 — Le système recalcule en continu l'heure d'arrivée estimée de chaque arrêt, et prévient le… | SHOULD | AC-030 | AC-030 : [`test_ac030_eta_receding_more_than_15_minutes_sends_the_new_time`](../tests/acceptance/test_notifications.py) |
| FR-028 — Le système fournit un simulateur de flotte qui fait rouler les camions sur leurs… | MUST | AC-033 | direct : [`test_lea_scenario_replay_detects_a_tampered_position`](../tests/unit/test_scenario_lea.py), [`test_lea_scenario_replayed_tour_is_identical_and_marked_simulated`](../tests/unit/test_scenario_lea.py) |
| FR-029 — Quand la capacité ne permet pas de servir tous les colis, le système les priorise selon… | MUST | AC-028, AC-036 | direct : [`test_at_risk_account_outranks_a_higher_penalty_and_beats_fifo`](../tests/unit/test_fleet_solver.py) |

### Tranche 3 — La promesse

Exigences reliées à un critère automatisé : 1 / 2.

Décisions : DEC-010 (détail en section 4).

| Exigence | Priorité | Critères | Tests automatisés |
|---|---|---|---|
| FR-009 — Quand une tentative échoue, le système propose au destinataire une nouvelle date ou un… | SHOULD | AC-023 | AC-023 : [`test_ac023_absent_attempt_gives_at_least_two_options_and_the_choice_is_traced`](../tests/acceptance/test_notifications.py) |
| FR-014 — Le système fournit une page de suivi par numéro de suivi : état, dernier événement… | MUST | AC-010 | — |

### Tranche 4 — Les réclamations

Exigences reliées à un critère automatisé : 3 / 4.

Décisions : DEC-002, DEC-006, DEC-007, DEC-012 (détail en section 4).

| Exigence | Priorité | Critères | Tests automatisés |
|---|---|---|---|
| FR-017 — Quand un message client arrive, le système le classe (motif, urgence) et le rattache au… | MUST | AC-011, AC-035 | — |
| FR-018 — Le système prépare une réponse fondée uniquement sur les faits du dossier, et la soumet à… | MUST | AC-012, AC-035 | AC-012 : [`test_ac012_refund_promise_is_not_authorized_for_sending`](../tests/acceptance/test_ai_governance.py), [`test_support_uses_trusted_dossier_real_guard_and_both_audits`](../tests/acceptance/test_http_governance.py), [`test_refund_promise_at_blocking_threshold_is_not_sendable`](../tests/unit/test_agents.py), [`test_guard_blocks_any_risk_at_inclusive_boundary`](../tests/unit/test_decisions.py)<br>direct : [`test_lea_scenario_refund_promise_reply_is_blocked_by_the_guard`](../tests/unit/test_scenario_lea.py) |
| FR-019 — Si une réclamation contredit le dossier de preuve, le système signale l'incohérence à un… | MUST | AC-013 | AC-013 : [`test_ac013_cancelled_before_pickup_damage_claim_goes_to_human_without_accusation`](../tests/acceptance/test_ai_governance.py), [`test_claim_dossier_inconsistency_requires_human_even_with_permissive_guard`](../tests/unit/test_agents.py) |
| FR-020 — Le système calcule l'indemnité de retard selon le barème et la soumet à validation… | SHOULD | AC-014, AC-015, AC-016, AC-017, AC-018 | AC-014 : [`test_ac014_c2c_late_parcel_priced_12_eur_gives_3_eur`](../tests/acceptance/test_contract_rules.py)<br>AC-015 : [`test_ac015_key_account_with_more_than_1000_parcels_gets_100_percent`](../tests/acceptance/test_contract_rules.py)<br>AC-016 : [`test_ac016_business_to_individual_gets_50_percent`](../tests/acceptance/test_contract_rules.py)<br>AC-017 : [`test_ac017_presented_before_deadline_with_absent_recipient_is_met_and_not_due`](../tests/acceptance/test_contract_rules.py)<br>AC-018 : [`test_ac018_claim_31_days_after_delivery_is_out_of_window_for_a_human`](../tests/acceptance/test_contract_rules.py) |

### Tranche 5 — Si le temps le permet

Exigences reliées à un critère automatisé : 2 / 5.

Décisions : DEC-014 (détail en section 4).

| Exigence | Priorité | Critères | Tests automatisés |
|---|---|---|---|
| FR-002 — Quand un colis est pris en charge, le système enregistre ses dimensions mesurées et… | SHOULD | AC-021 | AC-021 : [`test_ac021_measured_dimensions_prevail_and_requalify_as_big`](../tests/acceptance/test_contract_rules.py) |
| FR-015 — Le système fournit une API partenaires qui ne renvoie que les colis et les informations… | SHOULD | AC-025 | — |
| FR-021 — Pour une perte ou une avarie, le système constitue un dossier (événements, preuves… | COULD | AC-026 | — |
| FR-023 — Le système fournit un tableau de bord du respect du SLA par catégorie (engagement… | SHOULD | AC-027 | AC-027 : [`test_ac027_monthly_compliance_per_category_against_95_percent_and_indemnities`](../tests/acceptance/test_contract_rules.py) |
| FR-026 [Second temps] — Quand l'arrêt d'un destinataire fait partie des 5 prochains de la tournée, la page de… | COULD | AC-028, AC-029, AC-032 | — |

### Hors tranche

Exigences absentes du découpage en tranches.

| Exigence | Priorité | Critères | Tests automatisés |
|---|---|---|---|
| FR-004 — Tant qu'un colis reste enregistré sans prise en charge au-delà de 24 heures, le système… | MUST | AC-006 | AC-006 : [`test_ac006_parcel_registered_over_24h_without_pickup_is_alerted`](../tests/acceptance/test_contract_rules.py), [`test_ac006_tower_sees_parcel_registered_over_24h_without_pickup`](../tests/unit/test_parcel_contract.py)<br>direct : [`test_parcel_left_on_the_truck_after_its_tour_until_an_attempt_is_recorded`](../tests/unit/test_parcel_custody.py), [`test_reading_custody_alerts_never_declares_a_loss_and_stays_with_tower_roles`](../tests/unit/test_parcel_custody.py), [`test_silent_parcel_at_the_depot_is_flagged_and_its_next_event_clears_it`](../tests/unit/test_parcel_custody.py), [`test_tower_sees_an_unconfirmed_handover_until_the_truck_confirms_it`](../tests/unit/test_parcel_custody.py), [`test_open_handover_alerts_strictly_after_the_acknowledgement_window`](../tests/unit/test_rules_custody.py), [`test_parcel_left_on_a_truck_after_the_grace_period_of_its_finished_tour`](../tests/unit/test_rules_custody.py), [`test_silent_transit_alerts_strictly_after_its_threshold`](../tests/unit/test_rules_custody.py) |

## 3. Critères d'acceptation

22 critère(s) automatisé(s) sur 36.

| Critère | Thème | Marqueurs | Couvre | Tests reliés (source du lien) |
|---|---|---|---|---|
| AC-001 | Date limite contractuelle | — | FR-003 | [`test_ac001_small_parcel_150km_due_wednesday`](../tests/acceptance/test_contract_rules.py) (nom)<br>[`test_ac001_deadline_is_computed_at_pickup_and_stored_end_of_paris_day_in_utc`](../tests/unit/test_parcel_contract.py) (nom) |
| AC-002 | Date limite contractuelle | — | FR-001, FR-003 | [`test_ac002_after_1700_on_friday_deemed_monday_and_due_thursday`](../tests/acceptance/test_contract_rules.py) (nom)<br>[`test_ac002_pickup_after_1700_is_deemed_next_working_day_through_the_wiring`](../tests/unit/test_parcel_contract.py) (nom) |
| AC-003 | Date limite contractuelle | — | FR-003 | [`test_ac003_christmas_and_weekend_are_not_working_days`](../tests/acceptance/test_contract_rules.py) (nom) |
| AC-004 | Date limite contractuelle | hypothèse | FR-001, FR-003 | [`test_ac004_handover_at_exactly_1700_is_dated_the_same_day`](../tests/acceptance/test_contract_rules.py) (nom)<br>[`test_ac004_pickup_at_exactly_1700_stays_on_the_same_day`](../tests/unit/test_parcel_contract.py) (nom) |
| AC-005 | Date limite contractuelle | — | FR-003 | [`test_ac005_big_parcel_due_6_january_2027`](../tests/acceptance/test_contract_rules.py) (nom)<br>[`test_ac005_big_parcel_from_tours_to_lyon_gets_15_working_days`](../tests/unit/test_parcel_contract.py) (nom) |
| AC-006 | Surveillance du dépôt et des événements | — | FR-004 | [`test_ac006_parcel_registered_over_24h_without_pickup_is_alerted`](../tests/acceptance/test_contract_rules.py) (nom)<br>[`test_ac006_tower_sees_parcel_registered_over_24h_without_pickup`](../tests/unit/test_parcel_contract.py) (nom) |
| AC-007 | Surveillance du dépôt et des événements | — | FR-005, FR-010 | [`test_incident_ingestion_is_idempotent_and_rejects_ambiguous_updates`](../tests/unit/test_parcel_process.py) (cartographie) |
| AC-008 | Tentatives et preuves | — | FR-007, FR-008 | — |
| AC-009 | Imprévus | — | FR-011, FR-012, FR-016, FR-022 | [`test_ac009_validated_replanning_gives_each_recipient_a_new_date_and_a_full_trace`](../tests/acceptance/test_notifications.py) (nom) |
| AC-010 | Suivi | — | FR-014 | — |
| AC-011 | Réclamations | — | FR-017 | — |
| AC-012 | Réclamations | — | FR-018 | [`test_ac012_refund_promise_is_not_authorized_for_sending`](../tests/acceptance/test_ai_governance.py) (nom)<br>[`test_support_uses_trusted_dossier_real_guard_and_both_audits`](../tests/acceptance/test_http_governance.py) (cartographie)<br>[`test_refund_promise_at_blocking_threshold_is_not_sendable`](../tests/unit/test_agents.py) (cartographie)<br>[`test_guard_blocks_any_risk_at_inclusive_boundary`](../tests/unit/test_decisions.py) (cartographie) |
| AC-013 | Réclamations | — | FR-019 | [`test_ac013_cancelled_before_pickup_damage_claim_goes_to_human_without_accusation`](../tests/acceptance/test_ai_governance.py) (nom)<br>[`test_claim_dossier_inconsistency_requires_human_even_with_permissive_guard`](../tests/unit/test_agents.py) (cartographie) |
| AC-014 | Indemnités | hypothèse | FR-020 | [`test_ac014_c2c_late_parcel_priced_12_eur_gives_3_eur`](../tests/acceptance/test_contract_rules.py) (nom) |
| AC-015 | Indemnités | — | FR-020 | [`test_ac015_key_account_with_more_than_1000_parcels_gets_100_percent`](../tests/acceptance/test_contract_rules.py) (nom) |
| AC-016 | Indemnités | hypothèse | FR-020 | [`test_ac016_business_to_individual_gets_50_percent`](../tests/acceptance/test_contract_rules.py) (nom) |
| AC-017 | Indemnités | — | FR-020 | [`test_ac017_presented_before_deadline_with_absent_recipient_is_met_and_not_due`](../tests/acceptance/test_contract_rules.py) (nom) |
| AC-018 | Indemnités | — | FR-020 | [`test_ac018_claim_31_days_after_delivery_is_out_of_window_for_a_human`](../tests/acceptance/test_contract_rules.py) (nom) |
| AC-019 | Conformité et non-régression | — | FR-016, NFR-006 | [`test_ac019_no_notification_path_even_for_low_risk_real_address`](../tests/acceptance/test_ai_governance.py) (nom)<br>[`test_ac019_sender_outside_the_fictitious_domains_never_receives_a_notification`](../tests/acceptance/test_notifications.py) (nom) |
| AC-020 | Conformité et non-régression | — | NFR-010 | — |
| AC-021 | Critères ajoutés le 15/12 (validés par l'équipe) | — | FR-002 | [`test_ac021_measured_dimensions_prevail_and_requalify_as_big`](../tests/acceptance/test_contract_rules.py) (nom) |
| AC-022 | Critères ajoutés le 15/12 (validés par l'équipe) | — | FR-006 | [`test_ac022_no_tour_exceeds_capacity_and_unfit_parcel_is_reported`](../tests/unit/test_fleet_solver.py) (nom, docstring) |
| AC-023 | Critères ajoutés le 15/12 (validés par l'équipe) | — | FR-009 | [`test_ac023_absent_attempt_gives_at_least_two_options_and_the_choice_is_traced`](../tests/acceptance/test_notifications.py) (nom) |
| AC-024 | Critères ajoutés le 15/12 (validés par l'équipe) | — | FR-013 | [`test_ac024_forecast_after_deadline_is_at_risk_with_working_day_gap_and_proposal`](../tests/acceptance/test_contract_rules.py) (nom)<br>[`test_ac024_tower_sees_parcel_whose_forecast_exceeds_its_deadline`](../tests/unit/test_parcel_contract.py) (nom) |
| AC-025 | Critères ajoutés le 15/12 (validés par l'équipe) | — | FR-015 | — |
| AC-026 | Critères ajoutés le 15/12 (validés par l'équipe) | — | FR-021 | — |
| AC-027 | Critères ajoutés le 15/12 (validés par l'équipe) | — | FR-023 | [`test_ac027_monthly_compliance_per_category_against_95_percent_and_indemnities`](../tests/acceptance/test_contract_rules.py) (nom) |
| AC-028 | Critères ajoutés le 15/12 (validés par l'équipe) | — | FR-001, FR-003, FR-006, FR-012, FR-016, FR-022, FR-026, FR-029 | — |
| AC-029 | Suivi en temps réel | second temps | FR-026 | — |
| AC-030 | Suivi en temps réel | — | FR-027 | [`test_ac030_eta_receding_more_than_15_minutes_sends_the_new_time`](../tests/acceptance/test_notifications.py) (nom) |
| AC-031 | Suivi en temps réel | — | FR-024, FR-025 | — |
| AC-032 | Suivi en temps réel | second temps | FR-026, NFR-007 | — |
| AC-033 | Suivi en temps réel | — | FR-028 | — |
| AC-034 | Suivi en temps réel | — | FR-025, NFR-007 | — |
| AC-035 | Suivi en temps réel | — | FR-017, FR-018 | — |
| AC-036 | Arbitrage par la valeur (ajouté le 16/12) | — | FR-029 | — |

### Liens déclarés dans la cartographie

Entrées de [`tests/traceability-map.json`](../tests/traceability-map.json) et leur justification.

| Test | Identifiants | Justification |
|---|---|---|
| [`test_support_uses_trusted_dossier_real_guard_and_both_audits`](../tests/acceptance/test_http_governance.py) | AC-012 | De bout en bout (HTTP, agent, garde réelle, audit) : quand le modèle de décision simulé évalue refund_promise à 0,95, la réponse est bloquée, non envoyable et part en revue humaine. |
| [`test_claim_dossier_inconsistency_requires_human_even_with_permissive_guard`](../tests/unit/test_agents.py) | AC-013 | Une réclamation « Colis endommagé » sur un dossier annulé avant prise en charge n'obtient aucune réponse envoyable : revue humaine du dossier exigée, sans mention de fraude, même si la garde laisse passer. |
| [`test_refund_promise_at_blocking_threshold_is_not_sendable`](../tests/unit/test_agents.py) | AC-012 | Le brouillon « Nous vous rembourserons. », évalué à 0,30 par la garde, n'est pas envoyable (sendable_text vide) et exige une revue humaine. |
| [`test_tour_always_requires_human_and_uses_only_supplied_optimizer_proposal`](../tests/unit/test_agents.py) | DEC-005 | L'agent de la tour de contrôle explique uniquement la proposition fournie par l'optimiseur, et la replanification exige toujours une validation humaine (mandatory_human_replan_approval). |
| [`test_configured_thresholds_apply_without_changing_code`](../tests/unit/test_decisions.py) | NFR-009 | Des seuils modifiés dans une politique versionnée (test.v2) s'appliquent au routage et à la garde sans changer le code. |
| [`test_guard_blocks_any_risk_at_inclusive_boundary`](../tests/unit/test_decisions.py) | AC-012 | Paramétré notamment sur refund_promise : dès une probabilité de 0,30 (seuil de la garde DEC-007), le brouillon est bloqué, non autorisé à l'envoi et part en revue humaine ; à 0,299999, il passe. |
| [`test_incident_uses_distribution_not_uncalibrated_confidence`](../tests/unit/test_decisions.py) | DEC-004 | « Route fermée à Lyon » est rattachée à la zone LYO, et le routage suit les seuils de DEC-004 : automatique dès 0,85, validation humaine de 0,60 à 0,85, décision humaine sous 0,60. |
| [`test_at_risk_account_outranks_a_higher_penalty_and_beats_fifo`](../tests/unit/test_fleet_solver.py) | FR-029, DEC-015 | Sur un cas synthétique, le colis d'un compte signalé à risque passe avant un colis plus ancien à pénalité plus forte ; la valeur en jeu vaut pénalité + (chiffre d'affaires + 500 €) × 0,10, et le plan expose la valeur protégée, la référence FIFO et le gain. Les chiffres de la vague du 17/12 d'AC-036 ne sont pas vérifiés. |
| [`test_optimizer_proposal_is_explained_not_applied`](../tests/unit/test_http.py) | DEC-005 | Par l'API, une proposition de l'optimiseur est expliquée sans être appliquée (execution_authorized faux), même si elle réclame une application immédiate. |
| [`test_noul_confidence_is_max_p_with_inclusive_policy_thresholds`](../tests/unit/test_impact.py) | DEC-004 | Matrice d'impact : chaque corridor est routé avec les seuils de DEC-004 sur la confiance max(p, 1 − p) du noul (0,85 automatique, 0,60 à 0,85 validation humaine, sous 0,60 décision humaine). |
| [`test_one_request_asks_every_corridor_and_only_concerned_vehicles`](../tests/unit/test_impact.py) | FR-011 | Un imprévu en texte libre est qualifié (type, gravité, durée) et chaque corridor et véhicule concerné est évalué dans une seule requête Decision-1.1 ; les tournées et colis touchés restent à relier par le solveur. |
| [`test_command_replay_conflict_old_version_and_old_event`](../tests/unit/test_parcel_process.py) | FR-005 | Une commande rejouée avec le même event_id est reconnue comme doublon : l'événement n'est enregistré qu'une fois (un ParcelEvent, un message Outbox). |
| [`test_incident_ingestion_is_idempotent_and_rejects_ambiguous_updates`](../tests/unit/test_parcel_process.py) | AC-007 | Le même imprévu, reçu deux fois dans un lot puis une troisième fois, n'est enregistré qu'une seule fois (une seule ligne Incident) ; une version modifiée du même identifiant est refusée. |
| [`test_replan_is_proposed_then_approved_without_cancelling_the_incident`](../tests/unit/test_parcel_process.py) | FR-012 | La replanification proposée ne modifie pas la tournée (version inchangée) ; le support ne peut pas l'approuver (403), seul le profil tour de contrôle l'approuve. Les notifications d'AC-009 ne sont pas vérifiées. |
| [`test_s1_custody_then_delivery_requires_distinct_receipt_and_private_proof`](../tests/unit/test_parcel_process.py) | FR-008 | Une remise « livré » sans preuve est refusée (422), puis acceptée avec la photo enregistrée par le chauffeur ; le cas « absent » d'AC-008 reste à tester. |
| [`test_lea_scenario_deadline_and_risk_are_those_of_the_rules_engine`](../tests/unit/test_scenario_lea.py) | FR-003, FR-013 | Répétition C2C de Léa : la date limite (06/01/2027) et le risque de dépassement viennent de r4t_rules, et un colis touché apparaît « à risque » avec son écart et la décision proposée. |
| [`test_lea_scenario_every_step_has_a_proof_and_a_journaled_decision`](../tests/unit/test_scenario_lea.py) | FR-022 | Répétition C2C de Léa : chaque étape porte une preuve scellée et chaque décision son décideur, sa version, sa confiance, son seuil et sa validation humaine ; le dossier est complet. Ce n'est pas AC-028 (colis 360 de Zara). |
| [`test_lea_scenario_incident_received_twice_is_ingested_once`](../tests/unit/test_scenario_lea.py) | FR-005 | Répétition C2C de Léa : un imprévu reçu deux fois n'est enregistré qu'une fois, et une version modifiée du même identifiant est refusée. |
| [`test_lea_scenario_messages_are_simulated_fictitious_and_reveal_no_driver`](../tests/unit/test_scenario_lea.py) | FR-016, NFR-006 | Répétition C2C de Léa : les messages partent par le canal simulé vers une adresse @example.invalid, sans révéler le chauffeur ni le camion ; une adresse hors liste autorisée est bloquée. |
| [`test_lea_scenario_refund_promise_reply_is_blocked_by_the_guard`](../tests/unit/test_scenario_lea.py) | FR-018 | Répétition C2C de Léa : la réponse qui promet un remboursement est bloquée par la garde DEC-007 et part en revue humaine ; aucun message envoyé ne parle de remboursement. |
| [`test_lea_scenario_replanning_applies_and_notifies_only_the_approved_version`](../tests/unit/test_scenario_lea.py) | FR-012, FR-016 | Répétition C2C de Léa : seule la replanification approuvée (version 2) est appliquée, et le destinataire n'est prévenu qu'après cette approbation. |
| [`test_lea_scenario_replay_detects_a_tampered_position`](../tests/unit/test_scenario_lea.py) | FR-028 | Répétition C2C de Léa : une position modifiée dans le dossier fait échouer le rejeu (« NON identique »). |
| [`test_lea_scenario_replayed_tour_is_identical_and_marked_simulated`](../tests/unit/test_scenario_lea.py) | FR-028 | Répétition C2C de Léa, hors démonstrateur : chaque position est marquée simulée, sans chauffeur, et la tournée rejouée depuis la trace est identique. Le fil d'or d'AC-028 porte désormais sur le colis 360 de Zara. |
| [`test_lea_scenario_tour_respects_the_truck_capacity_and_flags_the_oversized_parcel`](../tests/unit/test_scenario_lea.py) | FR-006 | Répétition C2C de Léa : la tournée respecte 1 040 kg et 3,65 m³, chaque colis n'y figure qu'une fois, le colis hors gabarit est signalé, et le superviseur valide. |

## 4. Décisions métier et exigences non fonctionnelles

### Décisions : DEC → FR → AC

Une décision est reliée aux critères des exigences qui la citent (colonne « Décisions » des exigences) et aux critères qui la mentionnent.

| Décision | Exigences | Critères | Critères automatisés |
|---|---|---|---|
| DEC-001 — Date limite contractuelle d'un colis | FR-001, FR-002, FR-003, FR-013, FR-023 | AC-001, AC-002, AC-003, AC-004, AC-005, AC-021, AC-024, AC-027, AC-028 | AC-001, AC-002, AC-003, AC-004, AC-005, AC-021, AC-024, AC-027<br>direct : [`test_first_receipt_journals_dec001_without_inventing_a_deadline`](../tests/unit/test_parcel_contract.py) |
| DEC-002 — Montant de l'indemnité de retard | FR-020, FR-023 | AC-014, AC-015, AC-016, AC-017, AC-018, AC-027 | AC-014, AC-015, AC-016, AC-017, AC-018, AC-027 |
| DEC-003 — Plan de tournée | FR-006 | AC-022, AC-028 | AC-022 |
| DEC-004 — Qualification d'un imprévu (type, gravité, zone) | FR-010, FR-011, FR-025 | AC-007, AC-009, AC-031, AC-034 | AC-007, AC-009<br>direct : [`test_incident_uses_distribution_not_uncalibrated_confidence`](../tests/unit/test_decisions.py), [`test_noul_confidence_is_max_p_with_inclusive_policy_thresholds`](../tests/unit/test_impact.py) |
| DEC-005 — Replanification après un imprévu | FR-012 | AC-009, AC-028 | AC-009<br>direct : [`test_tour_always_requires_human_and_uses_only_supplied_optimizer_proposal`](../tests/unit/test_agents.py), [`test_optimizer_proposal_is_explained_not_applied`](../tests/unit/test_http.py) |
| DEC-006 — Tri d'un message client (motif, urgence, menace d'escalade) | FR-017 | AC-011, AC-035 | — |
| DEC-007 — Garde avant l'envoi d'une réponse | FR-018 | AC-012, AC-035 | AC-012 |
| DEC-008 — Exclusion du SLA applicable (absence, refus, adresse, douane, force majeure) | FR-007, FR-020 | AC-008, AC-014, AC-015, AC-016, AC-017, AC-018 | AC-014, AC-015, AC-016, AC-017, AC-018 |
| DEC-009 — Cohérence d'une preuve de passage (photo exploitable, position compatible avec l'adresse) | FR-008 | AC-008 | — |
| DEC-010 — Proposition au destinataire après un échec | FR-009 | AC-023 | AC-023 |
| DEC-011 — Qui prévenir, et quand | FR-016, FR-027 | AC-009, AC-019, AC-028, AC-030 | AC-009, AC-019, AC-030 |
| DEC-012 — Rapprochement d'une réclamation et du dossier de preuve | FR-019, FR-021 | AC-013, AC-026 | AC-013 |
| DEC-013 — Heure d'arrivée estimée à un arrêt | FR-026, FR-027 | AC-028, AC-029, AC-030, AC-032 | AC-030 |
| DEC-014 [Second temps] — Montrer ou non la position du camion au destinataire | FR-026 | AC-028, AC-029, AC-032 | — |
| DEC-015 — Arbitrage par la valeur en jeu : quels colis servir d'abord quand la capacité ne permet pas de tout servir | FR-029 | AC-028, AC-036 | direct : [`test_at_risk_account_outranks_a_higher_penalty_and_beats_fifo`](../tests/unit/test_fleet_solver.py) |

FR-022 : « Toutes » les décisions ; ce lien générique n'est pas compté.

### Exigences non fonctionnelles

| Exigence | Catégorie | Critères | Critères automatisés |
|---|---|---|---|
| NFR-001 — La page de suivi s'affiche en moins de 2 secondes. | Performance | — | — |
| NFR-002 — Une décision prise par Microsoft-Decision-1.1 ajoute moins de 300 ms au traitement… | Performance | — | — |
| NFR-003 — Après une interruption, l'ingestion des imprévus reprend sans perte ni doublon. L'API ne… | Fiabilité | — | — |
| NFR-004 — Les utilisateurs internes s'authentifient avec Microsoft Entra ID. | Sécurité | — | — |
| NFR-005 — Chaque partenaire n'accède qu'aux colis qui le concernent. | Sécurité | — | — |
| NFR-006 — Le système n'utilise aucune donnée réelle et n'envoie aucune notification vers une… | Confidentialité | AC-019 | AC-019<br>direct : [`test_lea_scenario_messages_are_simulated_fictitious_and_reveal_no_driver`](../tests/unit/test_scenario_lea.py) |
| NFR-007 — La géolocalisation des camions ne sert qu'à l'heure d'arrivée estimée, à la… | Confidentialité | AC-032, AC-034 | — |
| NFR-008 — Chaque décision est journalisée : données d'entrée, décideur, version de la règle ou du… | Observabilité | — | — |
| NFR-009 — Les règles (SLA, barème, calendrier, seuils) sont versionnées et modifiables sans… | Maintenabilité | — | direct : [`test_configured_thresholds_apply_without_changing_code`](../tests/unit/test_decisions.py) |
| NFR-010 — Les applications existantes (CreationColis, SupportColis) continuent de fonctionner… | Compatibilité et interopérabilité | AC-020 | — |
| NFR-011 — Les événements suivent un modèle inspiré de GS1 EPCIS 2.0 : quoi, quand, où, pourquoi… | Compatibilité et interopérabilité | — | — |
| NFR-012 — La page de suivi respecte le niveau WCAG 2.2 AA. | Accessibilité | — | — |
| NFR-013 — Aucun modèle n'est seul décideur d'une décision lourde de conséquences, comme refuser une… | IA responsable | — | — |
| NFR-014 — La position affichée d'un camion date de moins de 30 secondes ; sans position depuis plus… | Performance | — | — |
| NFR-015 [à décider] — Les positions détaillées des camions ne sont conservées que jusqu'à la fin de la tournée… | Confidentialité | — | — |

## 5. Cohérence de la spécification

Contrôles automatiques : les écarts sont à corriger dans la spécification, que l'outil ne modifie jamais.

| Contrôle | Résultat |
|---|---|
| « Couvre » d'un critère absent de la matrice | aucun écart |
| Lien de la matrice absent du « Couvre » du critère | aucun écart |
| Exigences FR sans critère d'acceptation | aucun écart |
| Décisions DEC sans critère d'acceptation (FAB-002) | aucun écart |
| Critères sans liste « Couvre » | aucun écart |
| Identifiants cités mais non définis | aucun écart |
| Exigences FR absentes du découpage en tranches | ⚠️ FR-004 (MUST) |
| Décisions DEC absentes du découpage en tranches | ⚠️ DEC-008, DEC-009 |
| Exigences FR sans objectif | aucun écart |
| Critère non différé couvrant une exigence « [Second temps] » | ⚠️ AC-028 → FR-026 |
| Couverture annoncée sous la matrice (29 exigences sur 29) | aucun écart |
| Version du front matter et du texte (0.3.1) | aucun écart |
| Identifiants définis plusieurs fois | aucun écart |

## 6. Tests orphelins

Aucun test ne cite d'identifiant inconnu, et chaque entrée de la cartographie désigne un test existant.
