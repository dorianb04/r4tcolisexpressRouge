# Matrice RACI — Équipe Rouge, R4T Colis Express

> Version 0.1 du 15/12/2026, établie à partir de la spécification 0.3.0 (`docs/specification.md`) et de l'architecture (`docs/architecture.md`).
> **Proposition à valider par l'équipe** : la répartition des rôles ci-dessous est une base de discussion, à confirmer en début de journée et à consigner au journal des décisions.

## Légende

| Lettre | Signification | Règle |
|---|---|---|
| **R** | *Responsible* : réalise le travail | Une ou plusieurs personnes ; les agents peuvent être R |
| **A** | *Accountable* : décide, valide et rend des comptes | **Exactement un A par activité, toujours un humain** |
| **C** | *Consulted* : avis demandé avant la décision | Échange dans les deux sens |
| **I** | *Informed* : tenu au courant après la décision | Échange dans un seul sens |

**Principe directeur (CON-001, FAB-001, FAB-007) :** les agents (GitHub Copilot, HVE) produisent tout le code, mais ne sont jamais A. Un humain nommé valide chaque livrable, comme dans le produit, où l'IA n'agit seule que sous un seuil explicite.

## Rôles

| Personne | Profil | Rôle proposé dans le projet | Rôle de validation de la spécification |
|---|---|---|---|
| **Dorian** | Dev 1 | Responsable technique et plateforme : architecture, Terraform, CI/CD, sécurité, coûts | Responsable technique |
| **Nicolas** | Dev 2 | Domaine et données : moteur de décisions par règles (SLA, barème), optimiseur de tournées, base SQL Fabric, collecteur d'imprévus | — |
| **Marion** | Dev 3 | Expérience et temps réel : carte de la tour de contrôle, page de suivi, application mobile, simulateur de flotte ; tests de bout en bout | Responsable qualité |
| **Nora** | Dev 4 | IA et gouvernance : agents Foundry, Microsoft-Decision-1.1, Foundry IQ et Work IQ, seuils, IA responsable | Garante de la gouvernance |
| **Morgane** | Récit et pitch 1 | Produit et récit : objectifs, périmètre, priorités, storyboard, relation avec les coachs | Responsable produit |
| **Isabel** | Récit et pitch 2 | Démonstration et pitch : scénario, données de démonstration, répétitions, plan B, étiquetage métier des réclamations | — |
| **Agents** | GitHub Copilot, HVE | Génèrent le code, les tests, l'infrastructure et la documentation à partir des consignes versionnées | — |
| **Coachs** | Hackathon | Injectent les imprévus, interprètent le règlement et les règles du client | Relecture |

## Matrice

### 1. Cadrage et spécification

| # | Activité | Réf. | Dorian | Nicolas | Marion | Nora | Morgane | Isabel | Agents | Coachs |
|---|---|---|---|---|---|---|---|---|---|---|
| 1.1 | Spécification : objectifs, périmètre, priorités, découpage en tranches | GOAL-001 à 008 | C | C | C | C | **A/R** | R | R | C |
| 1.2 | Registre des décisions métier et paramètres versionnés (seuils, grille tarifaire) | DEC-001 à 014, NFR-009 | C | R | I | **A/R** | C | I | R | C |
| 1.3 | Critères d'acceptation exécutables, traçabilité exigences ↔ critères | FAB-002, GOAL-007 | C | R | **A/R** | R | C | I | R | — |
| 1.4 | Journal des décisions de l'équipe (contexte, options, statut) | FAB-003 | R | R | R | **A** | R | R | — | I |
| 1.5 | Questions aux coachs avant toute décision irréversible | DD-007, HYP-001 à 011 | C | C | C | C | **A/R** | R | — | C |
| 1.6 | Veille sur les documents du client (SLA, barème) : copies datées, détection des versions | FAB-005, RSK-003 | I | C | I | C | **A** | R | R | I |

### 2. Architecture et plateforme

