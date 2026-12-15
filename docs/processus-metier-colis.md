# Processus métier — Piloter les engagements et les exceptions

> Version 0.1 — 15 décembre 2026.
>
> Cadrage du processus cible, rédigé avec l'aide de Copilot à partir des documents du projet et des échanges avec l'équipe. Ce document ne décrit pas des fonctionnalités déjà implémentées.
>
> Direction retenue et périmètre du démonstrateur confirmés dans l'échange du 15 décembre. Les hypothèses signalées H-xx sont provisoires et doivent être challengées avec les coachs le 16 décembre 2026.

## 1. Finalité et place dans le projet

**Chaque colis a un détenteur confirmé, un engagement explicite et une prochaine action autorisée ; le système intervient dès que l'un des trois n'est plus assuré.**

L'objectif n'est pas d'ajouter des écrans de suivi à chaque atelier, mais de réussir la prochaine remise : prévenir les échecs, préserver les engagements, maîtriser les coûts et éviter aux clients de solliciter le support pour obtenir une information déjà disponible.

Le système doit :

- rendre la situation du colis compréhensible pour toutes les parties autorisées ;
- établir une chaîne de garde sans inventer de présence physique ;
- vérifier les contraintes avant chaque mouvement et dès qu'un fait nouveau arrive ;
- détecter les exceptions assez tôt pour permettre une action utile ;
- proposer des alternatives réalisables, avec validation humaine lorsqu'elle est requise ;
- conserver les faits, les décisions et les écarts par rapport à l'engagement initial.

Ce document complète la [spécification](specification.md), les [règles de transport saisonnier](regles-transport-saisonnier.md), l'[architecture](architecture.md) et le [récit de démonstration](recit-demonstration.md). Il précise une évolution du processus, sans modifier silencieusement les exigences ni les contrats existants. Un écart est une proposition à faire valider, pas une nouvelle règle contractuelle.

## 2. Périmètre du démonstrateur

### Inclus

- Un dossier partagé par colis et des vues adaptées aux personas.
- Les transferts de garde, les contrôles utiles et la validation de sortie.
- L'association confirmée d'un colis à un camion et à une tournée.
- Un flux GPS simulé, le calcul d'impact sur les arrivées et les alertes dans l'application.
- Les contraintes bloquantes, dont un rappel ciblé par liste de colis.
- Les propositions de replanification et leur validation humaine.
- La livraison ou le retour avec preuve.
- Trois scénarios rejouables : parcours normal, bouchon et rappel en tournée.

### Hors démonstrateur initial

- Géolocalisation réelle, pilotage de robot et inspection physique automatisée.
- Identification automatique d'un produit ou d'un lot dans un colis fermé.
- Optimisation industrielle complète du chargement en trois dimensions.
- Automatisation complète des réclamations, indemnités et remboursements.
- Envoi de notifications à des personnes réelles.
- Déploiement de tous les agents et de toutes les briques IQ envisagés dans l'architecture.

Les demandes hors périmètre restent compatibles avec la cible. Elles ne conditionnent pas la réussite des trois scénarios.

## 3. Vocabulaire et modèle métier

### 3.1. Une frise courte pour les utilisateurs

**Expédition → Prise en charge → Préparation → Acheminement → Livraison**

| Repère | Opérations regroupées |
|---|---|
| Expédition | Enregistrement, étiquetage, caractéristiques et consignes. |
| Prise en charge | Enlèvement et réception initiale par le transporteur. |
| Préparation | Réception en plateforme, contrôle, tri, affectation et chargement. |
| Acheminement | Transport, correspondances et passages éventuels par plusieurs plateformes. |
| Livraison | Tentative, remise prouvée ou ouverture d'une exception. |

Cette frise est une synthèse d'affichage, pas une machine d'états linéaire imposée. Les plateformes peuvent se répéter. Un refus, une avarie, un rappel ou un retour ouvre une branche explicite ; on ne présente pas un retour comme une livraison réussie.

