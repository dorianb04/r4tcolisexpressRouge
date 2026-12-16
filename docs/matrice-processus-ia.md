# Box Radar — Matrice des processus : impact, effort et réalisation

> Revue du 16 décembre 2026 à 06 h 04 +01:00 (R7). Base `main` : `9d4f520e1f460653c33f55c6402dad0fa3559d67` ; incréments intégrés **localement** jusqu'à `1486c33595c912d92466a0b56b2e0f6c77148c01`. Les constats cloud restent attribués au bilan de reprise, sans nouvelle lecture Azure ici. Photographie, pas suivi en temps réel ; ces incréments ne sont pas publiés sur GitHub.
>
> **06, 15, 16, 22 et 23 sont bleus après implémentation et recette locale bornées.** Pour 06, le rapprochement ne remplace ni mesure ni contrôle physique. Pour 15, la clôture factuelle ne solde jamais l'indemnisation. Pour 16, un avis calculé n'est ni un accord financier ni un paiement. Pour 22, le cycle qualité ne démontre ni conformité légale ni levée d'un blocage colis. Pour 23, le comparateur reste fictif et local.
>
> Les **24 processus disposent désormais d'une spécification cible en brouillon**, avec règles et recette. Rédigé ne signifie ni approuvé ni implémenté.

![Matrice des 24 processus métier : impact et effort, maturité hackathon et recommandations](images/matrice-processus-ia.svg)

**[Lire les 24 fiches MOA/MOE](specifications-metier/README.md)** · **[Fiche réseau/CO₂](specifications-metier/23-reseau-co2.md)** · [Source draw.io](matrice-processus-ia.drawio) · [PNG](images/matrice-processus-ia.png) · [SVG](images/matrice-processus-ia.svg) · [Données et preuves](matrice-processus-ia.json) · [Analyse initiale](analyse-metier-et-ia.md)

## Comment lire la matrice

Les quatre quadrants adaptent le principe d'une matrice marketing sans reprendre la BCG : nous ne disposons ni de parts de marché ni de rentabilité par processus pour parler de « vaches à lait » ou de « poids morts ».

- **Leviers immédiats** : impact métier potentiel élevé, refonte relativement limitée si les dépendances sont disponibles.
- **Paris de transformation** : impact élevé, mais changements plus structurants dans l'exécution, les données ou l'organisation.
- **Gains de confort** : améliorations plus circonscrites et accessibles.
- **Chantiers à cibler** : travaux structurants dont le bénéfice est moins directement différenciant pour la crise décrite chez Box Radar.

**L'axe horizontal représente un effort relatif de refonte et d'intégration, pas un nombre de jours.** Il tient compte des données, interfaces, changements opérationnels et équipements nécessaires. Le classement porte sur un premier périmètre métier utile, pas sur l'industrialisation exhaustive ni sur le seul temps restant de hackathon. L'impact vertical combine promesses tenues, remises réussies, coûts évités et confiance. Ce sont des jugements qualitatifs proposés, non des mesures ou des devis. L'ordre des cartes dans un quadrant ne constitue pas un classement supplémentaire.

### Fond de couleur : état constaté

| Code | Fond | Signification et limite |
|---|---|---|
| **I** | Vert | Parcours complet vérifié sur le périmètre annoncé et ses intégrations nécessaires. **Aucun à cet instant.** N'interdit pas de reconnaître un E2E local borné. |
| **V** | Bleu | Sous-parcours métier exercé : le processus reste **partiel**, souvent local. Pas une couleur « terminé ». |
| **C** | Ambre | Code partiel ou gestes adjacents présents, mais processus métier à construire/recetter. Ne prouve pas qu'une session y travaille actuellement. |
| **N** | Gris | Parcours métier augmenté non démontré dans le périmètre examiné. Peut être spécifié, exister en legacy ou bénéficier de primitives techniques adjacentes. Pas une preuve d'absence universelle. |

**Bilan R7 : 0 parcours complet vérifié, 12 sous-parcours exercés, 0 partiel à recetter, 12 parcours non démontrés.** Ces nombres décrivent la preuve disponible, pas un pourcentage d'avancement. Les 24 fiches de spécification restent des brouillons à valider ; elles n'améliorent pas automatiquement la couleur de réalisation.

Le niveau V ne signifie jamais « conformité obtenue », « prêt pour la production » ou « résultat économique démontré ». Les vérifications locales de tests rapportées par les autres sessions sont attribuées à ces sessions ; elles n'ont pas toutes été rejouées ici.

### Contour violet : recommandation indépendante

Un processus peut être à la fois bleu ou ambre **et** recommandé. La recommandation ne remplace donc pas sa couleur de maturité.

- **P1** : prochain candidat à valider ou sous-parcours à consolider ; pas autorisation de lancer un agent.
- **P2** : préparer après disponibilité du socle et des données.

