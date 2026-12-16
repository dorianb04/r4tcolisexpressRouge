# Box Radar — Analyse métier et potentiel de réinvention par l'IA

> Analyse du dépôt au 15 décembre 2026. Document de réflexion stratégique : les pistes proposées ne constituent ni des fonctionnalités livrées ni des gains démontrés.

**Vue de synthèse :** [matrice impact × effort et réalisation hackathon](matrice-processus-ia.md), avec statut par processus, recommandations et [source draw.io modifiable](matrice-processus-ia.drawio).

**Complément du 16 décembre :** [24 fiches de spécification MOA/MOE](specifications-metier/README.md), avec règles, parcours, exceptions, données, interfaces et recette. Ce sont des brouillons cibles, pas des réalisations. [Réseau et CO₂](specifications-metier/23-reseau-co2.md) est détaillé comme prochain candidat à valider.

## 1. Ce que fait la société

**Box Radar est un transporteur de colis dont le principal enjeu est de passer d'une logistique réactive à une logistique capable d'anticiper et de tenir ses engagements. La rupture par l'IA ne serait pas un meilleur chatbot : ce serait une entreprise qui résout les problèmes avant que ses clients les subissent.**

L'analyse porte sur la structure du dépôt, le brief, les documents métier et techniques, le modèle SQL et les archives. **Il s'agit d'une entreprise fictive de hackathon** : les données ne permettent pas de conclure sur une société réelle. Les statuts Word sont protégés et n'ont pas pu être exploités ; les exécutables fournis n'ont pas été lancés.

### Son activité et ses clients

L'entreprise organise l'acheminement de colis depuis l'expéditeur jusqu'au destinataire :

**Commande → enlèvement → entrepôt → tri → chargement → transport → livraison → éventuel retour ou litige.**

Le jeu de données couvre plusieurs marchés :

| Marché | Besoin |
|---|---|
| **B2B** — entreprise vers entreprise | Approvisionnements, fournitures et livraisons professionnelles. |
| **B2C** — entreprise vers particulier | Livraison de commandes, notamment de commerce en ligne. |
| **C2C** — particulier vers particulier | Envois ponctuels, cadeaux, échanges entre particuliers. |
| **Colis volumineux** | Gestion de contraintes supplémentaires de dimensions et de chargement. |
| **International** | Acheminement transfrontalier et coordination de partenaires. |

Le réseau représenté comprend **six entrepôts** — Paris, Lyon, Marseille, Tours, Bourges et Issy-les-Moulineaux — et **22 camionnettes Renault Master**. Le jeu fourni contient **4 302 colis et 14 776 événements**. Ce sont les dimensions du démonstrateur, pas une mesure de l'activité annuelle.

### Son modèle économique

La lecture économique naturelle est celle d'une entreprise qui facture un service de transport, mais dont la rentabilité dépend surtout de sa capacité à **livrer correctement dès le premier passage**.

La marge se dégrade avec les kilomètres inutiles, les chargements inefficaces, les nouvelles présentations, les pertes, les avaries, les sollicitations du support et les indemnisations.

**Elle transporte donc deux choses : un objet physique et une promesse client.** Le dépôt montre que la seconde est aujourd'hui mal reliée à l'exécution de la première.

### Ses difficultés

Le [brief](../Hackathon202612-BriefParticipants.pdf) décrit des résultats financiers dégradés, des retards, des itinéraires mal optimisés et des informations dispersées, avec une forte dépendance au mail et au téléphone.

La [spécification](specification.md) rapporte notamment, sur le jeu fictif :

- **472 colis non encore pris en charge**, dont 276 depuis plus de 24 heures ;
- **283 colis déclarés perdus** ;
- des tables de tournées, chauffeurs, tentatives et preuves de livraison présentes, mais vides ;
- des informations insuffisantes pour appliquer correctement certains engagements et remboursements.

