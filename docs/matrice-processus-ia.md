# R4T — Matrice des processus : impact, effort et réalisation

> Revue du 16 décembre 2026 à 03 h 33 +01:00 (R2), sur `main` à `9d4f520e1f460653c33f55c6402dad0fa3559d67`, intégré et testé localement. Les constats cloud récents sont attribués au bilan de reprise, sans nouvelle lecture Azure ici. Photographie, pas suivi en temps réel ; cette mise à jour reste locale.
>
> **06 = partiel à recetter ; 15 = demande initiale sans cycle résolu validé ; 16 = bibliothèque contractuelle testée, non intégrée au circuit complet ; 22 = parcours qualité non démontré.** Une primitive ou un chantier en cours n'est pas un processus livré.
>
> Les **24 processus disposent désormais d'une spécification cible en brouillon**, avec règles et recette. Rédigé ne signifie ni approuvé ni implémenté.

![Matrice des 24 processus métier : impact et effort, maturité hackathon et recommandations](images/matrice-processus-ia.svg)

**[Lire les 24 fiches MOA/MOE](specifications-metier/README.md)** · **[Fiche réseau/CO₂](specifications-metier/23-reseau-co2.md)** · [Source draw.io](matrice-processus-ia.drawio) · [PNG](images/matrice-processus-ia.png) · [SVG](images/matrice-processus-ia.svg) · [Données et preuves](matrice-processus-ia.json) · [Analyse initiale](analyse-metier-et-ia.md)

## Comment lire la matrice

Les quatre quadrants adaptent le principe d'une matrice marketing sans reprendre la BCG : nous ne disposons ni de parts de marché ni de rentabilité par processus pour parler de « vaches à lait » ou de « poids morts ».

- **Leviers immédiats** : impact métier potentiel élevé, refonte relativement limitée si les dépendances sont disponibles.
- **Paris de transformation** : impact élevé, mais changements plus structurants dans l'exécution, les données ou l'organisation.
- **Gains de confort** : améliorations plus circonscrites et accessibles.
- **Chantiers à cibler** : travaux structurants dont le bénéfice est moins directement différenciant pour la crise décrite chez R4T.

**L'axe horizontal représente un effort relatif de refonte et d'intégration, pas un nombre de jours.** Il tient compte des données, interfaces, changements opérationnels et équipements nécessaires. Le classement porte sur un premier périmètre métier utile, pas sur l'industrialisation exhaustive ni sur le seul temps restant de hackathon. L'impact vertical combine promesses tenues, remises réussies, coûts évités et confiance. Ce sont des jugements qualitatifs proposés, non des mesures ou des devis. L'ordre des cartes dans un quadrant ne constitue pas un classement supplémentaire.

### Fond de couleur : état constaté

| Code | Fond | Signification et limite |
|---|---|---|
| **I** | Vert | Parcours complet vérifié sur le périmètre annoncé et ses intégrations nécessaires. **Aucun à cet instant.** N'interdit pas de reconnaître un E2E local borné. |
| **V** | Bleu | Sous-parcours métier exercé : le processus reste **partiel**, souvent local. Pas une couleur « terminé ». |
| **C** | Ambre | Code partiel ou gestes adjacents présents, mais processus métier à construire/recetter. Ne prouve pas qu'une session y travaille actuellement. |
| **N** | Gris | Parcours métier augmenté non démontré dans le périmètre examiné. Peut être spécifié, exister en legacy ou bénéficier de primitives techniques adjacentes. Pas une preuve d'absence universelle. |

