# Contrats transverses MOA/MOE

> Brouillon 0.1. Les obligations ci-dessous décrivent la cible ; elles ne certifient pas le code existant.

## 1. Règles partagées

| ID | Règle et origine |
|---|---|
| RG-C01 | **E** — Distinguer déclaration, observation, déduction, estimation et décision ; conserver source, acteur, heure d'effet et heure de réception. Origine : processus cible RG-P02/P04. |
| RG-C02 | **E** — Un identifiant stable par objet ; une nouvelle transmission du même événement ne crée pas une seconde opération. Une correction ajoute une trace, elle ne réécrit pas le passé. Origine : FR-005, RG-P01. |
| RG-C03 | **E** — Une affectation prévue n'est pas une garde physique ; une sortie n'est pas une réception ; le GPS d'un camion ne prouve pas une remise. Origine : processus cible § 3 et 5. |
| RG-C04 | **E** — Les interdictions et la sécurité priment sur la faisabilité, les engagements, l'anti-oubli et l'optimisation économique. Vérifier les blocages à l'exécution, pas seulement au calcul. Origine : RG-P05 à P07. |
| RG-C05 | **E** — Chaque exception possède responsable, prochaine action, échéance et résultat vérifiable. Absence de réponse ≠ approbation ; acquittement ≠ levée d'interdiction. Origine : RG-P10/P11/P14. |
| RG-C06 | **E** — Souhait client, engagement accepté initial, échéance contractuelle, nouvelle date et ETA sont distincts. Aucune replanification n'efface l'engagement initial. Origine : RG-P13. |
| RG-C07 | **T** — Les décisions citent les versions de données, contrats, règles et modèles utilisées. Les règles non configurées produisent un résultat explicite « à instruire », pas un calcul favorable par défaut. |
| RG-C08 | **E/T** — L'IA propose et explique. Contrats, géométrie, capacités, comptabilité et émissions sont calculés par fonctions déterministes ; les décisions sensibles restent humaines selon une délégation approuvée. |
| RG-C09 | **E** — Identité et périmètre vérifiés côté serveur pour chaque lecture, écriture et téléchargement. Un numéro de colis ou un lien de dossier ne suffit pas à autoriser l'accès. Origine : FR-015, NFR-004/007 et guide technique. |
| RG-C10 | **E** — Données fictives et canaux simulés pendant le hackathon ; aucune notification, commande robot, dépense ou paiement réel. Une simulation reste étiquetée à l'écran et à l'export. |
| RG-C11 | **T** — Une proposition fondée sur une ancienne version ne peut être approuvée si une contrainte pertinente a changé. Relire et recalculer ; aucun « dernier écrivant gagne » sur réservation, budget ou garde. |
| RG-C12 | **T** — Séparer décision autorisée, ordre transmis, accusé de réception et résultat confirmé. Un échec d'intégration reste visible, repris avec la même clé métier et sans doubler l'effet. |

## 2. Objets et contrats d'échange proposés

Ces noms sont des **contrats logiques**, pas de nouvelles routes déjà présentes ni un schéma physique imposé. Réutiliser les objets existants après analyse, sans créer de seconde vérité colis.

| Objet | Attributs minimum et invariants |
|---|---|
| ParcelRef | ID canonique, références externes avec système émetteur ; pas de rapprochement certain par nom seul. |
| Commitment | ID/version, service, souhait, engagement initial, calendrier/fuseau, date SLA calculée ou motif d'absence. |
| Observation | Objet, type de fait, valeur/unité, source, acteur, date d'effet, date de réception, preuve et qualité. |
| CustodyTransfer | Sortant, entrant attendu, colis, départ, réception, lieux, preuves et état ouvert/confirmé/contesté. |
| Constraint | Opérations visées, source, périmètre, date d'effet, statut, autorité de levée et instruction liée. |
| Case | Type, colis liés, responsable nommé, état, priorité motivée, prochaine action, échéance, historique et résultat. Les machines d'états des réclamations et des écarts qualité restent distinctes. |
| Decision | Objet/version examinée, options, règles utilisées, décideur, délégation, justification, date et résultat. |
| Plan | Révision des entrées, contraintes, options non faisables et motifs, proposition choisie, approbation et résultats d'exécution séparés. |
| Money | Montant décimal, devise, base HT/TTC explicitée, règle d'arrondi ; jamais un flottant binaire de paiement. |
| IntegrationEvent | `event_id`, type/version de schéma, agrégat/version, corrélation, causalité, dates, source et charge minimisée. |

Une commande doit porter l'objet, la version attendue et une clé d'idempotence. Réutiliser la même clé avec une charge différente est une erreur explicite. Les conflits, validations rejetées, indisponibilités et autorisations refusées doivent être distinguables ; pas de réponse de succès sur une intégration manquante.

La persistance et l'événement sortant sont atomiques lorsque l'action l'exige (outbox existant à réutiliser). Les lecteurs supportent doublons et arrivée désordonnée. Une panne de projection n'empêche pas de retrouver la dernière décision durable ; elle signale sa fraîcheur.

## 3. Droits par fonction