Ces constats documentés ne constituent pas un audit de production. Ils révèlent néanmoins le problème central : **Box Radar enregistre des statuts, mais ne dispose pas encore d'une chaîne opérationnelle suffisamment prouvée pour piloter ses engagements.**

Le dépôt propose déjà une **tour de contrôle des décisions**, associant suivi, preuves, optimisation et agents. C'est une cible décrite dans les documents ; sa présence ne prouve pas qu'elle fonctionne déjà de bout en bout.

## 2. Les processus métier et leur potentiel de réinvention

La cartographie suivante distingue les processus visibles dans le dépôt de ceux normalement nécessaires à une entreprise de ce type. Les fonctions support sont notamment moins documentées.

**Lecture du potentiel :**

- **Très fort** : possibilité de changer la promesse commerciale ou l'organisation du service.
- **Fort** : transformation substantielle des opérations.
- **Modéré** : gains utiles, mais davantage d'efficacité que de rupture.

### A. Commercialisation et engagement client

| Processus | Réinvention possible avec l'IA | Potentiel |
|---|---|---|
| **1. Prospection et gestion des comptes** | Comprendre les besoins logistiques d'un expéditeur, simuler ses flux et proposer une offre adaptée aux capacités réelles du réseau. | **Modéré** : un commercial augmenté ne change pas, seul, le métier. |
| **2. Tarification et devis** | Proposer des options selon la capacité disponible : livraison rapide, livraison groupée moins chère, créneau précis ou relais. Le prix reflète mieux le coût réel de service. | **Fort**, si cela transforme le remplissage et l'offre, pas seulement la rédaction des devis. |
| **3. Définition de la promesse de livraison** | Avant d'accepter l'envoi, évaluer la faisabilité selon les dimensions, le trajet, les ressources et les perturbations. Proposer uniquement des engagements exécutables. | **Très fort** : vendre une promesse crédible plutôt qu'un délai générique. |
| **4. Prise de commande et préparation de l'envoi** | Transformer une demande en langage naturel, un document ou une photo en dossier structuré ; détecter les informations manquantes et guider l'emballage. | **Fort** : rendre l'expédition accessible sans expertise logistique. |

### B. Exécution physique

| Processus | Réinvention possible avec l'IA | Potentiel |
|---|---|---|
| **5. Planification des enlèvements** | Combiner les collectes avec les livraisons et les retours déjà prévus, puis proposer un créneau réellement disponible. | **Fort** : passer de flux séparés à un réseau coordonné. |
| **6. Réception, identification et contrôle** | Lire les étiquettes, rapprocher les colis attendus et reçus, détecter les anomalies visibles. Des capteurs adaptés restent nécessaires pour mesurer poids et dimensions. | **Fort** : créer la preuve au moment du geste, plutôt que la reconstituer après. |
| **7. Tri et stockage temporaire** | Affecter les colis aux zones de départ selon leur prochaine action, leur échéance et les capacités disponibles. Détecter les colis qui restent sans mouvement. | **Fort** : un entrepôt piloté par les départs réels et les engagements. |
| **8. Chargement des véhicules** | Calculer conjointement placement, masses, fragilité, accessibilité et ordre des arrêts. Guider un opérateur ou, à terme, un équipement robotisé. | **Fort**, mais l'exécution physique et sa sécurité nécessitent des équipements spécifiques. |
| **9. Planification des tournées et transferts entre dépôts** | Optimiser ensemble collectes, livraisons, capacités, horaires et engagements ; expliquer les arbitrages à l'exploitant. | **Très fort** si le plan devient révisable en continu plutôt que figé chaque matin. |
| **10. Livraison et réussite au premier passage** | Proposer au destinataire des options réalisables, recueillir son choix et coordonner créneau, relais ou nouvelle présentation. | **Très fort** : organiser une remise réussie plutôt qu'une simple tentative. |
| **11. Gestion des imprévus** | Comprendre une alerte météo ou routière, identifier les colis touchés, calculer des alternatives et préparer les actions et messages correspondants. | **Très fort** : passer d'une chaîne d'appels à une résolution coordonnée. |
| **12. Gestion des retours et refus** | Organiser la reprise sur les tournées existantes, préparer les documents et assurer la traçabilité jusqu'à réception. | **Fort**, potentiellement très fort avec une offre de retour intégrée aux commerçants. |
| **13. Transport international et partenaires** | Contrôler la complétude documentaire, identifier les informations manquantes et coordonner les échanges entre transporteurs. | **Fort** : réduire les ruptures d'information. L'IA ne remplace pas l'expertise douanière ou juridique. |

