# Référentiel MOA/MOE des 24 processus Box Radar

> Version 0.1 — 16 décembre 2026 — **Brouillon de conception à valider**, pas un constat de livraison.
>
> Demande : revoir tous les parcours et leurs règles avant de choisir de nouvelles implémentations. Aucun nouvel agent d'implémentation n'est lancé par ce dossier.

## 1. Objet et autorité

Le dossier décrit la **cible fonctionnelle et technique** de chaque processus de l'[analyse métier](../analyse-metier-et-ia.md). Il complète, sans les remplacer, la spécification du démonstrateur et ses identifiants FR/DEC/AC existants. Un processus nécessaire au transporteur n'est pas forcément un objectif de ce hackathon.

La MOA définit le résultat, les règles, les responsabilités et la recette ; la MOE propose les données, interfaces, contrôles et modes de défaillance. Les rôles indiqués sont des **fonctions métier proposées**, pas des nominations de personnes ni une modification du [RACI du projet](https://github.com/dorianb04/r4tcolisexpressRouge/blob/1b0d553c8e9e762c00076b01ced4c670c61f57ae/docs/raci.md).

**Sources historiques de la conception :** lecture générale d'`origin/main` à `1b0d553c8e9e762c00076b01ced4c670c61f57ae`, puis récupération de `48da9db90dcc06ec2cbd792164e5a3a75853a864` pour le chargement, documents déjà présents sur cette branche et rapports des sessions explicitement attribués. L'inventaire Azure de cette première revue trouvait quatre Container Apps avec l'image d'exemple `mcr.microsoft.com/dotnet/samples:aspnetapp`, ainsi qu'une ressource APIM. C'est une photographie historique, pas l'état courant du cloud. La notice de matrice possède sa propre date de preuve.

**Actualisation bornée du 16 décembre, après publication du candidat `bce347f3477191a122b08b26b3e6ebd1e98ce706` sur main, rapportée à 08:13 par l'intégrateur :** les constats P06/P08/P15/P16/P22/P23 ci-dessous remplacent leurs anciens statuts. La revue MOA/MOE statique portait sur `b5a60f3595ac067e869aceaff102677209849344` ; le raccordement P23 aux portails dev a été ajouté ensuite. Cette actualisation ne prouve ni l'application des images Azure ni une recette cloud. Les autres constats restent ceux de la conception initiale. Le suivi vivant et les preuves de révision appliquée restent dans [le hub d'exploitation](../exploitation.md), sans second backlog ici.

Les éléments « E » des fiches sont des **exigences déjà écrites**, pas nécessairement approuvées ou réalisées. « T » désigne une proposition de cible nouvelle ; « A » une décision à arbitrer. Les valeurs de contrats, plafonds, délais et facteurs d'émission non validées ne deviennent jamais des paramètres de production par simple présence dans ce dossier.

## 2. Lecture et navigation

Lire d'abord les [contrats communs, droits, exigences non fonctionnelles et arbitrages](socle-commun.md). Ils s'appliquent aux 24 fiches et ne sont pas répétés intégralement.

| ID | Processus et spécification | Constat de réalisation, pas statut de projet |
|---|---|---|
| P01 | [Prospection et comptes](01-commercial.md#p01) | Pas de parcours augmenté identifié |
| P02 | [Tarification et devis](01-commercial.md#p02) | Moteur de devis non démontré |
| P03 | [Promesse réalisable](01-commercial.md#p03) | Calcul avant engagement non démontré |
| P04 | [Commande et expédition](01-commercial.md#p04) | Legacy fourni ; nouveau parcours non démontré |
| P05 | [Planification des enlèvements](02-entrepot.md#p05) | Planificateur non démontré |
| P06 | [Réception et contrôle](02-entrepot.md#p06) | Rapprochement attendu/reçu et instantané de clôture codés ; contrôle physique complet hors incrément |
| P07 | [Tri et stockage](02-entrepot.md#p07) | Moteur d'emplacements non démontré |
| P08 | [Chargement des véhicules](02-entrepot.md#p08) | Atelier et estimation CO₂ codés ; simulation, pas chargement réel |
| P09 | [Tournées et transferts](03-acheminement.md#p09) | Transferts et trajets simulés locaux ; optimisation complète absente |
| P10 | [Remise au premier passage](03-acheminement.md#p10) | Gestes et preuves locaux ; choix destinataire à compléter |
| P11 | [Gestion des imprévus](03-acheminement.md#p11) | Briques consultatives et simulations ; chaîne intégrée à compléter |
| P12 | [Retours et refus](03-acheminement.md#p12) | Rappel/retour partiels locaux |
| P13 | [International et partenaires](03-acheminement.md#p13) | Documentation, pas orchestration démontrée |
| P14 | [Suivi proactif](04-relation-client.md#p14) | Projection et alertes locales partielles |
| P15 | [Réclamations support](04-relation-client.md#p15) | Dossier de retard, instruction et clôture factuelle conditionnée codés ; support tous motifs non couvert |
| P16 | [Indemnisation](04-relation-client.md#p16) | Avis financier consultatif codé ; aucune décision de paiement ni exécution financière |
| P17 | [Prévision et capacité](05-pilotage.md#p17) | Prévision validée non démontrée |
| P18 | [Maintenance flotte](05-pilotage.md#p18) | Processus augmenté non démontré |
| P19 | [Achats et sous-traitance](05-pilotage.md#p19) | Processus augmenté non démontré |
| P20 | [Planning RH et formation](05-pilotage.md#p20) | Processus augmenté non démontré |
| P21 | [Facturation et finance](05-pilotage.md#p21) | Processus augmenté non démontré |
| P22 | [Qualité et conformité](06-qualite-si.md#p22) | Dossier d'écart, action et contrôle distinct codés ; conformité réglementaire non démontrée |
| P23 | [Stratégie réseau et CO₂](23-reseau-co2.md#p23) | Comparateur synthétique codé dans le portail local/dev ; aucun changement réel du réseau |
| P24 | [SI, données et gouvernance](06-qualite-si.md#p24) | Socle et contrôles partiels ; intégrations métier non prouvées |

Chaque fiche comporte finalité, responsabilités, déclencheur, entrée/sortie, parcours, états, règles, exigences avec recette, données/interfaces, limites de l'IA, indicateurs, premier incrément et décisions ouvertes. Les critères décrivent la **cible à recetter** : la présence de tests dédiés ne valide pas toute la fiche.

### Distinguer codé, testé, déployé et vérifié

« Codé » décrit une fonction présente dans la source ; « testé localement » qualifie une exécution identifiée, pas la seule existence d'un test. « Déployé » exige la révision et les images réellement appliquées ; « vérifié » exige en plus un parcours autorisé réussi avec les dépendances réelles. Un build ACR ou un `/healthz` réussi ne suffit pas.

| Processus | Preuve de code ou de test ciblée | Portée des essais disponibles |
|---|---|---|
| P06 | `src/operations/receipts.py` ; `tests/unit/test_receipt_manifests.py` | Rapprochement et clôture figée exercés localement ; aucune conformité physique déduite |
| P08 | `src/api/app/planner.py`, `store.py` ; `src/terrain/src/CarbonPanel.tsx` | Essais Atelier/CO₂ rapportés par leur propriétaire ; simulation et hypothèses, pas exécution terrain |
| P15 | `src/operations/claims.py` ; `tests/unit/test_claim_cases.py` | Cycle humain de retard exercé localement ; pas recette des canaux externes ni du corpus historique |
| P16 | `src/operations/claim_advisory.py` ; `tests/unit/test_claim_advisory.py` | Avis incomplet/conditionnel exercé localement ; aucun paiement |
| P22 | `src/operations/quality.py` ; `tests/unit/test_quality_cases.py` | Action et vérification distinctes exercées localement ; pas de certification ni de levée de blocage |
| P23 | `src/r4t_network` ; `tests/unit/test_network_{calculator,routes}.py` | Calcul local exercé ; raccordement local/dev : 72 tests ciblés et 9 contrôles DOM Edge, avec HTTP simulé dans le harnais navigateur |

**Déployé / vérifié en ligne : non attestés ici pour ces incréments à cette photographie.** Les essais locaux précèdent ou isolent des parties de la consolidation ; ils ne valent pas exécution de la suite sur les images communes appliquées. Les créations de tables ou les imports Fabric rapportés ne changent pas ce statut. Le hub d'exploitation conserve les preuves ultérieures sans réécrire ces résultats.

## 3. Identifiants et traçabilité

Les nouvelles familles sont qualifiées par processus pour ne pas entrer en collision avec la spécification existante :

- `BG-Pxx-001` : objectif métier de la fiche ;
- `RG-Pxx-nnn` : règle de gestion, marquée E, T ou A ;
- `FR-Pxx-nnn` : exigence observable ;
- `AC-Pxx-nnn` : critère de recette en « Étant donné / Quand / Alors » ;
- `NFR-Cnn` et `RG-Cnn` : exigences et règles communes.

Chaque ligne FR référence ses règles et son critère AC. Toutes les FR d'une fiche servent son BG. La table de recette n'est pas exhaustive : les exigences transverses ajoutent les contrôles d'accès, concurrence, reprise et traçabilité.

Les parcours se passent des identifiants stables, pas des copies libres : demande P01 → devis P02 → option P03 → commande P04 → opérations P05 à P13 → suivi P14 → dossier P15 → décision financière P16/P21. P22 suit les écarts transverses ; P17 et P23 fournissent des propositions, jamais des mouvements physiques.

## 4. Parcours transverses à recetter

| Parcours | Enchaînement et résultat attendu |
|---|---|
| J01 — Envoi normal | P02/P03/P04 → P05/P06/P07/P08/P09/P10 → P14. Une promesse initiale conservée et une remise prouvée, pas seulement un statut « livré ». |
| J02 — Anomalie à réception | P06 → P22 → P07/P08. Colis identifié, garde confirmée si prise physique, mise à l'écart suivie, sortie interdite jusqu'à décision autorisée. |
| J03 — Départ sous contrainte | P17 → P08/P09 → P14. Un plan réalisable ou un arbitrage explicitement bloqué ; aucun colis oublié parce qu'il rapporte moins. |
| J04 — Perturbation | P11 → P09 → P14/P10. Faits diffusés, alternative approuvée puis exécution confirmée ; une explication IA ne vaut pas exécution. |
| J05 — Refus et retour | P10 → P12 → P06 → P14. La remise initiale reste échouée ; le retour possède sa propre destination et sa preuve. |
| J06 — Réclamation de retard | P14 → P15 → P16 → P21 → P15. Un calcul justifié, une décision autorisée, une exécution rapprochée et une réponse traçable, ou un dossier humain complet. |
| J07 — Rappel après livraison | P11/P22 → P12/P15. L'événement livré n'est pas effacé ; le contact et la récupération restent à confirmer. |
| J08 — Flux international | P04 → P13 → P09/P14/P15. Passage partenaire confirmé ; absence de réponse douanière non transformée en autorisation. |
| J09 — Décision réseau bas carbone | P17 → P23 → décision humaine → proposition P19/P09. Même demande, mêmes contraintes, kilomètres et émissions recalculables ; aucun changement réel du réseau. |

### Recette bornée pour un petit parcours complet

Le fil de démonstration est **réception → faits/preuves → instruction → revue distincte → réponse factuelle confirmée OU transmission humaine avec responsable et échéance**. Il ne prétend pas réaliser tout J06 ni son volet financier.

| Étape | Observation à montrer sur la révision réellement appliquée |
|---|---|
| Réception | Ouvrir un dossier synthétique autorisé dont la réception puis la livraison tardive sont déjà tracées. Montrer les événements existants et, si disponible, le rapprochement du manifeste ; ne pas réceptionner artificiellement un colis déjà livré pour jouer le scénario. |
| Faits et preuves | Distinguer échéance contractuelle, fait de livraison et preuve accessible au bon profil. Absence de preuve ou information contradictoire : manque explicite, pas de résolution inventée. |
| Instruction | Le demandeur ouvre la réclamation de retard ; Support affecte le traitement avec responsable et échéance, puis prépare les faits et la réponse. |
| Revue distincte | Un autre acteur autorisé examine ; toute modification des faits doit empêcher de réutiliser une approbation devenue périmée. |
| Issue confirmée | Communiquer dans le canal simulé, recueillir la confirmation du demandeur et ne clore que le volet factuel lorsque ses garde-fous sont satisfaits. Sinon montrer un dossier humain exploitable, ses pièces manquantes, son responsable et son échéance, sans le présenter comme résolu. |

Un résultat P16 reste un **avis**, éventuellement incomplet ou conditionnel : ni accord, ni facture, ni ordre de paiement, ni remboursement réalisé. La clôture factuelle P15 n'éteint pas l'instruction financière. Si aucun dossier ne permet cette recette, consigner le prérequis manquant plutôt que déclarer le parcours validé. Atelier/CO₂ et P23 sont des compléments du récit, pas des prérequis à la clôture du dossier.

**Mesure support : AC-035 non évalué.** `src/r4t_ai/replay.py`, `replay_claims`, retourne `ac035_evaluated=False` et limite son périmètre à la classification des motifs. Ni ce replay ni des exemples synthétiques ne démontrent le traitement complet des 46 réclamations historiques, le délai de moins d'une minute ou 30 % de traitement autonome. Les résultats d'AC-011 restent distincts et ne sont pas attestés par ce dossier.

## 5. Arbitrage proposé pour la suite

**P23 est un bon candidat de récit pour le jury**, pas une preuve d'intérêt effectivement exprimé par celui-ci. Le premier incrément proposé est un **comparateur de scénarios réseau sur données fictives, à demande constante, sous contraintes de service**, et non un bilan carbone certifié ou un optimiseur industriel.

Le périmètre complet réseau/CO₂ relève d'un pari de transformation, tandis qu'une démonstration bornée réutilise référentiels colis, dépôts et véhicules. Elle exige néanmoins des distances, des facteurs sourcés/versionnés et un scénario de référence. Elle ne dépend pas du déploiement des autres agents si elle utilise un instantané fictif explicite.

Le comparateur borné a depuis été codé ; cela ne valide pas toute la cible stratégique décrite ici. Toute extension reste à arbitrer. Le suivi opérationnel reste dans `docs/exploitation.md` sur main ; ce dossier n'ouvre pas un second backlog et n'attribue aucune tâche aux sessions en cours.