| Processus recommandé | Pourquoi | Prochain périmètre utile et condition |
|---|---|---|
| **14 — Suivi proactif · P1** | Dossier, portail filtré et alerte de retard exercés localement. | Valider le déploiement et les intégrations réelles, en conservant la distinction entre faits, estimation et engagement ; sans notification à une personne réelle dans le démonstrateur. |
| **10 — Remise au premier passage · P1** | Valeur directe pour le coût de service et la satisfaction. | Relier le choix autorisé du destinataire à la tentative et à sa preuve, plutôt que multiplier les écrans. |
| **11 — Gestion des imprévus · P1** | Brique IA consultative déjà exercée et forte valeur du fil d'or. | Relier qualification, impact sur les colis, proposition faisable, approbation et information ; ne jamais confondre explication et replanification exécutée. |
| **15 — Réclamations · P1** | Cycle factuel de retard désormais implémenté et exercé localement, pas seulement assistants IA. | Consolider sur les données et identités autorisées ; conserver confirmation du demandeur, revue indépendante, preuve et séparation financière. Les 46 mails non accessibles restent hors évaluation. |
| **08 — Chargement · P1** | Prototype publié, géométrie et réservations réutilisables ; tables Fabric de simulation rapportées. | Valider le branchement des données et la frontière avec les gestes Operations ; pas de robot ou mouvement réel, pas d'atelier cloud prouvé. |
| **16 — Indemnisation · P2** | Moteur déterministe relié à un avis privé explicable et audité, exercé sur hypothèses simulées. | Raccorder de vraies preuves contractuelles et financières et des délégations validées. Ni statut `due`, ni seuil de 20 €, ni calcul simulé ne donnent une autorisation de paiement. |
| **03 — Promesse réalisable · P2** | Plus forte rupture commerciale : promettre ce que le réseau peut exécuter. | Comparer des options réalisables avant acceptation, après fiabilisation des capacités et des calendriers. Ce n'est pas un « quick win » sans ces prérequis. |
| **23 — Réseau/CO₂ · P1** | Comparateur synthétique utilisable et exercé localement ; intérêt du jury supposé, pas confirmé. | Remplacer ultérieurement les facteurs/distances par des sources admissibles et préparer le packaging cloud. Aucune économie à service dégradé : comparatifs bloqués si scénario ou référence non admissible. |

**Repositionnements d'effort R1 :** Support 15 et indemnisation 16 passent des leviers immédiats aux paris structurants, car un dossier et une résolution intégrés exigent plus qu'un appel IA. Réseau/CO₂ 23 passe au quadrant de fort impact potentiel ; la stratégie complète reste structurante même si un démonstrateur peut être borné. Ce sont des jugements de conception révisables, pas des mesures.

## Qualification des 24 processus

Les numéros reprennent l'[analyse initiale](analyse-metier-et-ia.md). Les motifs détaillés et les références S1 à S7 sont aussi conservés dans le JSON.