### 3.2. Trois dimensions indépendantes

| Dimension | Question | Exemples |
|---|---|---|
| Situation physique et garde | Où est le colis, selon quelle preuve, et qui en répond actuellement ? | Réception confirmée au dépôt ; chargé dans T12 ; transfert non réceptionné ; localisation non confirmée. |
| Autorisation opérationnelle | Quelles actions sont permises ou bloquées ? | Sortie autorisée ; contrôle requis ; chargement interdit ; livraison suspendue pour rappel. |
| Situation de l'engagement | Peut-on encore tenir ce qui a été convenu ? | Dans le créneau ; à risque ; retard estimé ; engagement initial manqué. |

Un colis peut être « dans T12 », « livraison interdite » et « arrivée prévue à l'heure ». Aucun de ces faits n'annule les deux autres.

### 3.3. Dates et information

Conserver séparément :

- la date souhaitée, déclarée par le client ;
- l'engagement de service accepté et ses versions, sans effacer l'original ;
- la date limite contractuelle, calculée selon le SLA applicable ;
- le créneau annoncé, dont la référence initiale reste conservée ;
- l'estimation actuelle, horodatée, avec ses sources et son incertitude ;
- les heures réelles des opérations et leur heure d'enregistrement.

Une estimation n'est pas une promesse. Une demande « avant Noël » ne devient pas automatiquement un engagement. Une nouvelle date acceptée ne supprime ni l'écart initial ni son éventuel examen contractuel.

## 4. Personas et responsabilités opérationnelles

| Persona | Responsabilité et actions | Information accessible |
|---|---|---|
| Expéditeur | Déclarer les caractéristiques et consignes ; fournir les identifiants nécessaires à un rappel ; consulter ses envois. | Ses colis, leurs engagements, étapes et exceptions communicables. |
| Destinataire | Consulter le suivi ; choisir parmi les alternatives proposées ; recevoir ou refuser la remise. | Son colis, créneau, retard, consignes utiles et prochaine action. |
| Agent de quai / atelier | Scanner au geste physique ; réaliser les contrôles prévus ; signaler un écart. | Colis de son périmètre et opérations autorisées. |
| Responsable d'atelier / dépôt | Répondre des contrôles et sorties de son périmètre ; affecter les anomalies ; valider les plans de départ. | Files d'attente, transferts, blocages et engagements menacés. |
| Chauffeur | Confirmer chargement et remises ; renseigner les tentatives et preuves ; appliquer les consignes à l'arrêt. | Tournée, colis confiés et alertes nécessitant son intervention. |
| Tour de contrôle | Qualifier les impacts ; arbitrer les exceptions ; approuver les replanifications et suivre leur exécution. | Vision opérationnelle de la flotte et des colis autorisés. |
| Support | Expliquer les faits ; traiter les contestations et transmettre les cas nécessitant une décision. | Dossier et preuves nécessaires, selon ses habilitations. |
| Partenaire / relais | Accepter et confirmer les transferts qui le concernent. | Uniquement les colis confiés ou autorisés. |
| Direction / finance | Piloter service, coûts et indemnités ; arbitrer les dépassements de délégation. | Indicateurs et dossiers utiles à la décision. |

Chaque exception a un responsable opérationnel identifié. Une fonction générique dans ce tableau ne suffit pas à affecter un dossier.

## 5. Déroulement du processus cible

### 5.1. Qualifier l'expédition et expliciter l'engagement

1. Identifier le colis et recueillir destination, dimensions, poids, fragilité, empilabilité et consignes connues.
2. Vérifier les informations indispensables et les restrictions connues.
3. Distinguer souhait du client, possibilité opérationnelle et service accepté.
4. Préparer l'enlèvement ; confirmer la prise en charge physique avant de la déclarer accomplie.
5. Calculer la date limite selon le SLA à partir de la prise en charge et des données applicables.