### C. Relation client et après-vente

| Processus | Réinvention possible avec l'IA | Potentiel |
|---|---|---|
| **14. Suivi et information client** | Informer avant la demande : situation connue, incertitude, prochaine action et alternatives disponibles. | **Très fort** si cela évite le problème ; **modéré** si cela se limite à répondre « où est mon colis ? ». |
| **15. Traitement des réclamations** | Rapprocher le message, les événements, les preuves et les règles ; résoudre les cas simples autorisés et transmettre les litiges avec un dossier complet. | **Fort** : le support devient gestionnaire d'exceptions plutôt que chercheur d'informations. |
| **16. Indemnisation et sinistres** | Détecter les cas potentiellement éligibles, assembler les preuves et déclencher le circuit d'indemnisation sans imposer une enquête au client. | **Très fort** pour la confiance. Le calcul contractuel doit rester déterministe et les contestations examinées humainement. |

### D. Pilotage et fonctions support

| Processus | Réinvention possible avec l'IA | Potentiel |
|---|---|---|
| **17. Prévision de demande et capacité** | Anticiper la charge par zone, comparer plusieurs scénarios et déclencher assez tôt des propositions de renfort ou d'adaptation des offres. | **Très fort**, car cela agit avant la saturation. |
| **18. Gestion et maintenance de flotte** | Avec des données techniques adaptées, anticiper les pannes et planifier l'entretien selon les besoins du réseau. | **Fort**, mais non démontrable avec les seules données présentes. |
| **19. Achats et sous-traitance** | Comparer les partenaires selon coût, capacité et qualité ; préparer des solutions de renfort disponibles et autorisées. | **Fort** si les capacités partenaires deviennent mobilisables rapidement. |
| **20. Ressources humaines, planning et formation** | Préparer des plannings sous contraintes et fournir une assistance contextuelle aux équipes. | **Modéré à fort**. Ne pas transformer cela en surveillance ou notation opaque des personnes. |
| **21. Facturation, contrôle de gestion et trésorerie** | Rapprocher prestations et factures, détecter les écarts et expliquer le coût réel d'un client, d'une tournée ou d'un échec. | **Fort** pour la maîtrise économique ; moins différenciant commercialement. |
| **22. Qualité, conformité et assurance** | Vérifier la complétude des dossiers, repérer les écarts récurrents et préparer les contrôles avec leurs preuves. | **Fort**, sans déléguer à un modèle la conclusion juridique ou la responsabilité. |
| **23. Stratégie réseau et environnement** | Simuler l'effet d'un nouveau relais, d'un changement de fréquence ou d'une mutualisation sur le service, les coûts et les émissions. | **Fort** : décider sur plusieurs scénarios plutôt que sur des moyennes historiques. |
| **24. Système d'information et gouvernance des données** | Faciliter l'intégration des partenaires, repérer les incohérences et accélérer les évolutions du logiciel sous contrôle. | **Fort comme socle**, mais ce n'est pas, seul, une proposition de valeur client. |

## 3. Les quatre ruptures les plus intéressantes pour Box Radar

### 1. Vendre une livraison réalisable, pas un délai théorique

**Aujourd'hui :** on accepte le colis, puis les opérations essaient de tenir la promesse.