| N° | Processus | État | Périmètre réellement constaté / manque principal |
|---|---|---|---|
| 01 | Prospection et gestion des comptes | N | Aucun chantier de prospection IA identifié. |
| 02 | Tarification et devis | N | Pas de moteur de devis relié à la capacité réelle. |
| 03 | Promesse de livraison réalisable | N · P2 | Pas de promesse commerciale calculée avant acceptation ; dépend de capacités et règles fiables. |
| 04 | Commande et préparation de l'envoi | N | Création legacy fournie, mais pas de prise de commande IA démontrée. |
| 05 | Planification des enlèvements | N | Pas de planificateur conjoint de collectes démontré ; une opération de garde n'en tient pas lieu. |
| 06 | Réception et contrôle | **V** | Rapprochement borné par manifeste figé et fenêtre, écarts et snapshot périmé exercés ; gestes manuels/photo conservés. Mesures et contrôles non déduits, aucune quarantaine ou levée autoritative. |
| 07 | Tri et stockage | N | Pas de moteur de tri ni d'emplacements WMS démontré. |
| 08 | Chargement des véhicules | V · P1 | Prototype 3D publié sur main ; écriture/relecture Fabric de simulation rapportée. Pas d'atelier déployé ni de commande robot/métier. |
| 09 | Tournées et transferts | V | Transferts, simulation GPS/ETA et propositions testés localement ; pas d'optimisation multi-arrêts, de trajet Maps réel ni d'Eventhouse vérifiés. |
| 10 | Livraison / premier passage | V · P1 | Chargement/livraison avec photo décodée exercés localement ; pas de gain réel au premier passage mesuré. |
| 11 | Gestion des imprévus | V · P1 | Qualification/explication IA exercées ; aucune action de replanification métier exécutée démontrée. |
| 12 | Retours et refus | V | Rappel, livraison refusée et retour approuvé/prouvé exercés localement ; pas de collecte optimisée démontrée. |
| 13 | International et partenaires | N | Références documentaires présentes, pas de chaîne internationale automatisée démontrée. |
| 14 | Suivi proactif | V · P1 | Portail à six rôles, filtrage client et alerte après bouchon simulé exercés localement ; cloud et Entra réel non vérifiés. |
| 15 | Réclamations et support | **V · P1** | Instruction factuelle avec attribution, revue distincte, réponse simulée, confirmation et clôture encadrée exercées localement. Indemnisation toujours séparée ; pas de mails évalués ni d'envoi réel. |
| 16 | Indemnisation et sinistres | **V · P2** | Avis déterministe privé relié au dossier, incomplet explicite, hypothèses/provenance, instantané et audit. Aucun accord client, paiement ou rapprochement financier. |
| 17 | Prévision de demande et capacité | N | La sélection saisonnière ne constitue pas une prévision de demande validée. |
| 18 | Maintenance de flotte | N | Pas de maintenance prédictive démontrée. |
| 19 | Achats et sous-traitance | N | Pas de mobilisation automatique de capacités partenaires démontrée. |
| 20 | Planning RH et formation | N | Pas de processus RH augmenté identifié ; pas de profilage de chauffeurs à introduire. |
| 21 | Facturation et finance | N | Budgets cloud/simulation ne prouvent ni facturation ni marge métier réelle. |
| 22 | Qualité et conformité | **V** | Cycle privé écart/cause/action/efficacité distincte/clôture/réouverture exercé. Conformité, obligations, assurance et confinement restent à instruire ; aucune levée colis. |
| 23 | Stratégie réseau et environnement | **V · P1** | Comparateur local synthétique : même demande, trois scénarios, contraintes, retours vides, coût et CO₂ versionnés. Comparatifs non admissibles bloqués ; pas de réseau réel ni de packaging cloud. |
| 24 | SI, données et gouvernance | V | Socle partiel ; publication API IA rapportée par le bilan, readiness 503 historique. API métier non déployées, ARM/ACR 403, CD désactivée. Restauration non exercée. |

## Sources et niveau de preuve

### R7 — Consolidation et scénario reproductible à 06 h 04