Si une donnée manque, afficher ce qui ne peut pas être calculé ou autorisé et attribuer sa résolution. Ne pas inventer une valeur favorable.

### 5.2. Établir la garde à chaque remise

Un transfert identifie le colis, l'acteur sortant, l'acteur entrant attendu, le lieu, les horodatages et les preuves.

La sortie et la réception sont deux événements distincts. Tant que la réception n'est pas confirmée, le transfert reste ouvert ; le dernier détenteur confirmé et l'incertitude sont visibles. Le responsable du suivi de l'écart est affecté sans conclure automatiquement à une faute ou à une responsabilité juridique.

Les scans sont réalisés pendant les opérations physiques, plutôt qu'après coup. Une correction documentée ne supprime pas l'événement initial.

### 5.3. Contrôler et préparer sans multiplier les validations inutiles

Les contrôles dépendent du risque et de l'étape : identité, emballage, étiquette, mesures, compatibilité véhicule, emplacement et arrimage.

Le résultat est « non contrôlé », « conforme aux contrôles réalisés » ou « anomalie ». Le responsable ne garantit pas l'intérieur d'un colis fermé.

La validation de sortie confirme les contrôles exigés et l'absence de blocage applicable. Elle est attribuable au responsable habilité ; il n'est pas nécessaire qu'il ressaisisse tous les scans effectués par son équipe.

Une validation de manifeste ou de contenant est envisageable seulement si les colis membres sont identifiés, que les contrôles individuels requis restent vérifiables et que les écarts sont explicitement exclus. Cette optimisation n'est pas nécessaire au démonstrateur.

### 5.4. Construire puis confirmer un départ réalisable

L'affectation tient compte conjointement des échéances, caractéristiques colis, capacités, ouvertures, accessibilité au déchargement, itinéraires et créneaux.

Le plan proposé n'est pas une preuve de chargement. Le chargement effectif confirme l'association colis–camion–tournée. Avant départ, comparer plan et réalité ; toute absence, substitution ou contrainte nouvelle impose un nouveau contrôle.

Le superviseur valide le plan de départ. Une option économiquement intéressante ne peut pas contourner une interdiction ou une contrainte physique.

### 5.5. Exécuter et surveiller les engagements

Le simulateur fournit une position toutes les 30 secondes, marquée comme simulée. La position des colis est déduite de celle du camion uniquement pendant leur association confirmée.

L'estimation d'arrivée utilise la position récente, l'itinéraire restant, les arrêts et les imprévus connus. Elle est accompagnée de la fraîcheur des données. Un arrêt ne permet pas, à lui seul, de conclure à un accident.

Sans position depuis plus de deux minutes, ne plus présenter une position comme actuelle ; afficher l'indisponibilité et le dernier créneau estimé avec sa fraîcheur. Une perte GPS ne prouve ni un retard ni une perte de colis.

### 5.6. Résoudre une exception

Pour chaque événement :

1. Conserver la source, la date d'effet et la date de réception ; éviter les doublons.
2. Identifier le périmètre certain et les cas incertains.
3. Appliquer immédiatement les blocages conservatoires prévus par les règles.
4. Évaluer les impacts et affecter un responsable avec une échéance.
5. Informer des faits connus sans attendre une replanification.
6. Proposer des options réalisables et les validations nécessaires.
7. Exécuter l'option approuvée ; recueillir l'accord du client lorsque requis.
8. Clore uniquement après confirmation du résultat attendu.

L'absence de réponse d'un décideur n'est jamais une approbation. À l'échéance, l'exception est escaladée ; un blocage de sécurité demeure.

### 5.7. Terminer par une remise ou un retour prouvé

La tentative a un résultat structuré et une preuve adaptée. Une signature de réception n'est pas exigible d'un destinataire absent ; les autres preuves utilisables restent à préciser selon H-12.