**Demain :** le système confronte la demande à la capacité réelle avant de proposer un engagement. Il pourrait présenter, par exemple, une livraison à domicile plus tardive et une remise en relais plus rapide — uniquement si ces options sont faisables.

La rupture est commerciale autant qu'opérationnelle : **la promesse devient un résultat de la planification, pas une phrase déconnectée du terrain.**

C'est particulièrement pertinent ici : le récit du dépôt montre qu'un cadeau attendu avant Noël peut rester conforme à un contrat autorisant une livraison en janvier.

**À mesurer :** promesses initiales tenues, acceptation des alternatives et marge par service.

### 2. Transformer la tour de contrôle en système de résolution

**Aujourd'hui :** un incident déclenche des recherches, des appels et des décisions dispersées.

**Demain :** une perturbation produit directement un dossier d'action : colis concernés, engagements menacés, options réalisables, coût additionnel, validation requise et communications préparées.

La rupture n'est pas la carte en temps réel. **C'est le passage de « voir ce qui arrive » à « organiser ce qu'il faut faire ».**

Le dépôt est déjà orienté vers cette piste dans son [architecture](architecture.md).

**À mesurer :** délai de résolution, engagements préservés et coût des solutions retenues.

### 3. Optimiser la remise réussie plutôt que le nombre de colis chargés

Un camion plein peut être une mauvaise décision si les premiers colis sont inaccessibles, si les destinataires sont indisponibles ou si des engagements urgents restent au quai.

La réinvention consiste à décider **ensemble** :

- quels colis partent ;
- comment ils sont chargés ;
- dans quel ordre ils sont livrés ;
- quelles collectes et quels retours sont combinés ;
- quelles solutions sont proposées aux destinataires.

**C'est une optimisation du service de bout en bout, pas une optimisation isolée de l'itinéraire.** Le document sur les [politiques saisonnières](regles-transport-saisonnier.md) pose déjà ce principe.

**À mesurer :** coût par remise réussie, premiers passages réussis, reports successifs et engagements manqués.

### 4. Faire de la confiance un service proactif

**Aujourd'hui :** le client doit constater le problème, réclamer et apporter ses éléments.

**Demain :** chaque colis possède un dossier traçable. Le système détecte le risque, prévient, propose une solution et prépare, si nécessaire, l'indemnisation applicable.

La rupture est de **faire porter à l'entreprise l'effort de résolution**, plutôt qu'au client. Le support humain reste disponible pour les situations ambiguës et contestées.

**À mesurer :** demandes de suivi pour 100 colis, délai de résolution, réclamations répétées et fidélisation.

## 4. Ce qui doit rester sous contrôle

**Tout ne relève pas d'un modèle génératif.**

| Besoin | Mécanisme adapté |
|---|---|
| Comprendre un mail, une photo ou un compte rendu | IA de langage ou de vision, avec gestion de l'incertitude. |
| Prévoir une charge, une durée ou un risque | Modèles prédictifs évalués sur des données représentatives. |
| Calculer tournées et chargements | Optimisation mathématique sous contraintes. |
| Appliquer un SLA ou un barème | Règles explicites, versionnées et testées. |
| Engager une dépense exceptionnelle, trancher un litige ou une responsabilité | Décision humaine selon les délégations autorisées. |

Le premier investissement n'est donc pas de multiplier les agents : **c'est de fiabiliser les événements terrain, les capacités et les engagements.** Sans cela, l'IA accélère des décisions fondées sur une situation mal connue. Les données synthétiques du hackathon permettent de démontrer un parcours, pas de prouver un gain financier réel.

**Recommandation : positionner Box Radar comme un transporteur qui orchestre et protège les engagements de livraison.** Le suivi, les agents et l'optimisation sont les moyens ; la valeur disruptive est de réduire l'incertitude, les échecs et l'effort demandé au client.
