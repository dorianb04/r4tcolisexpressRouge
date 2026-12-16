# Référentiel MOA/MOE des 24 processus R4T

> Version 0.1 — 16 décembre 2026 — **Brouillon de conception à valider**, pas un constat de livraison.
>
> Demande : revoir tous les parcours et leurs règles avant de choisir de nouvelles implémentations. Aucun nouvel agent d'implémentation n'est lancé par ce dossier.

## 1. Objet et autorité

Le dossier décrit la **cible fonctionnelle et technique** de chaque processus de l'[analyse métier](../analyse-metier-et-ia.md). Il complète, sans les remplacer, la spécification du démonstrateur et ses identifiants FR/DEC/AC existants. Un processus nécessaire au transporteur n'est pas forcément un objectif de ce hackathon.

La MOA définit le résultat, les règles, les responsabilités et la recette ; la MOE propose les données, interfaces, contrôles et modes de défaillance. Les rôles indiqués sont des **fonctions métier proposées**, pas des nominations de personnes ni une modification du [RACI du projet](https://github.com/dorianb04/r4tcolisexpressRouge/blob/1b0d553c8e9e762c00076b01ced4c670c61f57ae/docs/raci.md).

**Sources figées pour cette revue :** lecture générale d'`origin/main` à `1b0d553c8e9e762c00076b01ced4c670c61f57ae`, puis récupération de `48da9db90dcc06ec2cbd792164e5a3a75853a864` pour le chargement, documents déjà présents sur cette branche et rapports des sessions explicitement attribués. La lecture Azure du 16 décembre confirme quatre Container Apps avec l'image d'exemple `mcr.microsoft.com/dotnet/samples:aspnetapp`, ainsi qu'une ressource APIM. Cela ne démontre aucun parcours métier cloud. Le détail de preuve et les couleurs sont dans la [notice de matrice](../matrice-processus-ia.md).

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
| P06 | [Réception et contrôle](02-entrepot.md#p06) | **Partiel : gestes manuels codés, recette du processus absente** |
| P07 | [Tri et stockage](02-entrepot.md#p07) | Moteur d'emplacements non démontré |
| P08 | [Chargement des véhicules](02-entrepot.md#p08) | Prototype local publié ; simulation, pas chargement réel |
| P09 | [Tournées et transferts](03-acheminement.md#p09) | Transferts et trajets simulés locaux ; optimisation complète absente |
| P10 | [Remise au premier passage](03-acheminement.md#p10) | Gestes et preuves locaux ; choix destinataire à compléter |
| P11 | [Gestion des imprévus](03-acheminement.md#p11) | Briques consultatives et simulations ; chaîne intégrée à compléter |
| P12 | [Retours et refus](03-acheminement.md#p12) | Rappel/retour partiels locaux |
| P13 | [International et partenaires](03-acheminement.md#p13) | Documentation, pas orchestration démontrée |
| P14 | [Suivi proactif](04-relation-client.md#p14) | Projection et alertes locales partielles |
| P15 | [Réclamations support](04-relation-client.md#p15) | **Assistants codés ; processus de dossier non implémenté/validé** |
| P16 | [Indemnisation](04-relation-client.md#p16) | Pas de circuit complet ; exposition SLA de simulation distincte |
| P17 | [Prévision et capacité](05-pilotage.md#p17) | Prévision validée non démontrée |
| P18 | [Maintenance flotte](05-pilotage.md#p18) | Processus augmenté non démontré |
| P19 | [Achats et sous-traitance](05-pilotage.md#p19) | Processus augmenté non démontré |
| P20 | [Planning RH et formation](05-pilotage.md#p20) | Processus augmenté non démontré |
| P21 | [Facturation et finance](05-pilotage.md#p21) | Processus augmenté non démontré |
| P22 | [Qualité et conformité](06-qualite-si.md#p22) | **Pas de processus qualité démontré ; audit IA seulement adjacent** |
| P23 | [Stratégie réseau et CO₂](23-reseau-co2.md#p23) | **Candidat de démonstration ; non implémenté** |
| P24 | [SI, données et gouvernance](06-qualite-si.md#p24) | Socle et contrôles partiels ; intégrations métier non prouvées |

Chaque fiche comporte finalité, responsabilités, déclencheur, entrée/sortie, parcours, états, règles, exigences avec recette, données/interfaces, limites de l'IA, indicateurs, premier incrément et décisions ouvertes. Les tests décrits sont des **tests à construire**, pas des tests exécutés.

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

## 5. Arbitrage proposé pour la suite

**P23 est un bon candidat de récit pour le jury**, pas une preuve d'intérêt effectivement exprimé par celui-ci. Le premier incrément proposé est un **comparateur de scénarios réseau sur données fictives, à demande constante, sous contraintes de service**, et non un bilan carbone certifié ou un optimiseur industriel.

Le périmètre complet réseau/CO₂ relève d'un pari de transformation, tandis qu'une démonstration bornée réutilise référentiels colis, dépôts et véhicules. Elle exige néanmoins des distances, des facteurs sourcés/versionnés et un scénario de référence. Elle ne dépend pas du déploiement des autres agents si elle utilise un instantané fictif explicite.

La sélection effective, les délégations et les actions seront décidées après relecture. Le suivi opérationnel reste dans `docs/exploitation.md` sur main ; ce dossier n'ouvre pas un second backlog et n'attribue aucune tâche aux sessions en cours.