La remise met fin à l'association au camion. Un échec ouvre une prochaine action : nouvelle présentation, relais accepté, retour ou instruction humaine.

Un rappel reçu après livraison ouvre un dossier de contact et de retour. Il ne réécrit pas le passé en « jamais livré ».

## 6. Règles de gestion

| ID | Règle |
|---|---|
| RG-P01 | Un numéro de colis désigne un dossier unique. Les événements reçus plusieurs fois ne produisent pas plusieurs opérations. |
| RG-P02 | Distinguer fait observé, déclaration, déduction, estimation et décision ; conserver la source de chacun. |
| RG-P03 | Une affectation prévue ne vaut ni chargement ni réception. Un colis ne peut pas avoir deux gardes physiques actives incompatibles. |
| RG-P04 | Conserver heure de l'événement et heure d'enregistrement ; ne pas laisser un événement ancien reçu tardivement écraser une situation plus récente sans réconciliation. |
| RG-P05 | La sortie n'est autorisée que si les contrôles obligatoires sont satisfaits et les contraintes applicables respectées. Une donnée inconnue ne vaut pas conformité. |
| RG-P06 | Une sortie validée n'autorise pas une livraison si un blocage arrive ensuite. Vérifier les contraintes au moment d'autoriser l'opération. |
| RG-P07 | Les interdictions et la sécurité priment sur les engagements commerciaux, puis viennent la faisabilité, les engagements menacés, l'anti-oubli et l'efficacité économique. |
| RG-P08 | Toute replanification est soumise à l'approbation humaine prévue dans la spécification ; aucune autonomie supplémentaire n'est introduite ici. |
| RG-P09 | Un changement de créneau ou de lieu nécessitant l'accord du destinataire reste une proposition tant que cet accord n'est pas reçu. |
| RG-P10 | Un rappel déclenche une alerte et les restrictions applicables sans attendre le seuil de retard. Un acquittement ne lève pas le blocage. |
| RG-P11 | Une levée de blocage cite une instruction autorisée, son périmètre, sa date et son décideur. Elle ne supprime pas les preuves du blocage initial. |
| RG-P12 | Ne pas déduire une exclusion de SLA, une faute ou un droit à indemnité de la seule présence d'un incident. Appliquer les règles contractuelles et la revue requise. |
| RG-P13 | Aucun changement de date n'efface l'engagement initial ou les écarts déjà constatés. |
| RG-P14 | Toute exception possède un responsable, une prochaine action, une échéance et un résultat de clôture vérifiable. |
| RG-P15 | Un traitement groupé conserve l'identification des colis touchés et des décisions applicables ; il ne masque pas les exceptions individuelles. |
| RG-P16 | Les interfaces ne permettent pas de contourner un blocage via une autre opération ou un autre canal. L'intégration des écritures existantes doit être instruite sans casser leurs contrats. |

## 7. Contraintes et traitement des rappels

### 7.1. Catégories

| Type | Exemples | Traitement |
|---|---|---|
| Sécurité / conformité | Rappel, instruction de mise à l'écart, suspicion d'avarie. | Restreindre les opérations concernées ; sécuriser ; demander une décision autorisée. |
| Faisabilité physique | Poids, volume, ouvertures, fragilité, empilabilité, arrimage. | Rejeter le plan non conforme ; ne pas prétendre prouver un placement 3D par le seul volume total. |
| Exploitation | Route fermée, accident, météo, ressource ou relais indisponible. | Recalculer les impacts et proposer des alternatives. |
| Engagement / contrat | Créneau accepté, échéance SLA, conditions de présentation et d'indemnisation. | Préserver les références ; signaler le risque ; distinguer service réel et application du contrat. |
| Données / télémétrie | Adresse insuffisante, scan manquant, signal GPS obsolète. | Rendre l'incertitude visible et affecter la vérification. |
| Budget / saison | Enveloppe autorisée, priorité saisonnière, reports répétés. | Appliquer une politique versionnée sans déroger à la sécurité. |

