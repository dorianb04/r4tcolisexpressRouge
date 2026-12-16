# Qualité, conformité et système d'information — P22 et P24

> Cible MOA/MOE 0.1. P23 possède sa [fiche réseau/CO₂ dédiée](23-reseau-co2.md). Lire le [socle commun](socle-commun.md).

<a id="p22"></a>
## P22 — Qualité, conformité et assurance

**BG-P22-001 / MOA.** Transformer un écart constaté en action vérifiée, démontrer les contrôles réellement réalisés et ne jamais confondre preuve technique et conformité de l'entreprise. Pilote proposé : responsable qualité ; propriétaire du processus corrige ; expert compétent valide les sujets réglementaires/assurance.

**Existant / écart actualisé.** `src/operations/quality.py` implémente un dossier métier sourcé avec responsable, hypothèse de cause, action, critère d'efficacité, exécution, vérification par acteur distinct et clôture/réouverture auditée. `tests/unit/test_quality_cases.py` exerce localement ce cycle ; inconnu ou échec ne vaut pas efficacité démontrée. Les modèles `QualityCase`/`QualityCommand` sont persistants. **Codé et exercé localement, cible partielle ; déploiement et recette cloud non attestés ici.** La clôture du dossier qualité ne lève jamais la contrainte du colis. Quarantaine physique, conformité réglementaire et couverture d'assurance restent hors preuve ; les audits IA adjacents ne les certifient pas.

**Entrée → sortie.** Anomalie P06, récurrence P15, incident P11, audit ou obligation sourcée → écart attribué, traitement, preuves et résultat vérifié ; sinistre transmis P16 si nécessaire.

**Parcours.** Déclarer avec source et périmètre → qualifier risque et obligation éventuelle → appliquer confinement autorisé → identifier les objets certainement/potentiellement touchés → affecter un propriétaire → investiguer cause sans accusation → décider correction immédiate et action préventive/corrective → exécuter → vérifier l'efficacité sur critère défini → approuver clôture ou rouvrir → répercuter la règle/procédure à P24/P20.

**États.** Signalé → qualifié → confiné si requis → cause à instruire → action décidée → en réalisation → vérification d'efficacité → clos/rouvert. Une obligation réglementaire liée possède sa propre source/version, échéance et autorité ; une case cochée ne la remplace pas.

| Règle | Contenu |
|---|---|
| RG-P22-001 T | Un écart cite fait, périmètre certain/incertain, source et responsable ; l'IA ne prononce ni faute individuelle ni conformité juridique. |
| RG-P22-002 E/T | Le confinement est une instruction opérationnelle liée à P06/P11 ; lever une alerte ou finir une action ne lève pas automatiquement un blocage. |
| RG-P22-003 T | L'action corrective et son contrôle d'efficacité sont distincts ; un résultat contraire ou une récurrence ouvre une réévaluation. |
| RG-P22-004 T | La clôture exige preuve de traitement et résultat du contrôle prédéfini ; le contrôleur ne s'auto-approuve pas si la délégation impose une séparation. |
| RG-P22-005 A | Catalogue d'obligations, critères de criticité, fréquence d'audit, délégations, délais et pièces assureur doivent être validés par les fonctions compétentes. |

| Exigence | Règle → recette |
|---|---|
| FR-P22-001 : le système doit créer un dossier d'écart avec source, périmètre, propriétaire et prochaine action. | RG-P22-001 → AC-P22-001 |
| FR-P22-002 : le système doit distinguer fin d'action et levée autorisée d'un confinement. | RG-P22-002 → AC-P22-002 |
| FR-P22-003 : le système doit refuser une clôture sans contrôle d'efficacité et approbation requise. | RG-P22-003/004 → AC-P22-003 |
| FR-P22-004 : le système doit lier chaque contrôle de conformité revendiqué à une obligation et une preuve applicables. | RG-P22-005 → AC-P22-004 |

**MOE / données.** `QualityCase`, objet touché, criticité motivée, obligation/version, confinement, hypothèses de cause, action, échéance, vérification, approbation et pièces. Ne pas réutiliser indistinctement l'état d'une réclamation comme état de l'écart qualité : dossiers liés mais responsabilités distinctes.

**MOE / interfaces et IA.** P06 fournit constat, P11 porte restrictions, P15 révèle les récurrences, P16 instruit le sinistre, P20/P24 diffusent procédures et règles approuvées. L'IA classe, regroupe et prépare une analyse avec sources ; l'expert décide, vérifie et signe. Une corrélation n'est pas une causalité et ne justifie pas une sanction.