| Fonction | Périmètre proposé |
|---|---|
| Client/expéditeur/destinataire | Ses objets autorisés ; déclaration, choix et consultation, sans mutation opérationnelle libre ni preuves d'autres destinataires. |
| Quai/chauffeur | Objets du dépôt/de la tournée affectés ; constat des gestes, pas de levée de son propre blocage de sécurité sans délégation explicite. |
| Exploitant/tour | Plans et exceptions du périmètre ; approbation selon délégation, pas administration des habilitations. |
| Support | Dossiers autorisés, accès minimisé aux preuves ; brouillon et instruction, pas paiement autonome. |
| Finance | Éligibilité financière, délégations et exécution simulée ; pas modification des faits terrain. |
| Qualité/conformité | Écarts et pièces nécessaires, validation de clôture ; pas habilitation implicite à tout dossier personnel. |
| Direction réseau | Scénarios agrégés et hypothèses ; pas identité chauffeur ni modification automatique des tournées. |
| Administrateur SI | Configuration et habilitations traçables ; ne vaut pas approbateur métier universel. |

L'affectation exacte aux rôles techniques existants est un arbitrage de MOE et de sécurité ; ne pas inventer des rôles Entra comme déjà provisionnés.

## 4. Exigences non fonctionnelles et recette transverse

Les seuils ci-dessous sont des **objectifs proposés pour la recette du démonstrateur**, pas des performances mesurées ni des engagements de production.

| ID | Exigence / preuve attendue |
|---|---|
| NFR-C01 — Accès | Pour chaque rôle d'une fiche, un accès permis et un accès hors périmètre doivent être exercés côté API, y compris pièce jointe. Zéro lecture/écriture hors droit sur le jeu de recette. |
| NFR-C02 — Rejeu | Rejouer dix fois une commande valide avec la même clé : un seul effet métier durable. Même clé et charge différente : rejet explicite. |
| NFR-C03 — Concurrence | Deux approbations simultanées d'une ressource exclusive ne produisent qu'une réservation ; la seconde reçoit un conflit, sans solde ou capacité négatifs. |
| NFR-C04 — Reprise | Couper la dépendance après décision durable, rétablir puis rejouer : aucun double effet ; état « en attente/échec » visible jusque confirmation. |
| NFR-C05 — Audit | Chaque mutation acceptée ou décision rejetée pertinente cite acteur, objet, version, date et motif. Une trace ne doit contenir ni jeton ni secret. |
| NFR-C06 — Expérience | Parcours critiques utilisables au clavier, focus visible, erreurs associées aux champs, statuts lisibles sans couleur seule ; contrôle à 360 px et sur ordinateur. Ce contrôle ne constitue pas un audit WCAG complet. |
| NFR-C07 — Temps | Pour 100 objets fictifs et cinq utilisateurs simultanés sur une configuration documentée : viser p95 ≤ 2 s sur lecture/commande hors calcul ; calcul interactif borné ≤ 10 s ou tâche suivie/annulable. Mesurer, ne pas annoncer un résultat avant essai. |
| NFR-C08 — IA défaillante | Simuler timeout, 429 et résultat mal formé : aucun fait/ordre inventé, dossier conservé et reprise humaine possible. Ne pas traiter les pièces/messages comme des instructions privilégiées. |
| NFR-C09 — Protection | Photos et documents privés, durée de conservation et suppression approuvées par catégorie avant données réelles ; la démonstration reste fictive. Pas de nouvelle durée réglementaire supposée. |
| NFR-C10 — Non-régression | Rejouer les contrats d'API et procédures existants touchés ; migrations additives et retour arrière documenté. Pas de remplacement des hôtes API IA/opérations par l'atelier de chargement. |

## 5. Décisions bloquantes à valider

| Réf. | Décision nécessaire | Fonction décisionnaire proposée | Périmètre bloqué tant que non tranché |
|---|---|---|---|
| A01 | Texte contractuel, calendrier, prise en charge déclenchante, profil client, prix et barèmes applicables | Produit avec expertise contrat/finance | P02/P03/P16 : pas de montant ou promesse contractuelle affirmative |
| A02 | Mesures et contrôles requis par marchandise, capacités véhicule fiables, condition de quarantaine/levée | Exploitation et qualité | P06/P07/P08 : pas d'affirmation de sécurité physique |
| A03 | Pouvoirs d'approbation, remplaçant, escalade, séparation des tâches, seuils et délais | Direction des opérations/finance | Exécution sensible P09/P11/P12/P15/P16/P19/P21/P22 |
| A04 | Preuves recevables selon remise, absence, refus, perte et avarie ; procédure de contestation | Produit avec qualité/juridique | P10/P15/P16 : pas de refus automatique ou accusation |
| A05 | Conservation, accès des partenaires, canaux et consentements requis selon usage | Gouvernance données et métier | Données réelles et notifications externes |
| A06 | Périmètre carbone, source des facteurs, unités, allocation, activités exclues et hypothèses synthétiques | Référent environnement avec direction réseau | P23 : pas de bilan certifié ni de gain réel annoncé |
| A07 | Données de capacité, calendrier et coûts disponibles ; qualité et fraîcheur acceptables | Exploitation avec données | P03/P05/P09/P17/P23 : options marquées estimées ou non calculables |
| A08 | Objectif de démo prioritaire, contraintes de service non négociables et recette humaine | Produit avec responsable technique | Lancement de nouveaux chantiers d'implémentation |

Les arbitrages sont référencés dans les fiches ; leur présence n'est ni une approbation ni une nouvelle tâche automatiquement attribuée. Les décisions actées et le suivi seront reportés dans le hub d'exploitation, selon le fonctionnement du projet.