Chaque contrainte contient au minimum une référence, une source, un périmètre, les opérations interdites ou conditionnées, une date d'effet, un statut, un responsable et les conditions de levée.

### 7.2. Rappel de marchandises

Le dictionnaire de données fourni ne décrit pas de produit ou de lot par colis. Le démonstrateur utilise donc une liste explicite de numéros de colis fictifs (H-01). L'identification automatique par produit/lot n'est pas revendiquée.

| Situation à la réception du rappel | Réponse attendue |
|---|---|
| Colis en préparation | Bloquer la sortie et organiser sa mise à l'écart avec confirmation physique. |
| Colis chargé, camion encore au dépôt | Bloquer le départ de ce colis ; confirmer son retrait avant d'actualiser le manifeste. |
| Colis en tournée | Interdire la remise au destinataire, informer le chauffeur à l'arrêt et préparer une instruction de retour ou de mise à l'écart. |
| Colis déjà livré | Ouvrir le contact et le retour, sans effacer la preuve de livraison. |
| Périmètre incertain | Ouvrir une vérification ; appliquer un blocage conservatoire aux candidats identifiés selon H-02, sans prétendre avoir couvert des produits impossibles à identifier. |

Le retour peut être autorisé alors que la livraison est interdite : le blocage porte sur des opérations précises, pas sur tout mouvement indistinctement. Pour le démonstrateur, un rappel concerne une marchandise non dangereuse ; les situations nécessitant des mesures spécialisées restent hors périmètre.

## 8. Retards, notifications et gestion de l'attention

### Calcul et déclenchement

Pour une remise avec une référence horaire comparable :

> Retard prévisionnel = ETA actuelle − fin du créneau de référence initialement annoncé.

Si une heure précise a été annoncée, elle tient lieu de référence. Si aucun horaire de référence n'existe, ne pas inventer un retard en minutes ; signaler l'indisponibilité et examiner séparément l'échéance contractuelle.

L'alerte se déclenche quand le retard est strictement supérieur à X. H-03 fixe X à 15 minutes pour le démonstrateur. La référence n'est pas remplacée à chaque calcul : plusieurs petites dérives cumulées restent détectables.

Le risque de dépasser le SLA est une alerte distincte. Un retour à une ETA acceptable ne lève pas un rappel.

### Diffusion par rôle

Le dossier commun est actualisé pour tous les personas autorisés et concernés. La notification appelle une action ou informe d'un changement utile :

| Public | Contenu et attente |
|---|---|
| Expéditeur / destinataire | Impact sur son colis, estimation, fait établi et prochaine information ou choix. |
| Chauffeur | Consigne opérationnelle applicable à sa tournée, consultée à l'arrêt. |
| Atelier / dépôt / relais concerné | Arrivée décalée, réception à organiser ou colis à isoler. |
| Tour de contrôle | Groupe de colis affectés, échéance de décision, options et contraintes. |
| Support | Même fait de référence et historique pour expliquer la situation. |
| Direction / finance | Exceptions nécessitant arbitrage et synthèse ; pas une notification pour chaque point GPS. |

Une exception ou un incident partagé met à jour ses alertes existantes plutôt que d'en créer une toutes les 30 secondes. Une aggravation, une nouvelle action ou une résolution peut produire une notification complémentaire. Les délais de relance et d'escalade restent provisoires (H-04).

Acquitté signifie « vu ». Résolu signifie que le résultat attendu est confirmé.

## 9. Données, intégration et limites de confiance

### Objets métier complémentaires

Conserver ou relier : dossier colis, engagement et versions, contrôle, transfert de garde, affectation confirmée, tournée et manifeste, position camion, contrainte, exception, décision, notification et preuve.

La base fournit déjà notamment colis, historique, camions, chauffeurs, tournées, étapes, affectations, tentatives et preuves de livraison. Il faut vérifier leur usage réel avant de créer des doublons.

