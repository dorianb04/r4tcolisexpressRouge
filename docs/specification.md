---
prd_id: "PRD-R4T-001"
title: "Box Radar — Tour de contrôle des décisions"
status: "draft"
version: "0.3.1"
owners: ["Équipe Box Radar Rouge (noms à compléter)"]
reviewers: ["Coachs du hackathon (à confirmer)"]
created_date: "2026-12-15"
last_updated: "2026-12-16"
product_goal_ids: ["GOAL-001", "GOAL-002", "GOAL-003", "GOAL-004", "GOAL-005", "GOAL-006", "GOAL-007", "GOAL-008"]
product_goal_smart_status: "deferred"
fr_to_ac_coverage_threshold_pct: 80.0
fr_to_goal_coverage_threshold_pct: 100.0
diagram_format: "mermaid"
lineage:
  supersedes: []
  superseded_by: []
source_brd_id: null
requirement_id_prefixes:
  fr: "FR"
  ac: "AC"
  nfr: "NFR"
  con: "CON"
  goal: "GOAL"
  dec: "DEC"
  fab: "FAB"
  dd: "DD"
license: "CC-BY 4.0 (Microsoft HVE-Core)"
---

# Box Radar — Tour de contrôle des décisions

> **PRD-R4T-001** | Statut : brouillon, version de référence | Version : 0.3.1 | Mise à jour : 16/12/2026 (amendement : AC-028, DEC-015, FR-029, AC-036, DD-016)

> [!IMPORTANT]
> **Squelette rédigé avec l'aide d'un agent**, à partir des décisions de l'équipe consignées dans le journal (`.copilot-tracking/dt/hackathon-colisexpress-rouge/method-01-scope/journal-decisions.md`). Le règlement demande que l'équipe rédige ses spécifications : chaque section doit être relue, complétée et validée par un membre nommé (voir « Validation »).
>
> **Légende :** **[à compléter]** une donnée manque · **[à décider]** un choix reste ouvert · **[hypothèse]** hypothèse de travail validée le 15/12, à confirmer auprès des coachs.

## Résumé

Box Radar aborde les 72 heures les plus chargées de l'année. Aujourd'hui, l'entreprise ne voit pas ce qui se passe sur le terrain, ne peut rien prouver et décide tout à la main, trop tard. Le 14 décembre, 46 clients lui ont écrit, mais leurs messages sont arrivés d'une adresse « ne pas répondre » : un simple « répondre » ne les atteint pas. Pour traiter chaque cas, le support recoupe à la main le SLA, les conditions d'indemnisation et le système colis.

Nous proposons une **tour de contrôle des décisions**, en trois volets :

1. **Voir et prouver.** Compléter l'exécution (enlèvement, tournées, tentatives, preuves de livraison) pour que chaque colis dispose d'un dossier de preuve, et que la tour de contrôle sache à chaque instant où il se trouve, comme Uber pour ses courses.
2. **Décider.** Rendre chaque décision opérationnelle explicite, versionnée et testée. Selon le cas, elle est prise par une règle, un optimiseur, un modèle de décision, un agent ou un humain, avec un seuil de confiance et une solution de repli.
3. **Informer.** Donner à chaque partie prenante l'accès à la partie du dossier qui la concerne, pour qu'elle n'ait plus besoin d'écrire au support.

Nous construisons la solution de la même façon : des agents de développement pilotés par cette spécification, des critères d'acceptation exécutables et un journal des décisions. Un imprévu, qu'il touche le métier ou la spécification, suit le même chemin.

**Indicateur principal :** 100 % des 46 réclamations du 14/12 obtiennent en moins d'une minute soit une réponse fondée sur les faits, soit une transmission à un humain avec un dossier complet ; au moins 30 % sont traitées sans intervention humaine ; aucune promesse n'est faite sans autorisation. On le mesure en rejouant ces réclamations dans le système.
**Horizon :** la démonstration finale du hackathon.

---

## Contexte

### Le problème du client (brief)

- Trop de retards, des tournées non optimisées, des frais logistiques supplémentaires, et des frais de transport à rembourser.
- Des informations dispersées entre plusieurs outils, qui retardent les décisions.
- Aucune vision partagée, en temps réel, entre les opérations, le support et les chauffeurs.
- Des échanges surtout par mail et par téléphone ; le support agrège à la main le SLA, la politique de remboursement et le système colis.

### Ce que montrent les données (base au 14/12/2026)

- 4 302 colis et 14 776 événements ; 6 entrepôts ; 22 camionnettes Renault Master.
- 472 colis pas encore pris en charge, dont 276 depuis plus de 24 heures, alors qu'un enlèvement normal prend 24 heures au plus (jusqu'à 17 jours d'attente) ; 283 colis perdus (6,6 %).
- Aucune tournée, aucun chauffeur, aucune tentative et aucune preuve de livraison enregistrés : les tables existent, mais elles sont vides.
- Les motifs d'échec (absent, refus, accès impossible) n'existent qu'en commentaire libre.
- 74 % des colis sont des gros colis au sens du SLA, avec un délai de 15 jours ouvrés.
- Les 46 réclamations du 14/12 contredisent souvent la base, et rien ne permet de trancher.

### Les règles du client

- **Le SLA** (site du client, version 1.0) promet une présentation du colis en 2, 3, 12 ou 15 jours ouvrés selon sa taille et la distance. Box Radar s'engage à tenir ces délais pour au moins 95 % des colis de chaque catégorie, chaque mois.
- **Le barème d'indemnisation** (version 1.1) rembourse de 25 à 100 % du prix du transport en cas de retard, selon le profil du client.
- **Aucun des deux ne peut être appliqué aujourd'hui :** la base ne contient ni le prix du transport, ni le scan d'enlèvement, ni la date de première présentation, ni le profil du client.

### Ce que fait l'état de l'art

Les leaders s'appuient sur une chaîne de garde fondée sur les événements. Ils rendent les écarts visibles tôt, gardent des tournées faisables et révisables, relient la promesse client à l'exécution réelle, et confient chaque décision à l'outil adapté à son risque. Leur autonomie agentique reste en revanche peu démontrée : beaucoup d'annonces, peu de résultats mesurés. Afficher clairement le niveau d'autonomie de chaque décision nous distingue.

### Vision

**Box Radar devient une entreprise qui décide vite et juste.** Comme Uber pour ses courses, la tour de contrôle sait à chaque instant où se trouvent chaque camion et chaque colis, et décide en conséquence. Les clients, eux, reçoivent une information fiable sans avoir à la demander.

### Questions « Comment pourrions-nous… »

- … donner à chaque client une date fiable avant qu'il ne la demande ?
- … prouver chaque passage, pour que ni le client ni le chauffeur ne soient lésés ?
- … absorber un imprévu en quelques minutes plutôt qu'en plusieurs jours d'échanges de mails ?
- … appliquer le SLA et le barème d'indemnisation sans recoupement manuel ?
- … tenir une promesse crédible quand le contrat (15 jours ouvrés) et l'attente du client (Noël) ne coïncident pas ?

---

## Récit de la démonstration

**Principe : le récit est notre test de bout en bout.** Chaque scène s'appuie sur des critères d'acceptation, et rien n'est saisi ni simulé à la main pendant la démonstration.

**Storyboard complet :** `docs/recit-demonstration.md` (validé le 15/12/2026).