| # | Activité | Réf. | Dorian | Nicolas | Marion | Nora | Morgane | Isabel | Agents | Coachs |
|---|---|---|---|---|---|---|---|---|---|---|
| 2.1 | Architecture : schéma, choix techniques, décisions d'architecture | D-018 | **A/R** | C | C | C | I | I | R | I |
| 2.2 | Infrastructure as Code (Terraform), bootstrap, adoption de l'existant | `infra/` | **A/R** | I | I | C | — | — | R | — |
| 2.3 | CI/CD GitHub Actions, règles de la branche main, environnement dev | `.github/` | **A/R** | I | C | I | — | — | R | — |
| 2.4 | Sécurité : identités OIDC et managées, RBAC, Key Vault, clé de l'API d'imprévus | NFR-004, NFR-005, CON-006 | **A/R** | I | I | C | — | — | R | — |
| 2.5 | Coûts : budget, suspension de la capacité Fabric F4 | WAF Coûts | **A/R** | I | I | I | I | I | — | — |
| 2.6 | Données : bacpac, migrations SQL sans rien casser, non-régression des procédures | CON-007, NFR-010, AC-020 | C | **A/R** | I | I | — | — | R | — |
| 2.7 | Vérifications de la première heure (Foundry, Decision-1.1, Maps, Work IQ, F4) | HYP-009, RSK-002, RSK-008 | **A/R** | R | R | R | I | — | — | C |

### 3. Produit, par tranche

| # | Activité | Réf. | Dorian | Nicolas | Marion | Nora | Morgane | Isabel | Agents | Coachs |
|---|---|---|---|---|---|---|---|---|---|---|
| 3.1 | Tranche 1 : prise en charge, date limite contractuelle, dossier de preuve | FR-001 à 005, FR-022, DEC-001 | C | **A/R** | C | C | I | I | R | — |
| 3.2 | Tranche 1 : tentatives et preuves de passage (mobile chauffeur) | FR-007, FR-008, DEC-008, DEC-009 | I | C | **A/R** | C | I | I | R | — |
| 3.3 | Optimiseur de tournées et replanification | FR-006, FR-012, DEC-003, DEC-005 | C | **A/R** | C | C | I | I | R | — |
| 3.4 | Tranche 2 : collecteur d'imprévus et ingestion sans doublon | FR-005, FR-010, NFR-003 | C | **A/R** | I | C | I | I | R | I |
| 3.5 | Tranche 2 : qualification d'un imprévu (Decision-1.1) | FR-011, DEC-004 | I | C | I | **A/R** | I | I | R | — |
| 3.6 | Tranche 2 : simulateur de flotte et carte en temps réel (« Uber du colis ») | FR-024, FR-025, FR-028, DEC-013 | C | C | **A/R** | I | I | C | R | — |
| 3.7 | Tranche 3 : page de suivi, notifications, choix du destinataire | FR-009, FR-014, FR-016, FR-027, DEC-010, DEC-011 | I | C | **A/R** | C | C | C | R | — |
| 3.8 | Tranche 4 : agents Foundry « Tour de contrôle » et « Support », garde avant envoi | FR-018, DEC-007, DEC-012 | C | C | I | **A/R** | C | I | R | — |
| 3.9 | Tranche 4 : tri des réclamations, rejeu des 46 mails, étiquetage métier | FR-017, FR-019, AC-011, AC-035 | I | C | C | **A/R** | C | R | R | — |
| 3.10 | Tranche 4 : calcul des indemnités et validation humaine au-delà de 20 € | FR-020, DEC-002, AC-014 à 018 | I | **A/R** | I | C | C | I | R | C |
| 3.11 | Tranche 5 : tableau de bord du SLA, API partenaires, dossier d'avarie | FR-015, FR-021, FR-023 | C | **A/R** | R | C | C | I | R | — |

### 4. Qualité, livraison et conformité

| # | Activité | Réf. | Dorian | Nicolas | Marion | Nora | Morgane | Isabel | Agents | Coachs |
|---|---|---|---|---|---|---|---|---|---|---|
| 4.1 | Revue et fusion des pull requests (une approbation humaine minimum) | FAB-007 | **A** | R | R | R | — | — | R | — |
| 4.2 | Tests en CI : unitaires, acceptation, Terraform, sécurité de l'IaC | GOAL-007 | R | R | **A/R** | R | — | — | R | — |
| 4.3 | Déploiement automatique sur dev et tests de fumée | `cd.yml` | **A** | I | C | I | I | I | R | — |
| 4.4 | Absorption d'un imprévu de spécification : mise à jour de la spécification, relance des agents, rejeu des tests | FAB-004, GOAL-004 | C | R | R | C | **A/R** | I | R | C |
| 4.5 | IA responsable, RGPD et CNIL : aucun profilage de chauffeur, géolocalisation limitée aux tournées | NFR-007, NFR-013, CON-011, CON-012 | C | I | C | **A/R** | C | I | — | C |
| 4.6 | Aucune donnée réelle, aucune notification vers une adresse réelle | NFR-006, CON-003, AC-019 | C | R | R | **A** | I | I | R | — |

### 5. Démonstration et pitch