**Bilan R2 : 0 parcours complet vérifié, 7 sous-parcours exercés, 3 partiels à recetter (06, 15 et 16), 14 parcours non démontrés.** Ces nombres décrivent la preuve disponible, pas un pourcentage d'avancement. Les 24 fiches de spécification restent des brouillons à valider ; elles n'améliorent pas automatiquement la couleur de réalisation.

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
| **15 — Réclamations · P1** | Assistants et demande initiale persistée, mais **cycle d'instruction/résolution non livré**, pas simplement un test à lancer. | Incrément fictif de retard délégué dans la nuit : dossier, responsabilité, enquête, réponse et clôture encadrée. En cours ne vaut pas livré. Les 46 mails non accessibles restent hors évaluation. |
| **08 — Chargement · P1** | Prototype publié, géométrie et réservations réutilisables ; tables Fabric de simulation rapportées. | Valider le branchement des données et la frontière avec les gestes Operations ; pas de robot ou mouvement réel, pas d'atelier cloud prouvé. |
| **16 — Indemnisation · P2** | Bibliothèque contractuelle déterministe désormais présente et testée. | Relier aux prix, profils, dates et preuves fiables, puis aux validations. Le circuit complet n'est pas livré ; un LLM ne calcule pas le contrat et ne rembourse pas seul. |
| **03 — Promesse réalisable · P2** | Plus forte rupture commerciale : promettre ce que le réseau peut exécuter. | Comparer des options réalisables avant acceptation, après fiabilisation des capacités et des calendriers. Ce n'est pas un « quick win » sans ces prérequis. |
| **23 — Réseau/CO₂ · P1** | Candidat de récit à impact service/coût/environnement ; intérêt du jury supposé, pas confirmé. | Comparateur synthétique délégué dans la nuit, à demande constante, facteurs et distances versionnés. Pas encore livré/recetté à R2 ; pas de bilan certifié ou gain réel revendiqué. |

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
| 06 | Réception et contrôle | **C** | Gestes manuels, photo et avis DamageVision soumis à confirmation ; pas de rapprochement exhaustif, mesures, quarantaine ou levée autoritative. |
| 07 | Tri et stockage | N | Pas de moteur de tri ni d'emplacements WMS démontré. |
| 08 | Chargement des véhicules | V · P1 | Prototype 3D publié sur main ; écriture/relecture Fabric de simulation rapportée. Pas d'atelier déployé ni de commande robot/métier. |
| 09 | Tournées et transferts | V | Transferts, simulation GPS/ETA et propositions testés localement ; pas d'optimisation multi-arrêts, de trajet Maps réel ni d'Eventhouse vérifiés. |
| 10 | Livraison / premier passage | V · P1 | Chargement/livraison avec photo décodée exercés localement ; pas de gain réel au premier passage mesuré. |
| 11 | Gestion des imprévus | V · P1 | Qualification/explication IA exercées ; aucune action de replanification métier exécutée démontrée. |
| 12 | Retours et refus | V | Rappel, livraison refusée et retour approuvé/prouvé exercés localement ; pas de collecte optimisée démontrée. |
| 13 | International et partenaires | N | Références documentaires présentes, pas de chaîne internationale automatisée démontrée. |
| 14 | Suivi proactif | V · P1 | Portail à six rôles, filtrage client et alerte après bouchon simulé exercés localement ; cloud et Entra réel non vérifiés. |
| 15 | Réclamations et support | C · P1 | Assistants et demande de retard initiale avec événement/outbox. **Pas encore de cycle d'instruction/résolution validé** ; un enfant en cours n'est pas une preuve de livraison. |
| 16 | Indemnisation et sinistres | **C · P2** | Bibliothèque délais/indemnités/exclusions testée, non branchée au circuit complet ; pas de versement ni rapprochement. |
| 17 | Prévision de demande et capacité | N | La sélection saisonnière ne constitue pas une prévision de demande validée. |
| 18 | Maintenance de flotte | N | Pas de maintenance prédictive démontrée. |
| 19 | Achats et sous-traitance | N | Pas de mobilisation automatique de capacités partenaires démontrée. |
| 20 | Planning RH et formation | N | Pas de processus RH augmenté identifié ; pas de profilage de chauffeurs à introduire. |
| 21 | Facturation et finance | N | Budgets cloud/simulation ne prouvent ni facturation ni marge métier réelle. |
| 22 | Qualité et conformité | **N** | Audit IA ≠ processus qualité. Pas de chaîne écart/action corrective/efficacité/clôture démontrée. |
| 23 | Stratégie réseau et environnement | **N · P1** | Spécification de comparateur proposée ; aucun calcul réseau/carbone implémenté. |
| 24 | SI, données et gouvernance | V | Socle partiel ; publication API IA rapportée par le bilan, readiness 503 historique. API métier non déployées, ARM/ACR 403, CD désactivée. Restauration non exercée. |

## Sources et niveau de preuve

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