### Principes d'intégration

- La base SQL Fabric reste le système de référence ; ne pas supprimer ou renommer les éléments consommés par les applications existantes.
- Préserver les contrats des procédures existantes et leurs transitions autorisées. La projection des nouveaux concepts ne doit pas introduire silencieusement de nouveaux états incompatibles.
- Les écritures existantes peuvent arriver en dehors de la nouvelle API. Ne pas supposer que celle-ci garantit seule tous les invariants : préciser les contrôles transactionnels et la réconciliation lors de l'implémentation.
- L'API d'imprévus des coachs est interrogée selon le mécanisme prévu dans la spécification ; ne pas présumer que son schéma couvre les rappels. Le scénario de rappel peut être injecté localement, en l'annonçant (H-05).
- Le simulateur GPS utilise un contrat d'événement distinct de sa source afin de pouvoir être remplacé ultérieurement par un fournisseur de télémétrie.
- Un événement reçu tardivement, une coupure réseau ou un conflit ne doit jamais être présenté comme une validation réussie.

### Rôles de l'automatisation

| Mécanisme | Responsabilité |
|---|---|
| Règles déterministes | Contrôles de droits, blocages, seuils, calcul du SLA selon les données disponibles. |
| Calcul / optimiseur | Estimation des arrivées et propositions logistiques réalisables. |
| IA éventuelle | Structurer un imprévu en texte libre, expliquer une proposition, préparer une synthèse fondée sur le dossier. |
| Humain habilité | Arbitrer, approuver une replanification, lever un blocage selon instruction et traiter une contestation. |

La confiance d'un modèle n'est ni une preuve physique ni une autorisation de lever une interdiction.

## 10. Confidentialité et fonctionnement dégradé

- Données et destinataires fictifs uniquement ; notifications dans l'application ou canal simulé, jamais vers des personnes réelles.
- Droits par rôle et par colis ; pas d'accès généralisé à la flotte ou aux preuves.
- GPS uniquement pendant les tournées et pour les finalités opérationnelles prévues ; aucun classement ou profilage des chauffeurs.
- Le destinataire consulte un créneau et l'avancement ; la carte détaillée de la flotte est réservée aux opérations. La vue camion à l'approche reste une extension.
- Ne pas publier l'historique GPS ni l'identité du chauffeur au destinataire.
- En cas de perte réseau, une opération non confirmée reste « en attente de synchronisation » ; elle ne vaut pas autorisation de remise.
- Pour le démonstrateur, une remise nécessite une vérification en ligne des blocages (H-06). Une politique hors ligne de production reste à concevoir.
- La durée de conservation des positions est provisoire (H-07), distincte de celle des preuves métier.

## 11. Hypothèses pour avancer et revue avec les coachs

Revue prévue le **16 décembre 2026**. Ces hypothèses permettent de construire un scénario cohérent ; elles ne résolvent pas définitivement les incohérences.