- Cinq incréments P06/P15/P16/P22/P23 intégrés, plus un scénario local opt-in `9a3bf29` et le correctif du harnais Windows `1486c33`. **872 tests Python complets passent ici**, contrat compris ; Ruff ciblé passe. Les trois échecs initiaux de nettoyage venv Windows ont été reproduits puis corrigés en arrêtant l'arbre du seul PID du lanceur testé et en vérifiant la fermeture TCP bornée. Aucun test ignoré pour obtenir ce résultat.
- [Commande portable et six étapes de démonstration](architecture-technique-colis.md#scénario-hackathon-reproductible-strictement-local) : base inexistante obligatoire, preuves isolées, quatre colis fictifs datés relativement au lancement ; aucune requête cloud ni remise à zéro implicite. Les défauts historiques du lanceur restent inchangés. Le scénario facilite une recette ; il ne rend aucun processus supplémentaire complet.
- Ici, navigateur sur le vrai serveur HTTP et SQLite fichier isolé : Client voit uniquement `DEMO-001` livré avec retard fictif et crée sa demande ; Support ouvre le dossier P15 v0, obtient un avis incomplet sans hypothèses puis 4,02 € conditionnels avec prix hypothétique 8,03 € ; Atelier retrouve exactement `002` reçu, `003` absent et `004` inattendu. Le cycle P15 complet et le contrôle qualité distinct sont aussi couverts par les tests et les recettes des propriétaires, pas présentés comme une nouvelle recette cloud.
- Stabilisation P16 `55b2ee9` : résumé neutre et conditionnel sans injonction de versement ; JSON original du moteur conservé dans un audit **replié, explicitement non autoritatif**. Vérification du vrai JavaScript après actualisation forcée : deux avis visibles, deux audits fermés, P15 inchangé. Aucune facture, délégation financière ou règle de calcul modifiée.
- Les recettes des propriétaires comprennent le contrôle qualité « Inconnu », la séparation exécutant/contrôleur et le refus de sortie après clôture d'un écart lorsque le colis reste bloqué. Aucun contrôle réussi préfabriqué dans le scénario. La recette intégrée ne démontre ni SQL Server/Fabric, APIM/TLS, Entra réel ou notification externe.
- Ports de recette attribués libérés au contrôle de 06 h 04 ; relance automatique supprimée à cette heure, travail et preuves conservés. [Le hub d'exploitation](exploitation.md#7-orchestration-locale-après-le-bilan) décrit les incréments, les limites de migration et les accès restant bloqués. Aucun push, build, déploiement, nouvelle ressource Azure ou écriture de schéma cloud pendant cette orchestration.

**R7 complète R3 à R6 sans modifier les couleurs : 12 sous-parcours locaux exercés ne sont pas 12 processus complets ni 12 services en production.**

### R6 — Cycle qualité intégré à 05 h 26

- Commit enfant `7edbabd9` intégré en `b7a78bb`, contrat Operations en `8103bf1` ; **852 tests complets passent**, contrat compris et Ruff ciblé passe. Complément de test `dd8d8b33` intégré en `17add79`, puis **25 tests P22 repassés** : après clôture qualité, une vraie commande de sortie du colis encore bloqué est refusée 409.
- Quatre routes `/operations/quality/cases` : création/liste, détail et commandes. Source serveur du même colis (`parcel`, `event` ou `proof`), propriétaire/périmètre et prochaine action ; investigation d'une hypothèse, action et critère fixés avant exécution, preuve événement/photo, contrôle distinct de l'exécutant. Un contrôle inconnu ne réussit pas ; un échec appelle réévaluation. La clôture est réservée au contrôleur passé et la réouverture conserve l'historique.
- L'enfant a exercé le vrai JavaScript sous Edge avec les vrais endpoints FastAPI via interception HTTP TestClient et SQLite fichier temporaire, seed standard sans grants ad hoc : neuf contrôles, aucun défaut JavaScript rapporté, captures desktop et 360 px **réelles, inspectées ici**. Ce n'est pas une validation réseau APIM/TLS, SQL Server ou cloud.
- Ici, le lanceur standard HTTP loopback a été démarré avec une base isolée et `--auth-mode demo` : profil Support, création d'un écart privé sur `DEMO-001`, refus explicite d'une clôture prématurée. Changement Client : panneau masqué, détail interne effacé, API qualité refusée ; seul `DEMO-001` visible. `/network` répond 200 et le lien est conservé.
- Correction d'intégration : le seed **local par défaut uniquement** attribue aux deux personas fictives Support/Tour un grant explicite sur `DEMO-TOURS`. Sans lui, leurs nouvelles files strictes restaient vides dans le lanceur standard malgré les fixtures de recette. Aucun droit global, principal réel, client ou environnement non local ajouté ; les bindings fournis, même vides, sont conservés. Une requête ne recrée pas un droit révoqué ; relancer explicitement le seed reprovisionne les fixtures.
- Tables privées `r4t_quality_case` (SELECT/INSERT/UPDATE Operations) et `r4t_quality_command` (SELECT/INSERT Operations), audit atomique append-only, versions/idempotence, readiness Operations seulement. `prepare-quality-schema` préparé sans table de connexion ni compte. **Aucune migration, permission ou route cloud appliquée.**
- Le dossier qualité ne modifie ni colis, contrainte, garde, P15/P16 ni outbox. Conformité et assurance restent « À instruire » ; critères/échéances humains ne sont pas des obligations légales. Liste et journal bornés : ce n'est pas une solution QMS complète.
- Un dernier outil de scénario synthétique reproductible est délégué ; aucune nouvelle fonctionnalité métier ou maturité ne lui est attribuée avant livraison.

**R6 prévaut pour P22 ; les autres preuves restent datées par incrément.**

### R5 — Rapprochement réception intégré à 04 h 58

- Commit enfant `a27af620` intégré en `de9bb41`, contrat Operations en `2c4b040`. **827 tests Python passent**, contrat compris ; 33 cas P06 nouveaux, Ruff ciblé et contrôle du diff passent.
- GET/POST `/operations/receipts/manifests`, GET du détail et POST `/{manifest_id}/close` : attendus figés, dépôt et fenêtre explicites, rapprochement fondé uniquement sur les événements `receive` portant un dépôt inscrit par le serveur. L'historique ancien sans cette provenance reste non qualifié, jamais inféré de la position actuelle.
- Recette navigateur rejouée ici sur les sources intégrées et une base SQLite fichier isolée : création du manifeste A/B, réceptions A/C dans la fenêtre, clôture par le bouton ; **A reçu, B absent, C inattendu**. Réception B ensuite autorisée : avertissement **INSTANTANÉ PÉRIMÉ** visible, rapprochement clôturé strictement inchangé.
- Dépôt explicitement autorisé et tous les colis recontrôlés à chaque lecture/commande, refus global plutôt que résultat partiellement divulgué. Changement vers le profil Client vérifié ici : panneau masqué, détail interne effacé du DOM et route refusée.
- Tables privées additives `r4t_receipt_manifest` (SELECT/INSERT/UPDATE Operations) et `r4t_receipt_command` (SELECT/INSERT Operations), audit et résultat transactionnels, versions et idempotence. Readiness Operations uniquement. Commande ciblée `prepare-receipt-schema` préparée en source, sans table de connexion ni compte. **Aucune migration ou permission appliquée dans le cloud.**
- Fenêtre de sept jours, 200 attendus, 500 événements de rapprochement ouvert maximum ; liste paginée. Poids et contrôles restent explicitement inconnus ; absent ne signifie ni perdu ni indemnisable. Aucun mouvement, garde, quarantaine, levée de contrainte ou conformité créé par le manifeste.
- Fixture intégrée arrêtée, processus enfant attribué puis arrêté explicitement et port 8116 libéré. Pas de build Docker, essai SQL Server/Fabric ou capture d'écran revendiqué.
- P22 est délégué après cette recette, mais **reste N** tant qu'un cycle qualité n'est pas livré et exercé. Les primitives d'audit IA ne suffisent toujours pas.

**R5 prévaut pour P06 ; R4 pour P16 et R3 pour P15/P23 restent des preuves datées.**

### R4 — Avis consultatif d'indemnité intégré à 04 h 37

- Commit enfant `162c5b97` intégré en `7fd6704`, contrat APIM Operations en `6bf82a8`. **794 tests complets passent**, contrat compris ; Ruff ciblé passe. Après correction UI `1d33b570` intégrée en `61e2252`, **79 tests P15/P16 repassent**.
- GET/POST `/operations/claims/{case_id}/advisories` : faits serveur, dates distinctes, hypothèses manquantes explicitement simulées, empreinte et version attendues, audit privé append-only. Accès explicites P15 conservés ; aucune projection client, mutation P15, notification ou opération financière.
- Recette navigateur de l'enfant : 803 centimes B2C donnent 4,02 € conditionnels ; preuve d'absence de prix/profil/exclusions, perte du SLA et péremption visible ; mobile 360 px sans débordement rapporté. Ce n'est pas une facture ni une décision financière.
- Ici, formulaire vide exercé sur la consolidation : avis « Incomplet / non calculable », champs financiers manquants et P15 v0 inchangé. Le compteur d'historique initialement périmé a été corrigé puis vérifié : **0 → 1 immédiatement, un seul avis après rejeu**. Le résultat et la décision financière « À instruire » restent visibles.
- Une première fixture SQLite mémoire partagée a quitté en erreur native Windows `0xC0000005` pendant cette recette ; cause non démontrée. La vérification finale a utilisé une base SQLite **fichier** isolée. Aucun essai SQL Server/Fabric ou build Docker n'est revendiqué.
- Table additive privée `r4t_claim_advisory`, SELECT/INSERT Operations seulement ; readiness alignée, Dockerfile Operations préparé pour `r4t_rules` et `tzdata`. **Aucune migration, permission SQL, image ou route cloud appliquée.**
- « `due` », « `not_due` », `requires_human` et seuil 20 € ne confèrent aucun droit financier à l'appelant : voir [la distinction calcul/autorisation](moteur-regles.md#calcul-ne-signifie-pas-autorisation-financière). Les hypothèses ne comblent jamais les preuves financières manquantes.
- P06 : incrément de rapprochement réception délégué après cette recette, sans modification de sa couleur tant qu'il n'est pas livré et exercé. Tolérances, quarantaine et autorité de levée restent hors périmètre faute de validation.

**R4 prévaut pour P16 ; les constats R3 restent datés pour les autres parcours.**

### R3 — Deux incréments intégrés et exercés localement à 03 h 59

- **754 tests Python passent sur la consolidation**, contrat APIM compris après régénération par `tools/export_parcel_openapi.py`. Un avertissement préexistant Starlette/httpx reste présent. Les contrôles Ruff ciblés passent. Référence locale : `67d2c65ed3dcbd9ed60553f26655f9f929155ff6`, jamais poussée pendant cette orchestration.
- P15 : commits enfants `0b47b044` et `052a0bb2`, intégrés en `1560c71` et `9e7aad2` ; contrat Operations en `67d2c65`. **39 cas nouveaux**, dont 11 readiness/permissions minimales. L'enfant rapporte un parcours navigateur complet jusqu'à la clôture factuelle v6 avec indemnisation « Décision requise ». Ici, la fixture synthétique a été relancée sur les sources intégrées : attribution v1, consultation client d'un seul colis, note et acteur internes absents du DOM, indemnisation toujours « À instruire ».
- P23 : commits enfants `9f970453` et correctif `e198cc47`, intégrés en `f931e4c` et `76055ca`. **32 tests dédiés**, plus trois régressions du lanceur. Oracle HTTP réellement vérifié : référence 400 km/120 kgCO₂e/370 € ; mutualisation 280/84/277 ; hub 410/123/384 ; 24 colis à l'échéance partout, hypothèses entièrement fictives.
- Recette navigateur intégrée : lien du portail client vers `/network`, calculateur `network-calculator-2`, surcharge à 900 kg ; alternatives non faisables et 0/24 servis, comparatifs remplacés par « Non comparable — scénario non admissible ». Les absolus restent des diagnostics, pas des économies réalisables. Une référence non admissible bloque aussi les comparatifs dans les tests.
- Décisions P23 conservées uniquement dans le navigateur, non authentifiées et sans effet opérationnel ; routes montées uniquement en environnement local. Le démarrage non local sans importer le module a été testé ; **les images actuelles n'embarquent pas son packaging cloud**.
- P15 exige deux tables métier et des permissions additives avant un éventuel déploiement. Ne pas utiliser le CLI `migrate` en mode password, qui initialise aussi des comptes : voir le [hub, § 7](exploitation.md#7-orchestration-locale-après-le-bilan). Aucun DDL cloud, compte, rôle, paiement ou notification réelle créé.
- Les captures des enfants ont expiré : aucune preuve photographique de ces parcours ni audit WCAG n'est revendiqué. Les serveurs temporaires de recette ont été arrêtés.
- P16 : nouvel incrément d'aide déterministe à l'instruction délégué après ces vérifications ; il **n'est pas encore une livraison**, ne modifie pas sa couleur et ne créera aucun pouvoir financier.

**R3 prévaut pour P15 et P23 seulement ; P06/P22 ne sont pas artificiellement promus.** Le [suivi unique](exploitation.md#7-orchestration-locale-après-le-bilan) distingue les résultats locaux et les blocages de publication/déploiement.

### R2 — Reprise et référence intégrée à 03 h 33

- Référence fonctionnelle `9d4f520e1f460653c33f55c6402dad0fa3559d67` fusionnée localement sur la branche d'analyse (`f3426b5`), sans modification de `main` distant.
- **683 tests Python passent dans cette session**, sur cette base avant les nouveaux chantiers. Sous Windows, `tzdata`, déjà déclaré dans `src/r4t_rules/requirements.txt`, a été installé dans un environnement virtuel isolé après l'échec de collecte dû à cette dépendance absente.
- [Moteur contractuel](moteur-regles.md) et tests de `r4t_rules` inclus : une bibliothèque testée justifie C pour P16, pas un circuit de paiement livré.
- [Bilan terminé](bilan-2026-12-16.md) et [runbook de reprise](deploiement.md#52-reprise-après-incident--conditions-et-ordre-de-contrôle) conservés localement par reprise des commits `4744389` et `b4f7be4`. Leur publication GitHub a été refusée 403 ; aucune autre identité essayée. Les preuves cloud du bilan sont attribuées, pas rejouées ici.
- P15 : demande initiale `delay-claim` et `ExceptionCase` présents sur main, mais pas de cycle résolu démontré à cette photographie. P23 : chantier synthétique lancé, pas encore livré. La délégation autonome n'améliore pas leur couleur.
- P06 et P22 restent respectivement partiel à recetter et non démontré. Aucun nouveau contrôle physique exhaustif ni chaîne qualité complète n'a été démontré.
- Le [hub d'exploitation](exploitation.md#7-orchestration-locale-après-le-bilan) reste le lieu de suivi ; sa mise à jour distante par Dorian est une PR ouverte, pas assimilée à du code fusionné.

**R2 prévaut sur R1 pour les corrections ci-dessus.** Les constats antérieurs restent datés.

### R1 — Revue MOA/MOE du 16 décembre

- Lecture de l'arbre `src`/`tests`/`docs` sur main `1b0d553c8e9e762c00076b01ced4c670c61f57ae`, puis récupération de `48da9db90dcc06ec2cbd792164e5a3a75853a864` et relecture ciblée du guide chargement.
- [Processus cible et règles RG-P](https://github.com/dorianb04/r4tcolisexpressRouge/blob/1b0d553c8e9e762c00076b01ced4c670c61f57ae/docs/processus-metier-colis.md), [spécification FR/DEC/AC](https://github.com/dorianb04/r4tcolisexpressRouge/blob/1b0d553c8e9e762c00076b01ced4c670c61f57ae/docs/specification.md), [hub d'exploitation](https://github.com/dorianb04/r4tcolisexpressRouge/blob/1b0d553c8e9e762c00076b01ced4c670c61f57ae/docs/exploitation.md) : exigences et états déclarés, pas preuve automatique d'exécution.
- Lecture `src/operations/main.py`, objets `src/parcel_core/database.py`, assistants `src/r4t_ai/workflow.py` et prompt Support : aucune équivalence entre ces primitives et les processus complets P06/P15/P22.
- Confirmation de la session suivi : pas de nouvelle preuve P06, seulement garde/contrôle apparent manuels ; chantier d'authentification distinct, non déployé lors de la réponse.
- Confirmation de la session IA : pas de parcours Support ou qualité complet. Révision poussée `6ea1515416b799756e71007ccfb6f18a928f21d3` annoncée pour APIM/Entra/FIC ; `/ai`, OBO distant et politique active non validés. Composition de preuves locale annoncée, sans readiness complète. Rapports attribués, non rejoués ici.
- Confirmation de la session chargement : main `48da9db90dcc06ec2cbd792164e5a3a75853a864`, 404 tests Python repo, 17 Playwright réussis/1 ignoré annoncés. Quatre tables `TransportSimulation*`, deux vues et lot fictif écrits/relus dans Fabric selon cette session ; pas de lecture live intégrée dans l'atelier déployé ni robot. Guide publié relu, tests/écritures non rejoués ici.
- Inventaire Azure direct, sans changement de compte, rôle ou ressource : APIM présente ; quatre Container Apps `Succeeded` avec l'image `mcr.microsoft.com/dotnet/samples:aspnetapp`. Aucune ne démontre les services métier du dépôt. Pas de nouvelle vérification des flux Fabric par cette session.

Les sources S1 à S7 ci-dessous conservent la provenance des photographies antérieures. **R1 prévaut pour les faits corrigés ; leurs anciennes absences cloud ne sont pas un état actuel.**

### S1 — Dépôt principal et analyse

- [Analyse métier initiale](analyse-metier-et-ia.md), [spécification](specification.md), [architecture](architecture.md), [règles saisonnières](regles-transport-saisonnier.md), brief et archives fournis.
- `origin/main` observé à `8480c08b8c6ba34630e87647fd7821f9865e1a5f` après récupération, sans fusion dans cette branche.
- Le [processus cible sur cette révision](https://github.com/dorianb04/r4tcolisexpressRouge/blob/8480c08b8c6ba34630e87647fd7821f9865e1a5f/docs/processus-metier-colis.md) indique explicitement ne pas décrire des fonctionnalités déjà implémentées.

### S2 — Changements des sessions et code

Les aperçus de changements ont été consultés pour les sessions « Suivi colis temps réel », « Dernières modifications », « Règles transport saisonnier » et « Détection des colis endommagés ». Les différences ne sont pas toutes fusionnées dans main ; les fichiers non suivis ne sont pas nécessairement représentés dans un aperçu de branche.

- Branche IA `noelmors-microsoft-dernieres-modifications`, tête observée `f64d20a733b897f7615a2ea52ffd48fd5bd5ec11`. Fonctionnalités principales dans `de9d4ecac97cff2d90dbaf8f151bc125b120a4da` et `fa43d8d`.
- Branche suivi `noelmors-microsoft-suivi-colis-temps-reel`, tête observée `05a504be0cb0262c3ed2b9f9d192a1ba8909bd57` intégrant le socle IA/APIM ; nouveau code opérations encore non commité selon la session.
- Le nom « Détection des colis endommagés » ne prouve pas une détection IA : l'aperçu observé portait sur de la documentation et de la passation d'architecture.

### S3 — Chantier suivi / opérations

**Mise à jour du 16/12/2026 à 00 h 18 :** la session propriétaire rapporte la publication sur `main` de l'implémentation `3bbc2f7`, puis de la révision `0391e164b8c89a312bd23053ec0f9d12dba2cb28`. La récupération de `main` et la lecture du [guide technique à cette révision](https://github.com/dorianb04/r4tcolisexpressRouge/blob/0391e164b8c89a312bd23053ec0f9d12dba2cb28/docs/architecture-technique-colis.md) ont confirmé la publication et les limites documentées. Cette mise à jour remplace le constat initial « aucun test fonctionnel encore exécuté ».

Operations, Tracking et Mobility séparés, portails à six rôles, garde/contrôles/transferts, photos privées, simulation GPS/retards, rappels et retours approuvés sont codés. La session rapporte **291 tests Python, dont 21 cas métier**, ainsi que 13 tests Terraform socle et un test Entra réussis. Parcours navigateur locaux rapportés : réception/contrôle/sortie, chargement/livraison avec photo décodée, bouchon et alerte, rappel avec livraison refusée puis retour approuvé/prouvé, client limité à son colis sans action opérationnelle. Ces tests n'ont pas été rejoués dans cette session.

**Limites maintenues :** aucun déploiement métier Azure/Fabric effectué par ce chantier, aucune connexion Entra réelle, aucun trajet Maps réel ni ingestion Eventhouse vérifiés. Aucune optimisation multi-arrêts annoncée. Le résultat CI des images n'était pas confirmé lors du message ; ne pas en déduire une validation. Des parcours E2E locaux existent désormais : le maintien de V concerne l'incomplétude du processus et des intégrations, pas l'absence de toute démonstration locale de bout en bout.

### S4 — Chantier IA et gouvernance

État communiqué par la session propriétaire et corroboré par la lecture des documents de sa branche :

- [Périmètre et limites IA](https://github.com/dorianb04/r4tcolisexpressRouge/blob/de9d4ecac97cff2d90dbaf8f151bc125b120a4da/docs/ia-nora.md) ;
- [Registre des paramètres](https://github.com/dorianb04/r4tcolisexpressRouge/blob/de9d4ecac97cff2d90dbaf8f151bc125b120a4da/docs/registre-parametres.md) ;
- modules `src/r4t_ai/`, adaptateur et tests présents dans l'aperçu de changements.

La session rapporte un corpus Search de six sources / 176 chunks et des essais fictifs réussis pour le brouillon support avec garde/audit et l'explication d'incident. Ces essais n'exécutent aucun remboursement, envoi ni replanification métier. Les 46 mails étiquetés ne sont pas évalués. Le registre est hébergé, mais les fonctions/SQL authentifiés, les rôles et l'activation initiale ne sont pas validés. Les contrôles hors ligne ne lèvent pas ces limites.

**U1 — Correction utilisateur du 16/12 à 00 h 25 : la brique Réclamations support n'est pas testée.** Ce constat prévaut pour le statut du processus 15. Le rapport antérieur reste attribué à sa source et limité aux essais techniques annoncés ; il ne justifie plus une couleur « brique testée » pour le support. Son parcours métier reste à tester.

### S5 — Chargement saisonnier, historique et remplacement R1

État initial communiqué : prototype React/FastAPI local, persistance SQLite, sélection saisonnière et placement 3D ; alors non commité. **Constat remplacé par R1 : code publié et écritures Fabric de simulation rapportées.** Le prototype n'est toujours pas une exécution physique.

**Mise à jour du 16/12/2026 à 00 h 08, rapportée par la session propriétaire :** les quatre défauts précédemment reproduits sont corrigés dans le prototype `seasonal-draft-0.2` : dernier départ utile fondé sur la prochaine présentation explicitement confirmée, accessibilité au déchargement par arrêt, réservation unique globale des colis entre plans et budget cumulé dépôt/jour. Un panneau pédagogique présente ces quatre contrôles et des lots distincts permettent de démontrer les conflits.

La session rapporte **97 tests pytest et 12 parcours Playwright ordinateur/mobile réussis** ; ils n'ont pas été rejoués ici. Les changements restent non commités sur `noelmors-microsoft-regles-transport-saisonnier`. Ne plus présenter ces quatre défauts comme non traités dans le code courant. Le processus reste **partiel** : aucun déploiement Azure, raccordement actif aux commandes Fabric, calcul routier ou robot réel ; SLA toujours conditionnel.

### S6 — Avaries et inspection

L'aperçu de la session de ce nom ne suffit pas à démontrer une inspection physique ou une vision automatisée. Aucune capacité de ce type n'est colorée comme réalisée sur cette seule base.

### S7 — Lectures initiales Azure et Fabric, historique

Lectures effectuées en mode consultation sur le périmètre du hackathon, sans modifier la souscription active ni déployer de ressource :

- inventaire du groupe `rg-dev-swc-r4t-clxp-0f36` : capacité Fabric, compte Foundry/projet, Search, registre de conteneurs, environnement Container Apps, stockage, identités et supervision présents ;
- `az containerapp list` sur ce groupe : **liste vide** ; aucun service métier Container Apps confirmé ;
- inventaire ARM : **aucune ressource APIM dans ce groupe** à cette minute ;
- déploiements du compte Foundry : `decision`, `embeddings`, `llm` en état `Succeeded` ; cela ne prouve pas une intégration métier fonctionnelle ;
- API Fabric, liste des éléments du workspace hackathon : base colis, AppBackend du registre, base distincte du registre et UserDataFunction présents.

Le détail Search/agents et les essais de bout de brique sont rapportés par S4 ; ils n'ont pas tous été rejoués dans cette session. La présence d'un AppBackend et d'une fonction ne démontre ni l'authentification applicative ni une lecture/écriture SQL autorisée.

## Décision suggérée

**Relire les fiches et choisir un périmètre avant les prochains agents d'implémentation.** Réseau/CO₂ est maintenant un candidat explicite : commencer par calculateur déterministe, hypothèses visibles et comparaison à service constant. Consolider en parallèle les chantiers déjà engagés sans présenter leurs primitives comme des processus terminés.

## Régénération

Le JSON porte les statuts et preuves ; `python tools\generer_matrice_processus.py` régénère SVG et draw.io sans modifier ces preuves. Le PNG est un rendu du SVG avec Edge headless, sur fond blanc, fenêtre 1420 × 1460. Mettre à jour la notice et les fiches si le périmètre change ; une nouvelle spec seule ne justifie jamais un passage en bleu ou vert.