**Fil rouge (brouillon de l'équipe) :** problématique, solution, implémentation via Copilot, avec une accroche au début et l'impact à la fin.

**Héroïne :** « le colis de Léa ». Jeanne, à Tours, envoie à sa petite-fille Léa, à Lyon, son cadeau de Noël dans un gros colis. Le contrat ne garantit qu'une livraison début janvier ; Léa attend le 24 décembre.

**Motif visuel :** la ligne de vie du colis, montrée trois fois : grise et pleine de questions, puis prouvée à chaque étape, puis annotée par les agents qui l'ont construite.

**Déroulé en 5 minutes :**

| Temps | Acte | Ce que le jury voit | Critère visé |
|---|---|---|---|
| 0:00 – 0:30 | **Accroche** | « Le 14 décembre, 46 clients ont écrit à Box Radar. Personne ne pouvait simplement leur répondre. » Puis le colis de Léa. | Repenser avec l'IA |
| 0:30 – 1:30 | **1. Problématique** | L'écart entre le contrat et la promesse ; 276 colis qui attendent leur enlèvement depuis plus de 24 heures ; aucune preuve de passage ; les trois questions du client qui mènent toutes au support. | Qualité de la définition, valeur créée |
| 1:30 – 3:30 | **2. Solution** | Le moment « Uber » : sur la carte de la tour de contrôle, tous les camions roulent en direct. Le blizzard apparaît, les tournées touchées passent à l'orange, la replanification redessine les itinéraires et les heures d'arrivée se recalculent ; le superviseur valide. La famille de Léa reçoit une nouvelle date et choisit un point relais. L'IA sait aussi dire non : réponse bloquée, réclamation incohérente transmise à un humain. | Repenser avec l'IA, contrôle et gouvernance |
| 3:30 – 4:30 | **3. Implémentation via Copilot** | La spécification, les agents, les tests et le journal ; l'imprévu rejoué comme un changement de spécification. | Maîtrise de la génération, qualité de la définition |
| 4:30 – 5:00 | **Impact** | Les chiffres mesurés, la perspective, puis la phrase de clôture. | Valeur créée |

**Phrase de clôture :** « Le cadeau de Léa est arrivé, et personne n'a eu besoin d'appeler. Nous n'avons pas écrit une ligne de code : nous avons écrit des décisions, pour Box Radar et pour nos agents. »

**Perspective :** « Demain, qu'un colis soit trié par un humain ou par un robot, il produira le même événement de preuve : notre tour de contrôle est prête. »

**Les trois messages que le jury doit retenir :**

1. Box Radar voit, prouve et décide, et prévient ses clients avant qu'ils ne demandent.
2. Chaque décision a un décideur et un seuil : l'IA n'agit seule que lorsqu'elle est sûre.
3. Nous avons piloté nos agents comme Box Radar pilote les siens.

**Règles du récit :**

- Le récit n'utilise que des données fictives : le jeu fourni et des colis de démonstration créés avec les procédures existantes.
- Chaque chiffre affiché est calculé par le système.
- Si aucun imprévu n'arrive pendant la démonstration, on rejoue un imprévu reçu plus tôt depuis sa trace, puis on en déclenche un avec notre simulateur, en le disant.

---

## Utilisateurs et personas

| Persona | Ce qu'il doit accomplir | Ce qui bloque aujourd'hui | Réussite attendue |
|---|---|---|---|
| Destinataire (particulier) ; dans le récit : Léa | Savoir quand le colis arrive ; changer de date ou de lieu | Doit écrire au support ; aucune date ferme | Reçoit une date fiable et agit seul |
| Expéditeur entreprise (e-commerçant) | Suivre ses envois ; répondre à ses propres clients ; obtenir les indemnités dues | Informations par mail, recoupement manuel | Consulte la partie du dossier de preuve qui le concerne ; indemnités calculées selon le barème |
| Expéditeur particulier ; dans le récit : Jeanne | Suivre un envoi ponctuel ; être prévenue d'un retard ; être indemnisée si le délai n'est pas tenu | Doit écrire au support pour savoir où en est son colis | Prévenue sans avoir à demander ; indemnisée selon le barème (25 %, versés à la personne qui a payé le transport) |
| Superviseur de dépôt | Planifier les tournées ; voir les colis non enlevés ; gérer les imprévus | Aucune tournée enregistrée, aucune vision en temps réel | Voit les écarts tôt ; valide les replanifications proposées |
| Responsable de la tour de contrôle | Voir en direct tous les camions et tous les colis ; recevoir les imprévus ; valider les replanifications ; arbitrer les exceptions | Aucune vision d'ensemble ; informations dispersées | Voit tout en direct sur une carte ; décide en quelques minutes, à partir de propositions déjà calculées |
| Agent de quai | Scanner les colis à l'entrée et au chargement ; mesurer les colis | Aucun scan enregistré | Chaque geste produit une preuve horodatée |
| Chauffeur | Exécuter sa tournée ; prouver ses passages | Aucun outil ; motifs en texte libre | Enregistre le résultat et la preuve en quelques secondes ; protégé des contestations infondées, sans être surveillé ni évalué par le système |
| Agent du support | Traiter les exceptions | Recoupe trois sources à la main | Ne traite que les litiges, avec un dossier complet |
| Partenaire (sous-traitant, point relais) | Connaître l'état des colis qu'il manipule | Échanges par mail | API et notifications limitées à ses colis |
| Direction et finance | Tenir le SLA (au moins 95 % par catégorie) et maîtriser les indemnités | Aucune mesure | Tableau de bord du SLA et des indemnités |

**Parties prenantes du hackathon (hors produit) :** les coachs, qui injectent les imprévus et répondent aux questions, et le jury, qui applique le barème.

---

## Décisions de conception

Les décisions sont tenues dans le journal de l'équipe. Chaque `DD-###` reprend le numéro de la décision `D-###` correspondante ; les propositions `P-###` n'ont pas encore été tranchées.

| ID | Décision | Statut | Journal |
|---|---|---|---|
| DD-001 | « Repenser avec l'IA » vise le métier du client | Décidé, à confirmer par les coachs | D-001 |
| DD-002 | Le moment clé de la démonstration : un imprévu absorbé en direct | Décidé | D-002 |
| DD-003 | Les couches IQ (Work, Fabric, Foundry) comme ossature | Hypothèse ; Fabric IQ limité sur une capacité F4 | D-003 |
| DD-004 | Des modèles de décision « System One » (Microsoft-Decision-1.1) à côté des LLM | Décidé | D-004 |
| DD-005 | Direction : tour de contrôle des décisions, avec symétrie entre produit et fabrique | Décidé | D-005 |
| DD-006 | Contrat « brownfield » strict | Rejeté, remplacé par DD-009 | D-006 |
| DD-007 | Questions aux coachs avant toute décision irréversible | Décidé | D-007 |
| DD-008 | Confirmation de la direction | Décidé (confirme DD-005) | D-008 |
| DD-009 | Garder la base existante et l'enrichir sans rien casser | Décidé | D-009 |
| DD-010 | Hypothèses de calcul du SLA et des indemnités | Décidé (hypothèses) | D-010 |
| DD-011 | La démonstration suit un récit de bout en bout | Décidé | D-011 |
| DD-012 | Sortie du cadrage et passage à la spécification | Décidé | D-012 |
| DD-013 | Récit validé : héroïne « le colis de Léa », fil rouge en trois temps, robotique ramenée à une phrase de perspective | Décidé | D-013 |
| DD-014 | Cibles, seuils, grille tarifaire fictive et critères d'acceptation AC-021 à AC-028 | Décidé (grille et seuils à confirmer par les coachs) | D-014 |
| DD-015 | Suivi en temps réel, le « Uber du colis » : la tour de contrôle voit chaque camion et chaque colis en direct ; la vue destinataire viendra dans un second temps | Décidé, sous contraintes de vie privée | D-015, D-016 |
| DD-016 | La tour de contrôle devient une application Rayfin (Fabric Apps), reliée nativement à la base SQL Fabric ; pour la tour, elle remplace la connexion par tables SQL | Décidé le 16/12, en cours | À consigner (P1-21) |
| — | WMS et FSM définis par les preuves qu'ils produisent | À décider | P-009 |
| — | Le fil d'or comme colonne vertébrale du démonstrateur | À décider | P-010 |
| — | Aucun entraînement de modèle sur les données synthétiques | À décider | P-011 |
| — | Registre des décisions et dossier de preuve comme objets centraux | À décider (déjà utilisés dans ce brouillon) | P-012 |
| — | Alignement sur l'AI Act, le RGPD et la norme d'IA responsable de Microsoft | Prévu dans un second temps | P-017 |

**DD-016 en détail.** L'application Rayfin (Fabric Apps) lit et écrit la base SQL Fabric par un connecteur `fabric-sqldatabase`, sans service intermédiaire. Les utilisateurs se connectent avec l'identité SSO de Fabric (Microsoft Entra ID), et chaque persona reçoit son rôle (responsable de la tour de contrôle, superviseur de dépôt…). Les paramètres (seuils, grille, poids de rétention) sont lus dans le registre des paramètres Rayfin (NFR-009). Les résultats des moteurs (plans de flotte, arbitrages DEC-015, risques) sont écrits dans des tables additives `r4t_tour_*`, sans modifier les tables existantes (CON-007, NFR-010). Pour la tour, l'application remplace la connexion par tables SQL du démonstrateur (`r4t_login_*`) : l'écart à NFR-004 est clos pour la tour.

---

## Objectifs produit

Les cibles ont été fixées par l'équipe le 15/12 (D-014). L'évaluation SMART aura lieu à la validation.

**GOAL-001 — Répondre à chaque client en moins d'une minute.**
- Indicateurs : part des 46 réclamations du 14/12, rejouées dans le système, qui obtiennent en moins d'une minute une réponse fondée sur les faits ou une transmission à un humain avec un dossier complet ; part traitée sans intervention humaine ; nombre de promesses faites sans autorisation.
- Base : aucune réponse possible par simple retour de mail (adresse « ne pas répondre »).
- Cible : 100 % en moins d'une minute ; au moins 30 % sans intervention humaine ; aucune promesse non autorisée. Priorité : MUST.
- Justification de la cible : le rapprochement avec la base identifie environ 14 réclamations sans contradiction ni décision financière (colis pas encore enlevés, en transit ou en livraison).

**GOAL-002 — Connaître la date limite contractuelle de chaque colis.**
- Indicateur : part des colis pris en charge dont la date limite est calculée conformément au SLA v1.0.
- Base : 0 %. Cible : 100 % du jeu de données. Priorité : MUST.

**GOAL-003 — Voir les risques avant qu'ils ne coûtent.**
- Indicateur : part des colis à risque de dépassement signalés avant leur date limite, et part des colis non enlevés signalés.
- Base : aucun signalement ; 276 colis attendent leur enlèvement depuis plus de 24 heures sans que personne le voie. Cible : 100 % des cas du jeu de test. Priorité : MUST.

**GOAL-004 — Absorber un imprévu en quelques minutes.**
- Indicateur : délai entre la réception d'un imprévu et l'information des destinataires touchés, validation humaine comprise, sans régression.
- Base : non mesurée (traitement manuel). Cible : 10 minutes au plus, validation humaine comprise. Priorité : MUST.

**GOAL-005 — Prouver chaque passage.**
- Indicateur : part des tentatives enregistrées avec un résultat structuré et au moins une preuve horodatée.
- Base : 0 %. Cible : 100 %. Priorité : MUST.

**GOAL-006 — Indemniser juste.**
- Indicateur : part des cas de test dont l'indemnité calculée est conforme au barème v1.1, exclusions comprises.
- Base : non mesurée. Cible : 100 %. Priorité : SHOULD.

**GOAL-007 — Une fabrique sous contrôle.**
- Indicateur : part des exigences couvertes par au moins un critère d'acceptation exécutable ; part du code produit par des agents.
- Base : 100 % de couverture dans la version 0.3.0 de ce brouillon. Cible : au moins 80 % en permanence (100 % sur le fil d'or) ; 100 % du code produit par des agents. Priorité : MUST.

**GOAL-008 — Savoir à chaque instant où se trouve chaque colis.**
- Indicateur : part des colis en tournée dont la position connue date de moins d'une minute, et part des autres colis dont le dernier lieu prouvé est connu.
- Base : aucune position ; le lieu n'est connu que par l'entrepôt ou le camion saisi à la main. Cible : 100 % sur le jeu de démonstration (positions simulées). Priorité : MUST.

---

## Registre des décisions métier

Chaque décision opérationnelle est explicite : la question posée, les preuves utilisées, qui décide, avec quel seuil et quelle solution de repli. Ce registre fait partie de la spécification : les humains définissent les décisions, les agents les implémentent. Les seuils initiaux figurent dans « Paramètres versionnés » ci-dessous ; ils seront recalibrés sur des exemples étiquetés, par exemple les 46 réclamations du 14/12.

| ID | Décision | Preuves utilisées | Décideur | Seuil et repli | Source de la règle |
|---|---|---|---|---|---|
| DEC-001 | Date limite contractuelle d'un colis | Dimensions mesurées, distance routière, pays, heure de prise en charge (heure de Paris), calendrier des jours ouvrés | Règle déterministe | Si une donnée manque : « date limite non calculable », signalée | SLA v1.0, articles 2 à 5 |
| DEC-002 | Montant de l'indemnité de retard | Dépassement établi, exclusions, profil du client, prix du transport, date de la réclamation | Règle déterministe | Validation humaine au-delà de 20 € | Barème v1.1 et DD-010 |
| DEC-003 | Plan de tournée | Colis à livrer, adresses, capacité du camion, créneaux | Optimiseur | Proposé au superviseur, qui valide | Fiche Renault Master |
| DEC-004 | Qualification d'un imprévu (type, gravité, zone) | Texte de l'événement reçu de l'API | Microsoft-Decision-1.1 (choix, score) | Sous 0,85 : un agent propose, un humain valide ; sous 0,60 : un humain décide | — |
| DEC-005 | Replanification après un imprévu | Imprévu qualifié, tournées en cours, engagements déjà pris | Optimiseur, et un agent qui explique la proposition | Validation humaine obligatoire | — |
| DEC-006 | Tri d'un message client (motif, urgence, menace d'escalade) | Texte du message | Microsoft-Decision-1.1 (choix, score, oui/non) | Sous 0,85 : un agent propose, un humain valide ; sous 0,60 : un humain décide | — |
| DEC-007 | Garde avant l'envoi d'une réponse | Brouillon de réponse et dossier du colis | Microsoft-Decision-1.1 (oui/non) | Blocage et revue humaine dès une probabilité de 0,30 (promesse de remboursement ou affirmation non fondée) | DD-004 ; documentation du modèle |
| DEC-008 | Exclusion du SLA applicable (absence, refus, adresse, douane, force majeure) | Résultat structuré de la tentative ; à défaut, commentaire libre | Règle ; Microsoft-Decision-1.1 si texte libre | En cas de doute : humain | SLA article 6 ; barème article 7 |
| DEC-009 | Cohérence d'une preuve de passage (photo exploitable, position compatible avec l'adresse) | Photo, horodatage, position | Microsoft-Decision-1.1 (image) et règle géographique | Signale à un humain ; ne conclut jamais seul à un faux passage, ne profile jamais un chauffeur | Fiche du modèle ; CNIL |
| DEC-010 | Proposition au destinataire après un échec | Motif, créneaux disponibles, points relais | Règle | Le destinataire choisit | État de l'art |
| DEC-011 | Qui prévenir, et quand | Changement de date prévisionnelle, droits des partenaires | Règle | Jamais vers une adresse réelle | NFR-006 |
| DEC-012 | Rapprochement d'une réclamation et du dossier de preuve | Message classé, dossier du colis | Règle et agent | Incohérence : transmise à un humain, sans aucune accusation de fraude | État de l'art |
| DEC-013 | Heure d'arrivée estimée à un arrêt | Position du camion, itinéraire restant, temps d'arrêt, imprévus | Calcul d'itinéraire (piste : Azure Maps, mode camion) | Sans position depuis plus de 2 minutes : on affiche le créneau au lieu de l'heure | Documentation Azure Maps |
| DEC-014 | [Second temps] Montrer ou non la position du camion au destinataire | Rang de son arrêt dans la tournée | Règle | Visible seulement si son arrêt fait partie des 5 prochains ; jamais le nom du chauffeur ni l'historique des positions | CNIL ; NFR-007 |
| DEC-015 | Arbitrage par la valeur en jeu : quels colis servir d'abord quand la capacité ne permet pas de tout servir | Pénalité contractuelle (taux du profil de DEC-002) ; valeur de rétention d'un compte signalé à risque par les signaux du support (DEC-006) : chiffre d'affaires annuel + coût d'acquisition (500 € par entreprise, 40 € par particulier), multipliés par le poids de rétention | Optimiseur (solveur de flotte `r4t_fleet`), ordre lexicographique : garde du colis > valeur en jeu > kilomètres > CO₂ | Le SLA contractuel reste dû à chaque client ; un particulier touché par l'arbitrage se voit d'abord proposer les options souples (point relais, créneau) ; aucun profilage de personnes (CON-012) ; le superviseur valide la différence avant toute application (DEC-003, DEC-005) | `docs/ROI.md` §1 et §4 ; `docs/solveur-flotte.md` |