| ID | Hypothèse provisoire du démonstrateur | Point à challenger |
|---|---|---|
| H-01 | Un rappel est fourni par une liste explicite de numéros de colis fictifs. | Existence de références produit/lot, source et responsabilité du rapprochement. |
| H-02 | Un rappel provenant du canal de démonstration identifié déclenche un blocage conservatoire ; un responsable habilité confirme les instructions et la levée. | Autorité de la source, périmètre incertain, délégations et délais. |
| H-03 | Alerte de retard au-delà de 15 minutes par rapport à la référence conservée ; dépassement contractuel traité séparément. | Sens exact du seuil existant de variation d'ETA et besoin d'un seuil adapté au service. |
| H-04 | Toute exception bloquante est affectée immédiatement ; le scénario utilise une échéance de traitement explicite, sans délai générique présenté comme approuvé. | Relances, escalade, astreinte et délai maximal par gravité. |
| H-05 | GPS et rappels sont simulés et rejouables ; un rappel local peut compléter l'API des coachs. | Catalogue, schéma et disponibilité des événements réels du hackathon. |
| H-06 | Les validations sensibles nécessitent une connexion ; sans vérification des blocages, la remise n'est pas autorisée dans la démo. | Politique terrain hors ligne et moyens d'instruction alternatifs. |
| H-07 | Purge des positions détaillées au plus tard 24 heures après leur émission ; conservation distincte des preuves utiles. | Contradiction entre fin de tournée et conservation d'un jour dans les documents ; politique définitive à valider. |
| H-08 | Charge maximale de 1 040 kg et volume de 3,65 m³ d'après la fiche fournie ; le cas de 1 200 kg est refusé. | Exemple contradictoire de la fiche véhicule. |
| H-09 | Utiliser des petits colis synthétiques et un manifeste explicitement préparé ; contrôle poids/volume et contrôle manuel documenté de l'encombrement. Aucune garantie générale de placement 3D. | Largeur entre passages de roues supérieure à la largeur intérieure annoncée ; géométrie exacte à corriger avec les coachs. |
| H-10 | Appliquer le SLA documenté et afficher séparément attente de Noël et date contractuelle. Une mesure différente déclenche un réexamen tracé, pas l'effacement automatique d'un engagement accepté. | Conditions contractuelles d'une requalification après mesure et information du payeur. |
| H-11 | Conserver le seuil proposé de deux reports imputables au transporteur avant arbitrage ; aucune dépense exceptionnelle automatique. | Définition des reports, budgets saisonniers, plafonds en euros et délégations. |
| H-12 | Utiliser une preuve adaptée à chaque résultat : signature ou photo pour la remise selon le scénario ; événement horodaté et pièce pertinente pour une tentative échouée. | Exigences exactes de preuve sans signature, respect de la confidentialité et évolution du schéma existant. |
| H-13 | Un responsable opérationnel de transfert suit toute réception manquante jusqu'à résolution ; aucun transfert automatique de responsabilité juridique. | Qui traite l'écart, délai attendu et articulation avec les partenaires. |
| H-14 | Rappels non dangereux uniquement ; pas de consigne spécialisée de manipulation ou de transport. | Nature des marchandises et instructions nécessaires pour des produits dangereux. |

## 12. Scénarios d'acceptation du démonstrateur

Ces scénarios sont des résultats attendus, pas des tests déjà exécutés. Tous les acteurs, colis et événements sont fictifs.

### S1 — Parcours normal

**Étant donné** un colis connu, des données suffisantes et aucune contrainte bloquante :

1. Confirmer sa prise en charge, les contrôles applicables et les transferts.
2. Valider sa sortie et confirmer son chargement dans la tournée.
3. Émettre le GPS simulé ; afficher sa position déduite et l'arrivée estimée.
4. Confirmer la livraison avec preuve.

**Réussite :** chaîne de garde explicite, contrôles attribués, vues cohérentes selon les droits, dossier consultable et association au camion close après remise.

### S2 — Bouchon et engagement menacé

**Étant donné** une référence d'arrivée conservée et X = 15 minutes :

1. Introduire un ralentissement simulé qui porte le retard estimé à 22 minutes.
2. Identifier les arrêts réellement touchés et créer une exception avec responsable.
3. Informer les personas concernés dans l'application.
4. Proposer une alternative, la faire approuver puis confirmer sa mise en œuvre.

**Réussite :** pas d'exécution avant approbation ; information du risque indépendante de cette approbation ; pas de doublon à chaque position ; retard initial conservé après replanification.

**Vérifications associées :** aucune alerte de seuil à exactement 15 minutes ; déclenchement au-delà ; plusieurs dérives cumulées ne réinitialisent pas la référence ; une perte GPS est affichée comme une incertitude.

### S3 — Rappel pendant la tournée