| # | Activité | Réf. | Dorian | Nicolas | Marion | Nora | Morgane | Isabel | Agents | Coachs |
|---|---|---|---|---|---|---|---|---|---|---|
| 5.1 | Récit et storyboard (le colis de Léa) | DD-011, DD-013 | I | I | C | I | **A/R** | R | — | C |
| 5.2 | Scénario du fil d'or rejouable, données de démonstration | AC-028, AC-033 | C | R | R | C | C | **A/R** | R | — |
| 5.3 | Plan B : rejeu d'un imprévu depuis sa trace | RSK-004 | C | R | R | I | I | **A/R** | R | — |
| 5.4 | Chiffres affichés, tous calculés par le système | Règles du récit | C | R | R | R | C | **A** | — | — |
| 5.5 | Pitch, supports, répétitions chronométrées (5 minutes) | Critères du jury | C | C | C | C | R | **A/R** | — | C |
| 5.6 | Partie « Implémentation via Copilot » : spécification, agents, tests, journal | GOAL-007 | R | C | C | R | C | **A** | — | — |

## Synthèse par personne

| Personne | A (décide) | R (réalise) |
|---|---|---|
| Dorian | 2.1 à 2.5, 2.7, 4.1, 4.3 | 4.2, 5.6 |
| Nicolas | 2.6, 3.1, 3.3, 3.4, 3.10, 3.11 | 1.2, 1.3, 1.4, 4.4, 4.6, 5.2, 5.3 |
| Marion | 1.3, 3.2, 3.6, 3.7, 4.2 | 3.11, 4.4, 4.6, 5.2, 5.3 |
| Nora | 1.2, 1.4, 3.5, 3.8, 3.9, 4.5, 4.6 | 1.3, 4.2, 5.6 |
| Morgane | 1.1, 1.5, 1.6, 4.4, 5.1 | 1.4, 5.5 |
| Isabel | 5.2 à 5.6 | 1.1, 1.5, 1.6, 3.9 |

Chaque développeur porte un domaine de bout en bout, et les deux profils « récit et pitch » portent le produit et la démonstration : personne n'attend personne pour décider dans son périmètre.

## Comment nous collaborons

### Flux de travail

```mermaid
flowchart LR
  S["Spécification<br/>et critères (A : Morgane, Marion)"] --> P["Consigne à un agent<br/>(R : développeur du domaine)"]
  P --> B["Branche courte<br/>feat/… ou fix/…"]
  B --> PR["Pull request<br/>CI : terraform-static, iac-security, app-tests, plan-dev"]
  PR --> RV["Revue humaine<br/>(1 approbation)"]
  RV --> M["Fusion dans main"]
  M --> D["Déploiement automatique sur dev<br/>puis tests de fumée"]
  D --> J["Journal des décisions<br/>(A : Nora)"]
```

1. **Une branche courte par changement**, créée depuis `main` : `feat/<tranche>-<sujet>`, `fix/<sujet>`, `infra/<sujet>`, `docs/<sujet>`.
2. **Un agent génère le code** à partir d'une consigne qui cite les exigences (FR, DEC, AC) concernées. On ne corrige jamais le code à la main : on améliore la consigne (FAB-001).
3. **La pull request** décrit les exigences couvertes et les critères d'acceptation ajoutés. La CI vérifie tout, et le plan Terraform de dev est résumé en commentaire.
4. **Une approbation humaine** est requise, de préférence celle du A du domaine. Les administrateurs peuvent fusionner sans approbation, mais toujours par une pull request.
5. **La fusion dans `main` déploie automatiquement sur dev** (infrastructure, puis image applicative, puis tests de fumée). Personne ne déploie depuis son poste, sauf l'adoption initiale de l'environnement existant (voir `docs/deploiement.md`).

### Rituels (24 heures)

| Rituel | Quand | Qui | Durée |
|---|---|---|---|
| Point de synchronisation | Toutes les 2 heures | Toute l'équipe | 10 min |
| Revue du fil d'or (démonstration de bout en bout sur dev) | À la fin de chaque tranche | Toute l'équipe, animée par Marion | 15 min |
| Arbitrage d'un imprévu | Dès réception | Morgane (A), plus les A concernés | 15 min max |
| Répétition du pitch | À H-6, H-3 et H-1 | Isabel (A), Morgane, plus un développeur | 15 min |

### Règles d'escalade

- **Dans son périmètre**, le A décide seul et consigne la décision au journal.
- **Entre deux périmètres** (par exemple un seuil de DEC-004 qui change une tournée), les deux A se concertent. À défaut d'accord, Morgane tranche pour le produit et Dorian pour la technique.
- **Une décision irréversible** (suppression de données, changement de contrat d'API, interprétation du règlement) passe d'abord par une question aux coachs (DD-007).