### Paramètres versionnés

Version 1 du 15/12/2026, validée par l'équipe ; version 2 du 16/12/2026 : ajout du poids de rétention (DEC-015). Toute modification passe par une nouvelle version de ce tableau et une entrée au journal, jamais par une modification du code.

| Paramètre | Valeur | Utilisé par |
|---|---|---|
| Grille tarifaire fictive (HT) [hypothèse] | Petit colis à moins de 200 km : 8 € ; à 200 km ou plus : 12 € ; à l'international : 24 €. Gros colis en France : 20 € ; à l'international : 40 € | DEC-002 |
| Validation humaine d'une indemnité | Au-delà de 20 € | DEC-002 |
| Seuils du modèle de décision | 0,85 ou plus : décision automatique ; de 0,60 à 0,85 : un agent propose, un humain valide ; sous 0,60 : un humain décide | DEC-004, DEC-006, DEC-008 |
| Seuil de la garde | Blocage dès 0,30 | DEC-007 |
| Alerte « colis non enlevé » | Au-delà de 24 heures (dans les données, tout colis enlevé l'est en 24 heures au plus) | FR-004 |
| Interrogation de l'API d'imprévus | Toutes les 2 minutes | FR-010 |
| Fréquence des positions des camions | Toutes les 30 secondes (simulées) | FR-024 |
| Affichage du camion au destinataire (second temps) | Quand son arrêt fait partie des 5 prochains | DEC-014 |
| Alerte de changement d'heure d'arrivée | Écart de plus de 15 minutes | FR-027 |
| Calendrier des jours ouvrés | Du lundi au vendredi, hors jours fériés français | DEC-001 |
| Poids de rétention d'un compte à risque [hypothèse] | 0,10 de (chiffre d'affaires annuel + coût d'acquisition : 500 € par entreprise, 40 € par particulier), réparti entre les colis actifs du compte (`src/r4t_fleet/policy-v1.json`) | DEC-015 |

---

## Exigences fonctionnelles

### A. Prise en charge et dépôt (WMS léger)

| ID | Exigence | Acteur | Objectifs | Décisions | Priorité |
|---|---|---|---|---|---|
| FR-001 | Quand un colis est enlevé ou entre au dépôt, le système enregistre un événement de prise en charge avec l'heure de l'événement, l'heure d'enregistrement, le lieu et la source. | Chauffeur, agent de quai | GOAL-002 | DEC-001 | MUST |
| FR-002 | Quand un colis est pris en charge, le système enregistre ses dimensions mesurées et recalcule sa catégorie au sens du SLA. | Agent de quai | GOAL-002 | DEC-001 | SHOULD |
| FR-003 | Le système calcule et conserve la date limite contractuelle de chaque colis pris en charge. | Système | GOAL-002, GOAL-003 | DEC-001 | MUST |
| FR-004 | Tant qu'un colis reste enregistré sans prise en charge au-delà de 24 heures, le système le signale au superviseur du dépôt. | Superviseur de dépôt | GOAL-003 | — | MUST |
| FR-005 | Le système n'enregistre chaque événement qu'une seule fois, même s'il est reçu plusieurs fois. | Système | GOAL-004 | — | MUST |

### B. Tournées et livraison (FSM léger)

| ID | Exigence | Acteur | Objectifs | Décisions | Priorité |
|---|---|---|---|---|---|
| FR-006 | Le système propose des tournées faisables par entrepôt, en respectant la capacité du camion, et les soumet au superviseur. | Superviseur de dépôt | GOAL-003, GOAL-004 | DEC-003 | MUST |
| FR-007 | Quand un chauffeur enregistre une tentative, le système exige un résultat structuré : livré, absent, refus, accès impossible, adresse incorrecte, colis endommagé ou autre. | Chauffeur | GOAL-005 | DEC-008 | MUST |
| FR-008 | Quand un chauffeur enregistre une tentative, le système exige au moins une preuve horodatée (photo ou signature). | Chauffeur | GOAL-005 | DEC-009 | MUST |
| FR-009 | Quand une tentative échoue, le système propose au destinataire une nouvelle date ou un point relais. | Destinataire | GOAL-001 | DEC-010 | SHOULD |

### C. Imprévus et tour de contrôle

| ID | Exigence | Acteur | Objectifs | Décisions | Priorité |
|---|---|---|---|---|---|
| FR-010 | Le système interroge l'API d'imprévus toutes les 2 minutes et conserve chaque événement reçu. | Système | GOAL-004 | DEC-004 | MUST |
| FR-011 | Quand un imprévu est reçu, le système le qualifie (type, gravité, zone) et identifie les tournées et les colis touchés. | Système | GOAL-004 | DEC-004 | MUST |
| FR-012 | Quand un imprévu touche des tournées, le système propose une replanification et ne l'applique qu'après validation du responsable de la tour de contrôle. | Responsable de la tour de contrôle | GOAL-004 | DEC-005 | MUST |
| FR-013 | Le système recalcule la date prévisionnelle des colis touchés et signale ceux qui risquent de dépasser leur date limite. | Responsable de la tour de contrôle | GOAL-003 | DEC-001 | MUST |
| FR-029 | Quand la capacité ne permet pas de servir tous les colis, le système les priorise selon la valeur en jeu, affiche la valeur protégée par rapport à la référence « premier arrivé, premier servi », et soumet l'arbitrage au superviseur, qui le valide ou le refuse. | Responsable de la tour de contrôle, superviseur de dépôt | GOAL-003, GOAL-004 | DEC-015 | MUST |

### D. Suivi et partenaires

| ID | Exigence | Acteur | Objectifs | Décisions | Priorité |
|---|---|---|---|---|---|
| FR-014 | Le système fournit une page de suivi par numéro de suivi : état, dernier événement prouvé, date prévisionnelle, date limite contractuelle et prochaine action. | Destinataire, expéditeur | GOAL-001 | — | MUST |
| FR-015 | Le système fournit une API partenaires qui ne renvoie que les colis et les informations autorisés pour l'appelant. | Partenaires | GOAL-001 | — | SHOULD |
| FR-016 | Quand la date prévisionnelle d'un colis change, le système prévient les parties concernées par le canal simulé. | Destinataire, expéditeur | GOAL-001, GOAL-004 | DEC-011 | MUST |

### E. Réclamations et indemnités

| ID | Exigence | Acteur | Objectifs | Décisions | Priorité |
|---|---|---|---|---|---|
| FR-017 | Quand un message client arrive, le système le classe (motif, urgence) et le rattache au dossier du colis. | Agent du support | GOAL-001 | DEC-006 | MUST |
| FR-018 | Le système prépare une réponse fondée uniquement sur les faits du dossier, et la soumet à une revue humaine si elle promet un remboursement. | Agent du support | GOAL-001 | DEC-007 | MUST |
| FR-019 | Si une réclamation contredit le dossier de preuve, le système signale l'incohérence à un humain, sans conclure à une fraude. | Agent du support | GOAL-001, GOAL-006 | DEC-012 | MUST |
| FR-020 | Le système calcule l'indemnité de retard selon le barème et la soumet à validation humaine au-delà du seuil. | Finance | GOAL-006 | DEC-002, DEC-008 | SHOULD |
| FR-021 | Pour une perte ou une avarie, le système constitue un dossier (événements, preuves, photos, règles applicables, délais de réserve), sans prendre de décision automatique. | Agent du support | GOAL-006 | DEC-012 | COULD |

### F. Dossier de preuve et pilotage

| ID | Exigence | Acteur | Objectifs | Décisions | Priorité |
|---|---|---|---|---|---|
| FR-022 | Le système tient pour chaque colis un dossier de preuve : événements, preuves, décisions (décideur, confiance, seuil, résultat) et messages envoyés. | Tous | GOAL-001, GOAL-005, GOAL-006 | Toutes | MUST |
| FR-023 | Le système fournit un tableau de bord du respect du SLA par catégorie (engagement contractuel : au moins 95 %) et des indemnités en cours. | Direction | GOAL-003, GOAL-006 | DEC-001, DEC-002 | SHOULD |

### G. Suivi en temps réel : le « Uber du colis »

Le suivi en temps réel sert d'abord la tour de contrôle : comme Uber pour ses courses, Box Radar sait à chaque instant où se trouvent ses camions et ses colis. La vue destinataire (FR-026) viendra dans un second temps. La base ne contient aucune position GPS : pendant le hackathon, les positions des camions sont simulées, et annoncées comme telles.

| ID | Exigence | Acteur | Objectifs | Décisions | Priorité |
|---|---|---|---|---|---|
| FR-024 | Pendant une tournée, le système reçoit la position de chaque camion toutes les 30 secondes et en déduit celle des colis chargés. | Système | GOAL-008 | — | MUST |
| FR-025 | Le système affiche à la tour de contrôle une carte en temps réel des camions, des tournées, des colis à risque et des zones touchées par un imprévu. | Responsable de la tour de contrôle | GOAL-003, GOAL-008 | DEC-004 | MUST |
| FR-026 | [Second temps] Quand l'arrêt d'un destinataire fait partie des 5 prochains de la tournée, la page de suivi affiche la position du camion sur une carte et l'heure d'arrivée estimée. | Destinataire | GOAL-001, GOAL-008 | DEC-013, DEC-014 | COULD |
| FR-027 | Le système recalcule en continu l'heure d'arrivée estimée de chaque arrêt, et prévient le destinataire si elle change de plus de 15 minutes. | Destinataire | GOAL-001, GOAL-004 | DEC-011, DEC-013 | SHOULD |
| FR-028 | Le système fournit un simulateur de flotte qui fait rouler les camions sur leurs itinéraires et émet leurs positions, marquées comme simulées et rejouables. | Équipe de démonstration | GOAL-008 | — | MUST |

---

## Exigences de la fabrique

Ces exigences portent sur notre manière de construire. Elles appliquent à nos agents de développement le même principe qu'au produit.

| ID | Exigence | Objectif |
|---|---|---|
| FAB-001 | Tout le code est produit par des agents à partir de consignes versionnées ; on ne corrige jamais un code à la main, on améliore la consigne. | GOAL-007 |
| FAB-002 | Avant toute génération, chaque exigence (FR, DEC) est liée à au moins un critère d'acceptation exécutable. | GOAL-007 |
| FAB-003 | Chaque décision de l'équipe est consignée dans le journal, avec son contexte, les options, la justification et son statut. | GOAL-007 |
| FAB-004 | Quand un imprévu ou une nouvelle version d'un document du client modifie la spécification, l'équipe met à jour la spécification, relance les agents et rejoue tous les tests ; le journal trace le changement. | GOAL-004, GOAL-007 |
| FAB-005 | Les documents du client sont conservés en copie datée ; toute nouvelle version est détectée et tracée. | GOAL-007 |
| FAB-006 | Les agents de développement n'accèdent qu'aux environnements du hackathon : ni production, ni données réelles. | GOAL-007 |
| FAB-007 | Les actions sensibles des agents de développement sont soumises à des seuils explicites et à une validation humaine, comme dans le produit. | GOAL-007 |

---

## Exigences non fonctionnelles

### Performance

- **NFR-001** — La page de suivi s'affiche en moins de 2 secondes.
- **NFR-002** — Une décision prise par Microsoft-Decision-1.1 ajoute moins de 300 ms au traitement (Microsoft annonce environ 123 ms).
- **NFR-014** — La position affichée d'un camion date de moins de 30 secondes ; sans position depuis plus de 2 minutes, l'affichage revient au créneau.

### Fiabilité

- **NFR-003** — Après une interruption, l'ingestion des imprévus reprend sans perte ni doublon. L'API ne conserve que 48 heures d'événements.

### Sécurité

- **NFR-004** — Les utilisateurs internes s'authentifient avec Microsoft Entra ID.
- **NFR-005** — Chaque partenaire n'accède qu'aux colis qui le concernent.

### Confidentialité

- **NFR-006** — Le système n'utilise aucune donnée réelle et n'envoie aucune notification vers une adresse réelle. Les deux adresses e-mail réelles présentes dans le jeu de test sont exclues.
- **NFR-007** — La géolocalisation des camions ne sert qu'à l'heure d'arrivée estimée, à la replanification et à la preuve de passage, et seulement pendant les tournées. Elle ne sert jamais à évaluer ni à surveiller les chauffeurs. Le destinataire ne voit jamais le nom du chauffeur ni l'historique des positions.
- **NFR-015** — [à décider] Les positions détaillées des camions ne sont conservées que jusqu'à la fin de la tournée ; ensuite, seuls les événements de preuve sont gardés.

### Observabilité

- **NFR-008** — Chaque décision est journalisée : données d'entrée, décideur, version de la règle ou du modèle, confiance, seuil, résultat et, le cas échéant, l'humain qui a validé.

### Maintenabilité

- **NFR-009** — Les règles (SLA, barème, calendrier, seuils) sont versionnées et modifiables sans régénérer le code.

### Compatibilité et interopérabilité

- **NFR-010** — Les applications existantes (CreationColis, SupportColis) continuent de fonctionner : aucune colonne n'est renommée ni supprimée, et les procédures existantes restent inchangées.
- **NFR-011** — Les événements suivent un modèle inspiré de GS1 EPCIS 2.0 : quoi, quand, où, pourquoi, avec deux horodatages (heure de l'événement et heure d'enregistrement).

### Accessibilité

- **NFR-012** — La page de suivi respecte le niveau WCAG 2.2 AA.

### IA responsable

- **NFR-013** — Aucun modèle n'est seul décideur d'une décision lourde de conséquences, comme refuser une indemnité ou mettre en cause une personne. Les seuils de confiance sont calibrés sur des exemples étiquetés.

---

## Contraintes

| ID | Contrainte | Source | Catégorie |
|---|---|---|---|
| CON-001 | Aucun code n'est écrit ni modifié à la main. | Règlement (p. 3) | Organisationnelle |
| CON-002 | Aucune génération de code pendant la première heure. | Règlement (p. 3) | Calendrier |
| CON-003 | Aucune donnée réelle. | Règlement (p. 3) | Conformité |
| CON-004 | Aucun impact sur la production ; les points d'accès publics sont utilisés sans les surcharger. | Règlement (p. 3) | Opérationnelle |
| CON-005 | Aucune solution SaaS du marché pour répondre au défi. | Règlement (p. 3) | Technique |
| CON-006 | Les imprévus arrivent par l'API fournie : `GET /events`, fenêtre glissante de 48 heures, clé `x-functions-key` communiquée le jour J. État au 16/12 : voir RSK-010. | Brief (p. 4) et Swagger | Intégration |
| CON-007 | La base SQL Fabric reste le système de référence ; on l'enrichit sans rien casser. | Brief (p. 4) ; DD-009 | Technique |
| CON-008 | Délais du SLA v1.0 et barème d'indemnisation v1.1. | Site du client | Contractuelle |
| CON-009 | Capacité du Renault Master : 1 040 kg, 3,65 m³ ; chaque colis doit passer par une ouverture. | Fiche véhicule | Technique |
| CON-010 | Plafonds légaux pour la perte et l'avarie à l'international (CMR pour la route, Montréal pour l'aérien). | Conventions | Réglementaire |
| CON-011 | Géolocalisation nécessaire et proportionnée, sans contrôle permanent des salariés. | CNIL | Réglementaire |
| CON-012 | Microsoft-Decision-1.1 : ni surveillance ni profilage de personnes ; jamais seul décideur d'une décision lourde. | Fiche du modèle | Éthique |
| CON-013 | Capacité Fabric F4 : l'ontologie Fabric IQ est conseillée à partir de F8. | Infra du dépôt ; documentation Fabric | Technique |
| CON-014 | 24 heures, avec une démonstration finale. | Hackathon | Calendrier |

---

## Modèle de processus : le fil d'or

```mermaid
flowchart TD
  A["Colis enregistré"] --> B{"Enlevé dans le délai attendu ?"}
  B -->|non| B1["Alerte au superviseur : colis non enlevé"]
  B -->|oui| C["Prise en charge prouvée<br/>date limite calculée (DEC-001)"]
  C --> D["Affecté à une tournée (DEC-003)"]
  D --> D2["La tour de contrôle suit le camion en direct<br/>heure d'arrivée recalculée (DEC-013)"]
  D2 --> E["Imprévu reçu de l'API (DEC-004)"]
  E --> F["Tournées et colis touchés identifiés"]
  F --> G["Replanification proposée (DEC-005)"]
  G --> H{"Le superviseur valide ?"}
  H -->|non| G
  H -->|oui| I["Nouvelle date prévisionnelle"]
  I --> J["Destinataire prévenu (DEC-011)<br/>choisit une date ou un point relais (DEC-010)"]
  J --> K["Tentative avec preuve (DEC-008, DEC-009)"]
  K --> L["Dossier de preuve à jour"]
  L --> M{"Réclamation ?"}
  M -->|oui| N["Tri (DEC-006), rapprochement (DEC-012)<br/>indemnité (DEC-002), garde (DEC-007)"]
```

---

## Critères d'acceptation

Tous les critères ont le statut **non commencé**. Les dates s'entendent en heure de Paris, et les jours ouvrés vont du lundi au vendredi, hors jours fériés français (dont le 25/12/2026 et le 01/01/2027).

**Date limite contractuelle**

- **AC-001** — *Étant donné* un petit colis (30 + 20 + 10 = 60 cm) envoyé à 150 km et pris en charge le lundi 14/12/2026 à 10 h, *quand* le système calcule sa date limite, *alors* elle est fixée au mercredi 16/12/2026. Couvre : FR-003.
- **AC-002** — *Étant donné* un petit colis envoyé à 450 km et remis le vendredi 18/12/2026 à 17 h 30, *quand* le système calcule sa date limite, *alors* la prise en charge est réputée faite le lundi 21/12/2026 et la date limite est le jeudi 24/12/2026. Couvre : FR-001, FR-003.
- **AC-003** — *Étant donné* un petit colis envoyé à 50 km et pris en charge le mercredi 23/12/2026 à 10 h, *quand* le système calcule sa date limite, *alors* elle est fixée au lundi 28/12/2026, car le 25 décembre est férié et le week-end n'est pas ouvré. Couvre : FR-003.
- **AC-004** — [hypothèse] *Étant donné* un colis remis à 17 h 00 précises, *quand* le système détermine la prise en charge, *alors* il la date du jour même, puisque seule une remise strictement après 17 h 00 la reporte. Couvre : FR-001, FR-003.
- **AC-005** — *Étant donné* un gros colis (50 + 40 + 30 = 120 cm) pris en charge le lundi 14/12/2026 à 10 h, *quand* le système calcule sa date limite, *alors* elle est fixée au mercredi 06/01/2027. Couvre : FR-003.

**Surveillance du dépôt et des événements**

- **AC-006** — *Étant donné* un colis enregistré depuis plus de 24 heures sans prise en charge, *quand* le superviseur consulte son dépôt, *alors* le colis apparaît dans la liste des alertes. Couvre : FR-004.
- **AC-007** — *Étant donné* un même événement reçu deux fois de l'API, *quand* le système l'ingère, *alors* il n'est enregistré qu'une seule fois. Couvre : FR-005, FR-010.

**Tentatives et preuves**

- **AC-008** — *Étant donné* une tentative « absent » enregistrée sans photo ni signature, *quand* le chauffeur la valide, *alors* le système la refuse et demande une preuve. Couvre : FR-007, FR-008.

**Imprévus**

- **AC-009** — *Étant donné* un imprévu « route fermée » qualifié sur le secteur de Lyon, *quand* le superviseur valide la replanification proposée, *alors* chaque destinataire touché reçoit une nouvelle date par le canal simulé, et le dossier de chaque colis trace l'imprévu, la décision, le décideur et le message. Couvre : FR-011, FR-012, FR-016, FR-022.

**Suivi**

- **AC-010** — *Étant donné* un numéro de suivi valide, *quand* le destinataire ouvre la page de suivi, *alors* il voit l'état, le dernier événement prouvé, la date prévisionnelle, la date limite contractuelle et la prochaine action. Couvre : FR-014.

**Réclamations**

- **AC-011** — *Étant donné* les 46 réclamations du 14/12 étiquetées par l'équipe, *quand* le système les trie, *alors* au moins 90 % sont classées dans le bon motif, et celles dont la confiance est sous le seuil sont transmises à un humain. Couvre : FR-017.
- **AC-012** — *Étant donné* un brouillon de réponse qui promet un remboursement, *quand* la garde DEC-007 l'évalue au-dessus du seuil, *alors* la réponse n'est pas envoyée et part en revue humaine. Couvre : FR-018.
- **AC-013** — *Étant donné* une réclamation « colis endommagé » portant sur un colis annulé avant sa prise en charge, *quand* le système la rapproche du dossier, *alors* il signale l'incohérence à un humain avec le dossier, sans réponse automatique ni accusation. Couvre : FR-019.

**Indemnités**

- **AC-014** — [hypothèse] *Étant donné* un envoi entre deux particuliers livré après sa date limite, sans exclusion, avec un prix de transport de 12,00 € HT (grille fictive : petit colis à 200 km ou plus), *quand* le système calcule l'indemnité, *alors* elle s'élève à 3,00 € (25 %). Couvre : FR-020.
- **AC-015** — *Étant donné* un client désigné grand compte qui a aussi confié plus de 1 000 colis sur 12 mois, *quand* le système calcule l'indemnité, *alors* il applique le taux de 100 %, puisque les taux ne se cumulent pas et que le plus élevé s'applique. Couvre : FR-020.
- **AC-016** — [hypothèse] *Étant donné* un envoi d'une entreprise vers un particulier, *quand* le système calcule l'indemnité, *alors* il applique le taux de 50 %. Couvre : FR-020.
- **AC-017** — *Étant donné* un colis présenté avant sa date limite alors que le destinataire était absent, *quand* le système évalue le SLA, *alors* le délai est respecté et aucune indemnité n'est due. Couvre : FR-020.
- **AC-018** — *Étant donné* une réclamation reçue 31 jours après la livraison effective, *quand* le système l'évalue, *alors* il la déclare hors délai et la transmet à un humain, sans indemnité automatique. Couvre : FR-020.

**Conformité et non-régression**

- **AC-019** — *Étant donné* un colis dont l'expéditeur a une adresse e-mail hors des domaines fictifs du jeu de test, *quand* une notification devrait partir, *alors* aucune notification n'est envoyée à cette adresse. Couvre : FR-016, NFR-006.
- **AC-020** — *Étant donné* la base enrichie, *quand* on exécute `dbo.CreerColis` puis `dbo.MettreAJourSuiviColis` comme le font les applications existantes, *alors* les deux procédures réussissent avec les mêmes paramètres et les mêmes résultats qu'avant. Couvre : NFR-010.

**Critères ajoutés le 15/12 (validés par l'équipe)**

- **AC-021** — *Étant donné* un colis déclaré 30 × 20 × 10 cm (petit colis) mais mesuré 60 × 40 × 20 cm à la prise en charge, *quand* le système enregistre la mesure, *alors* le colis devient un gros colis et sa date limite est recalculée sur 15 jours ouvrés, car la mesure fait foi. Couvre : FR-002.
- **AC-022** — *Étant donné* les colis qu'un entrepôt doit livrer dans la journée, *quand* le système propose les tournées, *alors* aucune tournée ne dépasse 1 040 kg ni 3,65 m³, chaque colis est affecté à une seule tournée, et un colis qui ne peut pas entrer dans le camion est signalé au superviseur au lieu d'être affecté. Couvre : FR-006.
- **AC-023** — *Étant donné* une tentative enregistrée avec le résultat « absent », *quand* elle est validée, *alors* le destinataire reçoit par le canal simulé au moins deux options (une nouvelle date ou un point relais), et son choix est tracé dans le dossier. Couvre : FR-009.
- **AC-024** — *Étant donné* un colis dont la date prévisionnelle, recalculée après un imprévu, dépasse sa date limite contractuelle, *quand* le superviseur consulte la tour de contrôle, *alors* le colis apparaît « à risque de dépassement », avec l'écart en jours ouvrés et la décision proposée. Couvre : FR-013.
- **AC-025** — *Étant donné* un point relais authentifié, *quand* il demande à l'API un colis qui ne lui est pas confié, *alors* l'API répond « introuvable » sans aucune autre information ; pour un colis qui lui est confié, elle renvoie l'état et la date prévisionnelle. Couvre : FR-015.
- **AC-026** — *Étant donné* une déclaration d'avarie accompagnée d'une photo, *quand* le système constitue le dossier, *alors* celui-ci contient les événements, les preuves de livraison, la photo, les règles applicables (dont les délais de réserve) et le statut « à instruire », et aucune décision d'acceptation ou de refus n'est prise automatiquement. Couvre : FR-021.
- **AC-027** — *Étant donné* le jeu de données, *quand* la direction ouvre le tableau de bord, *alors* elle voit, pour chaque catégorie, le taux de respect du SLA calculé selon l'article 7 et comparé à l'engagement de 95 %, ainsi que les indemnités dues, en attente et validées. Couvre : FR-023.
- **AC-028** — *Étant donné* le colis n° 360 du grand compte Zara (envoi B2B, de Tours au Plessis-Robinson, pris en charge le 14/12/2026 à 19 h 47), dont le compte est signalé à risque après un message au support menaçant d'annuler la commande (`docs/ROI.md` §4), *quand* on exécute le fil d'or, *alors* chaque étape produit sa preuve et le dossier du colis est complet de bout en bout. Couvre : FR-001, FR-003, FR-006, FR-012, FR-016, FR-022, FR-026, FR-029.

> Amendé le 16/12 par le responsable technique : le fil d'or d'acceptation porte sur le colis de Zara. Le fil rejouable du colis de Léa (`tools/scenario_lea.py`, `docs/demo/lea-fil-dor.*`) reste une répétition entre particuliers (C2C) au niveau des moteurs ; il n'est plus le scénario d'acceptation.

**Suivi en temps réel**

- **AC-029** — [Second temps] *Étant donné* un destinataire dont l'arrêt fait partie des 5 prochains de la tournée, *quand* il ouvre la page de suivi, *alors* il voit le camion sur une carte et l'heure d'arrivée estimée. *Étant donné* un arrêt plus lointain, *alors* il ne voit que le créneau, sans la position du camion. Couvre : FR-026.
- **AC-030** — *Étant donné* une heure d'arrivée estimée qui recule de plus de 15 minutes, *quand* le système la recalcule, *alors* le destinataire reçoit la nouvelle heure par le canal simulé. Couvre : FR-027.
- **AC-031** — *Étant donné* un camion en tournée qui émet sa position, *quand* celle-ci est reçue, *alors* la carte de la tour de contrôle la reflète en moins de 10 secondes, et chaque colis chargé prend cette position. Couvre : FR-024, FR-025.
- **AC-032** — [Second temps] *Étant donné* la page de suivi d'un destinataire, *quand* elle affiche le camion, *alors* elle ne montre ni le nom du chauffeur ni l'historique de ses positions. Couvre : FR-026, NFR-007.
- **AC-033** — *Étant donné* le simulateur de flotte, *quand* il émet une position, *alors* celle-ci est marquée comme simulée, et une tournée complète peut être rejouée à l'identique pour le plan B. Couvre : FR-028.
- **AC-034** — *Étant donné* la carte de la tour de contrôle, *quand* elle affiche les camions, *alors* elle ne montre aucun indicateur de performance individuelle des chauffeurs (vitesse, temps d'arrêt par chauffeur, classement), et les positions ne sont enregistrées que pendant les tournées. Couvre : FR-025, NFR-007.
- **AC-035** — *Étant donné* les 46 réclamations du 14/12 rejouées dans le système, *quand* chacune est reçue, *alors* elle obtient en moins d'une minute soit une réponse fondée sur les faits du dossier, soit une transmission à un humain avec un dossier complet. Couvre : FR-017, FR-018.

**Arbitrage par la valeur (ajouté le 16/12)**

- **AC-036** — *Étant donné* la vague du jeudi 17/12/2026 à 7 h 30, où la capacité de la flotte ne permet pas d'enlever tous les colis, et le compte Vertbaudet signalé à risque par le support, *quand* le système propose le plan, *alors* les 41 colis de Vertbaudet en attente d'enlèvement en France sont enlevés dans la vague, contre 34 avec la référence « premier arrivé, premier servi » affichée à côté ; le plan montre la valeur protégée et le gain par rapport à cette référence, et il n'est appliqué qu'après validation du superviseur. Couvre : FR-029.

---

## Matrice de traçabilité

### Exigences et critères d'acceptation

| Exigence | Critères | Exigence | Critères |
|---|---|---|---|
| FR-001 | AC-002, AC-004, AC-028 | FR-015 | AC-025 |
| FR-002 | AC-021 | FR-016 | AC-009, AC-019, AC-028 |
| FR-003 | AC-001 à AC-005, AC-028 | FR-017 | AC-011, AC-035 |
| FR-004 | AC-006 | FR-018 | AC-012, AC-035 |
| FR-005 | AC-007 | FR-019 | AC-013 |
| FR-006 | AC-022, AC-028 | FR-020 | AC-014 à AC-018 |
| FR-007 | AC-008 | FR-021 | AC-026 |
| FR-008 | AC-008 | FR-022 | AC-009, AC-028 |
| FR-009 | AC-023 | FR-023 | AC-027 |
| FR-010 | AC-007 | FR-024 | AC-031 |
| FR-011 | AC-009 | FR-025 | AC-031, AC-034 |
| FR-012 | AC-009, AC-028 | FR-026 | AC-028, AC-029, AC-032 |
| FR-013 | AC-024 | FR-027 | AC-030 |
| FR-014 | AC-010 | FR-028 | AC-033 |
| | | FR-029 | AC-028, AC-036 |

**Couverture : 29 exigences sur 29 (100 %), au-dessus du seuil de 80 %.**

### Exigences et objectifs

Chaque exigence fonctionnelle est reliée à au moins un objectif (colonne « Objectifs » des tableaux ci-dessus) : **couverture 100 %**.

---

## Découpage en tranches

Le récit dicte l'ordre : le fil d'or doit fonctionner de bout en bout avant tout élargissement (DD-011).

| Tranche | Contenu | Pourquoi à ce moment |
|---|---|---|
| 0 — Fondations (première heure, sans code) | Spécification, journal, critères d'acceptation, vérification des accès (Fabric, Foundry, API d'imprévus) | Le règlement interdit la génération pendant la première heure |
| 1 — Le fil d'or minimal | FR-001, FR-003, FR-005, FR-006, FR-007, FR-008, FR-022 ; DEC-001, DEC-003 | Sans prise en charge, tournées et preuves, rien d'autre ne fonctionne |
| 2 — L'imprévu et la carte en direct | FR-010 à FR-013, FR-016, FR-024, FR-025, FR-027, FR-028, FR-029 ; DEC-004, DEC-005, DEC-011, DEC-013, DEC-015 | Le moment clé : la tour de contrôle voit le blizzard frapper ses camions, en direct (DD-002), et arbitre par la valeur en jeu quand la capacité manque |
| 3 — La promesse | FR-009, FR-014 ; DEC-010 | Ce que reçoit la famille de Léa |
| 4 — Les réclamations | FR-017 à FR-020 ; DEC-002, DEC-006, DEC-007, DEC-012 | La preuve de la gouvernance |
| 5 — Si le temps le permet | FR-002, FR-015, FR-021, FR-023 ; vue destinataire sur la carte (FR-026, DEC-014), prévue dans un second temps | Élargissement |

### Itérations suivantes (hors version de référence)

Cette version 0.3.1 est la version de référence (version 0.3.0 amendée le 16/12) : on construit à partir d'elle et on itère ensuite. Les pistes ci-dessous sont gardées, mais volontairement hors périmètre pour l'instant.

- Passer GOAL-006, « Indemniser juste », en MUST et montrer une indemnité calculée dans le récit (relecture du 15/12).
- Ajouter un objectif « Éviter les seconds passages » : 840 présentations ont échoué dans les données (640 absences, 200 accès impossibles), ce qui a entraîné 780 remises en livraison supplémentaires (relecture du 15/12).
- Vue destinataire sur la carte (FR-026, DEC-014).
- Alignement sur l'AI Act, le RGPD et la norme d'IA responsable de Microsoft (P-017).
- Relecture des blocs suivants : registre des décisions, exigences, critères d'acceptation, plan.
- Propositions encore ouvertes : P-009 à P-012.
- Relever la fragilité et l'empilabilité des colis à la prise en charge (règles de chargement du camion) et distinguer l'adresse d'enlèvement de celle de l'expéditeur (document d'architecture, 15/12).
- Usages supplémentaires des modèles de décision : priorisation des exceptions, gravité d'une avarie sur photo, aiguillage vers le bon agent (P-018).

---

## Indicateurs de réussite

| Indicateur | Définition | Base | Cible | Source | Objectif |
|---|---|---|---|---|---|
| Réclamations prises en charge en moins d'une minute | Part des 46 réclamations rejouées qui obtiennent en moins d'une minute une réponse fondée sur les faits ou une transmission avec dossier complet | Non mesuré | 100 % | Rejeu des mails | GOAL-001 |
| Réclamations traitées sans support | Part des 46 réclamations du 14/12, rejouées, traitées sans intervention humaine | Aucune réponse par simple retour de mail | Au moins 30 % | Rejeu des mails | GOAL-001 |
| Promesses non autorisées | Nombre de réponses promettant un remboursement sans validation | Non mesuré | 0 | Journal des décisions | GOAL-001 |
| Colis avec date limite | Part des colis pris en charge dont la date limite est calculée | 0 % | 100 % | Base | GOAL-002 |
| Colis non enlevés visibles | Colis en attente d'enlèvement depuis plus de 24 heures signalés au superviseur | 0 sur 276 | 276 sur 276 | Base | GOAL-003 |
| Respect du SLA | Taux de respect par catégorie (engagement : au moins 95 %) | Non calculable aujourd'hui | Mesuré | Base | GOAL-003 |
| Absorption d'un imprévu | Minutes entre la réception de l'imprévu et l'information des destinataires | Non mesuré | 10 minutes au plus | Journal des décisions | GOAL-004 |
| Tentatives prouvées | Part des tentatives avec résultat structuré et preuve | 0 % | 100 % | Base | GOAL-005 |
| Indemnités conformes | Part des cas de test conformes au barème | Non mesuré | 100 % | Tests | GOAL-006 |
| Couverture des exigences | Part des exigences avec au moins un critère exécutable | 100 % (version 0.3.0) | Au moins 80 % en permanence (100 % sur le fil d'or) | Spécification | GOAL-007 |
| Colis localisés en temps réel | Part des colis en tournée dont la position date de moins d'une minute | Aucune position | 100 % (positions simulées) | Flux des positions | GOAL-008 |

---

## Hypothèses et risques

### Hypothèses

| ID | Hypothèse | Statut de la preuve | Impact si fausse | Atténuation | Source |
|---|---|---|---|---|---|
| HYP-001 | « Repenser avec l'IA » vise le métier du client | Non vérifiée | Élevé | Question aux coachs | DD-001 |
| HYP-002 | Le prix du transport vient d'une grille tarifaire fictive (voir « Paramètres versionnés ») | Validée par l'équipe, à confirmer par les coachs | Élevé (montant des indemnités) | Question aux coachs ; grille versionnée | DD-010, DD-014 |
| HYP-003 | Envoi d'une entreprise vers un particulier : taux de 50 % | Partiellement étayée (définition « Entreprise », article 2 du barème) | Moyen | Question aux coachs | DD-010 |
| HYP-004 | Les grands comptes forment une liste explicite | Non vérifiée | Faible (aucun client n'est à fort volume) | Question aux coachs | DD-010 |
| HYP-005 | La prise en charge est datée par le premier passage « en transit », en attendant le scan d'enlèvement | Partiellement étayée | Moyen | FR-001 la remplace | DD-010 |
| HYP-006 | Fuseau horaire : on stocke en UTC et on calcule en heure de Paris ; le jeu initial est traité comme de l'heure de Paris | Contradictoire (heures simulées à partir de 8 h, mais procédures en UTC) | Moyen (règle des 17 h) | Question aux coachs | DD-010 |
| HYP-007 | « Après 17 h 00 » signifie strictement après 17:00:00 | Non vérifiée | Faible | Question aux coachs | AC-004 |
| HYP-008 | Les dimensions sont en centimètres | Étayée par le dictionnaire et le SLA ; les applications indiquent « unités non précisées » | Élevé (catégorie SLA) | Contrôle de vraisemblance | Dictionnaire |
| HYP-009 | Microsoft-Decision-1.1 et Foundry sont disponibles dans la souscription | Non vérifiée | Élevé | Vérification pendant la première heure ; repli : règles et LLM | DD-004 |
| HYP-010 | Les imprévus de l'API sont du texte libre (nom, date, description) | Étayée (Swagger) | Moyen | DEC-004 | CON-006 |
| HYP-011 | Le numéro cité par les clients est l'identifiant du colis | Étayée (étiquette « COLIS N° ») | Faible | — | Applications existantes |
| HYP-012 | Les positions des camions sont simulées, la base ne contenant aucune donnée GPS | Étayée | Faible, si la simulation est annoncée | Simulateur marqué et rejouable (FR-028, AC-033) | Base |
| HYP-013 | Poids de rétention de 0,10 : c'est la part de la valeur d'un compte à risque (chiffre d'affaires annuel + coût d'acquisition de 500 € par entreprise ou 40 € par particulier) mise en jeu par une vague de retards (HYP-F16 du solveur) | Non vérifiée (choix de l'équipe ; coûts d'acquisition estimés dans `docs/ROI.md` §1) | Moyen (ordre de priorité entre comptes) | Paramètre versionné ; gain affiché par rapport à la référence « premier arrivé, premier servi » ; validation du superviseur | DEC-015 ; `docs/solveur-flotte.md` |
| HYP-014 | Un « compte à risque » est un indicateur issu des signaux du support (menace d'annulation, forte colère, escalade ; DEC-006), et non une probabilité de départ | Partiellement étayée (`docs/ROI.md` §4 : aucune probabilité de départ fiable ; le message est rattaché au compte du colis, pas à l'identité du réclamant) | Moyen | Indicateur fourni en entrée au solveur, jamais déduit d'un profil de personne (CON-012) | DEC-015 ; `docs/ROI.md` §4 |

### Risques

| ID | Risque | Probabilité | Impact | Atténuation |
|---|---|---|---|---|
| RSK-001 | Périmètre trop large pour 24 heures | Élevée | Élevé | Tranches ; fil d'or d'abord |
| RSK-002 | Briques indisponibles ou en préversion (Fabric IQ sur F4, Decision-1.1) | Moyenne | Élevé | Vérification pendant la première heure ; solution de repli |
| RSK-003 | Un imprévu modifie une règle (nouvelle version du SLA ou du barème) | Moyenne | Moyen | Règles versionnées (NFR-009), copies datées (FAB-005), tests |
| RSK-004 | La démonstration dépend du moment où tombent les imprévus | Élevée | Moyen | Rejeu depuis la trace ; simulateur annoncé |
| RSK-005 | Une spécification rédigée avec l'aide d'un agent est jugée contraire au règlement | Faible | Élevé | Relecture et validation nommées ; question aux coachs |
| RSK-006 | Données réelles présentes dans le jeu de test (deux adresses e-mail) | Avérée | Élevé | Exclusion (NFR-006, AC-019) |
| RSK-007 | Un modèle entraîné sur les données synthétiques apprendrait le générateur, avec une précision trompeuse | Moyenne | Moyen | P-011, à décider |
| RSK-008 | Compte ou quota Azure Maps indisponible dans la souscription | Moyenne | Moyen | Vérification pendant la première heure ; repli : carte simplifiée, sans calcul d'itinéraire en ligne |
| RSK-009 | Le suivi en temps réel est perçu comme une surveillance des chauffeurs | Faible | Élevé | DEC-014, NFR-007, NFR-015 ; usage limité aux tournées |
| RSK-010 | L'API d'imprévus n'est pas encore raccordée (CON-006, FR-010) : le collecteur `caj-collector` existe, mais attend la clé des coachs (`docs/exploitation.md`, P0-12) et la confirmation du format de `GET /events` (P1-5) | Avérée (16/12) | Élevé | Jusque-là, le texte d'imprévu de la démonstration est un substitut, annoncé comme tel, mais il est qualifié par le vrai modèle Microsoft-Decision-1.1 (matrice d'impact réelle) ; bascule sur l'API dès que la clé et le format sont confirmés |

---

## Conformité et IA responsable (prévu dans un second temps)

L'équipe alignera la solution sur trois référentiels dans un second temps (P-017). Les garde-fous déjà présents dans ce brouillon servent de point de départ.

| Référentiel | Ce qu'il faudra vérifier | Déjà prévu dans ce brouillon |
|---|---|---|
| **AI Act** (règlement (UE) 2024/1689) | Classer chaque usage de l'IA du registre des décisions par niveau de risque. Vérifier qu'aucun n'entre dans les usages à haut risque liés au travail : attribuer des tâches selon le comportement individuel, ou surveiller et évaluer les performances des salariés. Informer les personnes quand elles échangent avec une IA. Assurer la maîtrise de l'IA par l'équipe. | Registre des décisions ; tournées fondées sur la capacité et la géographie, sans profil de chauffeur ; aucun profilage (DEC-009, NFR-007, AC-034) ; humain sur les décisions lourdes (NFR-013) |
| **RGPD** | Base légale de chaque traitement ; minimisation et durée de conservation (positions, mails) ; analyse d'impact, probablement requise pour la géolocalisation des salariés ; information des personnes ; encadrement des décisions automatisées (article 22). | Aucune donnée réelle (NFR-006) ; géolocalisation limitée aux tournées (NFR-007) ; conservation des positions (NFR-015) ; validation humaine des indemnités (DEC-002) |
| **Norme d'IA responsable de Microsoft** | Ses six principes : équité, fiabilité et sécurité, confidentialité et sécurité, inclusion, transparence, responsabilité. Évaluation d'impact de chaque usage de l'IA. | Seuils de confiance et replis ; journal de chaque décision (NFR-008) ; accessibilité (NFR-012) ; responsables nommés (« Validation ») |

**Outils envisagés :** les agents RAI Planner (IA responsable) et Privacy Planner (analyse d'impact sur la vie privée) de HVE. La conformité devient alors elle aussi un travail « fait faire » et tracé.

---

## Glossaire

| Terme | Définition |
|---|---|
| Prise en charge | Moment où Box Radar reçoit effectivement le colis (scan d'enlèvement ou bordereau signé). Point de départ du délai. |
| Première présentation | Premier passage à l'adresse de livraison, même si le destinataire est absent. Fin du délai. |
| Jour ouvré | Du lundi au vendredi, hors jours fériés. |
| Petit colis, gros colis | Somme longueur + largeur + hauteur au plus égale à 100 cm, ou strictement supérieure. |
| Date limite contractuelle | Dernier jour où le colis peut être présenté sans dépasser le SLA. |
| Date prévisionnelle | Date à laquelle le système prévoit la présentation, compte tenu des tournées et des imprévus. |
| Dossier de preuve | Historique d'un colis : événements, preuves, décisions et messages. |
| Registre des décisions | Liste des décisions métier, avec leurs preuves, leur décideur, leur seuil et leur repli. |
| Imprévu | Événement injecté par les coachs via l'API pendant le hackathon. |
| Fil d'or | Le scénario de bout en bout qui sert à la fois de démonstration et de test. |
| WMS, FSM | Gestion d'entrepôt et de dépôt ; gestion des tournées et du travail terrain. |
| WISMO | « Où est mon colis ? » : les demandes de suivi adressées au support. |
| Microsoft-Decision-1.1 | Modèle de Microsoft Foundry qui répond à des questions fermées (oui/non, choix, note) avec une probabilité calibrée. |
| Seuil de confiance | Probabilité au-dessus de laquelle le système agit seul ; en dessous, il passe la main à un agent ou à un humain. |
| Heure d'arrivée estimée | Heure prévue de passage à un arrêt, recalculée en continu à partir de la position du camion et de l'itinéraire restant. |
| Suivi en temps réel | Position des camions et des colis sur une carte, pour la tour de contrôle. Une vue destinataire est envisagée dans un second temps. |
| Valeur en jeu | Pénalité contractuelle espérée d'un colis, plus sa part de la valeur de rétention de son compte si celui-ci est signalé à risque (DEC-015). |
| Référence « premier arrivé, premier servi » | Le même plan, rempli dans l'ordre d'enregistrement des colis ; point de comparaison de la valeur protégée (FR-029). |

---

## Validation

Les responsables sont à nommer au plus tard avant la première génération de code : leurs noms attestent que l'équipe assume le contenu de cette spécification.

| Rôle | Nom | Responsabilité | Validé le |
|---|---|---|---|
| Responsable produit | [à compléter] | Objectifs, récit, périmètre | |
| Responsable technique | [à compléter] | Faisabilité, contraintes | |
| Responsable qualité | [à compléter] | Critères d'acceptation, couverture | |
| Garant de la gouvernance | [à compléter] | Registre des décisions, seuils, IA responsable | |
| Coachs (relecture) | [à confirmer] | Interprétation du règlement et des règles du client | |

---

## Mention

Brouillon de planification des exigences, à valider par l'équipe avant usage. La mention complète sera ajoutée à la finalisation.

---

## Métadonnées

- Gabarit : version 1.0.0, `requirements-author/templates/prd/prd-full.md`.
- Licence du gabarit : CC-BY 4.0 (Microsoft HVE-Core).
- Sources : journal des décisions, synthèse pour l'équipe, état de l'art, règles du SLA et de l'indemnisation (`.copilot-tracking/dt/hackathon-colisexpress-rouge/method-01-scope/`).