**Étant donné** deux colis dans le même camion, dont un seul appartient à la liste du rappel :

1. Injecter le rappel et le rejouer une seconde fois.
2. Bloquer la livraison du colis concerné, même si son arrivée reste à l'heure.
3. Informer les personnes autorisées et présenter la consigne au chauffeur à l'arrêt.
4. Faire valider l'instruction de retour, puis confirmer la réception en zone dédiée.

**Réussite :** aucune remise autorisée pour le colis rappelé ; une seule exception pour l'événement répété ; l'autre colis n'est pas bloqué sans motif ; le retour est prouvé ; l'acquittement n'a jamais levé l'interdiction.

**Variantes de contrôle :** rappel avant chargement, rappel après livraison, périmètre inconnu et rappel reçu entre validation de sortie et tentative de remise.

### Contrôles communs

- Une sortie sans réception ne devient pas automatiquement une réception.
- Un scan ou événement répété n'ajoute pas une seconde opération.
- Un utilisateur non habilité ne voit pas un autre colis et ne lève pas ses blocages.
- Les écritures existantes continuent de fonctionner ; leur rapprochement ne masque pas une contradiction.
- Une information manquante, obsolète ou non confirmée reste visible comme telle.

## 13. Mesurer la valeur, sans indicateurs trompeurs

| Indicateur | Définition et précaution |
|---|---|
| Remises dans l'engagement initial | Remises réalisées dans l'engagement de référence / colis avec engagement évaluable sur la période ; conserver séparément les dates renégociées. |
| Respect contractuel du SLA | Calcul selon le contrat, distinct de la remise effective et de la satisfaction ; une présentation admissible peut ne pas être une livraison. |
| Transferts sans réception | Nombre et ancienneté des transferts ouverts au-delà du délai attendu, quand ce délai a été défini. |
| Délai de traitement des exceptions | De la réception de l'événement à l'affectation, à la décision puis à la résolution ; séparer ces durées. |
| Délai d'information | De la détection du risque au message disponible pour les ayants droit. |
| Remises interdites empêchées | Tentatives refusées en raison d'un blocage actif, avec motif ; ne pas assimiler ce nombre à des incidents réels évités hors simulation. |
| Reports et nouvelles tentatives | Nombre par colis et motif ; surveiller l'accumulation, pas seulement la moyenne. |
| Sollicitations du support | À mesurer sur un exercice comparable avec et sans accès autonome ; aucun gain réel n'est déduit de trois scénarios. |

Le démonstrateur doit prouver la cohérence du processus et des garde-fous. Il ne démontre ni une précision prédictive industrielle ni un gain financier réel. Les cibles opérationnelles seront fixées après la revue des hypothèses.

## 14. Sources de référence

- [Mise en œuvre technique du démonstrateur](architecture-technique-colis.md) : API séparées, portails, Terraform, exécution locale et limites de livraison.

- `Hackathon202612-BriefParticipants.pdf` : mission, partenaires, imprévus, contraintes du hackathon.
- [Spécification 0.3.0](specification.md) : exigences, décisions, seuils, SLA et critères d'acceptation existants.
- [Règles de transport saisonnier](regles-transport-saisonnier.md) : sécurité, faisabilité, priorités, anti-oubli, budgets et information client ; plusieurs valeurs restent des propositions.
- [Architecture](architecture.md) : applications par frontière de confiance, SQL de référence, GPS simulé et validation humaine.
- `r4tHackathonDataBootstrap_v2.6.zip`, `Dictionnaire.md` et `GUIDE_PARTICIPANTS.md` : modèle fourni, opérations existantes et limites de données.
- `Documents_v2.zip`, `Renault Master.md` : capacités et règles de chargement ; incohérences traitées provisoirement par H-08 et H-09.
- Échanges de cadrage du 15 décembre 2026 : chaîne de garde, contraintes transversales, rappel et périmètre des trois scénarios.