**Recette.** AC-P22-001 : étant donné une avarie constatée au quai, quand l'écart est ouvert, alors sa source, son périmètre et son responsable sont retrouvables. AC-P22-002 : étant donné une action terminée sans levée autorisée, quand la sortie du colis est demandée, alors le confinement demeure. AC-P22-003 : étant donné une correction sans contrôle d'efficacité, quand la clôture est demandée, alors elle est refusée. AC-P22-004 : étant donné un contrôle sans texte/source applicable, quand la conformité est revendiquée, alors le dossier affiche « à instruire », pas « conforme ».

**Mesure / incrément borné.** Écarts échus ouverts / écarts ouverts ; récurrences par type ; clôtures avec efficacité démontrée / clôtures. Démo du code actuel : écart sourcé lié à une avarie, action avec critère, preuve d'exécution, contrôle distinct puis clôture si admissible ; montrer que le blocage du colis subsiste. Aucun confinement physique nouveau n'est revendiqué par cette recette. Arbitrages A02/A03/A04/A05 ; aucune certification ou couverture d'assurance revendiquée.

<a id="p24"></a>
## P24 — SI, données et gouvernance

**BG-P24-001 / MOA.** Rendre chaque décision traçable et chaque intégration fiable, sans rupture des applications existantes. Pilote : responsable SI ; responsables de données et métiers approuvent leur périmètre.

**Existant / écart.** Code d'authentification, audit, outbox, infrastructure et registre existent ; modèles Foundry provisionnés. L'inventaire Azure de cette revue trouve quatre applications en image d'exemple .NET, pas les services métier opérationnels. Les droits et flux effectifs restent à recetter. APIM est présente ; ne plus conserver l'ancien libellé « non provisionnée ». Les rapports des sessions sur Entra/FIC ne valent pas recette cloud des parcours.

**Entrée → sortie.** Nouvelle règle, flux, anomalie de donnée ou changement logiciel → version contrôlée, autorisée, déployée puis observée, ou refus explicite avec retour arrière.

**Parcours.** Identifier le propriétaire et la source canonique → analyser qualité/impact/confidentialité → spécifier contrat et version → contrôler droits → construire migration additive et tests → faire approuver → déployer dans un environnement identifié → vérifier readiness et parcours → surveiller → corriger/revenir à la version compatible.

**États.** Changement proposé → analysé → validé → livré → déployé → vérifié → retiré/remplacé ; incident ouvert en parallèle si échec. « Ressource créée » et « parcours disponible » restent distincts.

| Règle | Contenu |
|---|---|
| RG-P24-001 E | Aucun secret dans le code, aucune identité fictive locale exposée comme mécanisme cloud réel ; autorisations minimales côté serveur. |
| RG-P24-002 E/T | Une seule source canonique par objet ; l'intégration legacy conserve ses contrats et ses données, migrations additives par défaut. |
| RG-P24-003 E | La version active de politique est explicitement validée ; une configuration locale de test ne devient pas un repli silencieux de production. |
| RG-P24-004 T | Un déploiement n'est déclaré vérifié qu'avec identité, readiness, dépendances et scénario métier prouvés pour cette révision. |
| RG-P24-005 T | Le suivi d'exploitation reste dans son hub ; les exigences et la photographie de cette revue ne sont pas un second tableau de tâches vivant. |

| Exigence | Règle → recette |
|---|---|
| FR-P24-001 : le système doit refuser les accès hors périmètre sur les API et pièces privées. | RG-P24-001 → AC-P24-001 |
| FR-P24-002 : le système doit refuser l'usage d'une politique active absente ou non autorisée plutôt que substituer un fichier de test. | RG-P24-003 → AC-P24-002 |
| FR-P24-003 : l'exploitation doit distinguer révision construite, déployée et vérifiée avec ses preuves. | RG-P24-002/004 → AC-P24-003 |

**MOE.** Réutiliser Terraform, APIM, identités, API séparées, registre, audit et outbox existants. Toute racine Terraform a un état propriétaire connu avant apply ; l'atelier chargement ne remplace ni `/ai` ni Operations. Les projections SQL et RTI documentent origine et latence ; pas de stockage parallèle non réconcilié.

**Recette.** AC-P24-001 : étant donné un client A et un dossier B, quand A appelle directement la route et le téléchargement, alors les deux accès sont refusés. AC-P24-002 : étant donné un registre indisponible sans politique active autorisée, quand l'API gouvernée est appelée, alors elle reste non prête ou retourne une erreur explicite sans résultat inventé. AC-P24-003 : étant donné une application `Succeeded` avec image d'exemple, quand l'état est publié, alors elle n'est pas déclarée métier vérifiée.

**Mesure / incrément.** Événements rejetés/rejoués, fraîcheur des projections, échecs de parcours et coût par scénario identifié. Premier incrément : un parcours autorisé réellement servi par la bonne image et ses dépendances, avec plan de reprise. Arbitrages d'identités et de contrats selon A03/A05/A07 ; aucune modification d'infrastructure par ce dossier.
