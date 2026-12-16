# Acheminement et exceptions — P09 à P13

> Cible MOA/MOE 0.1, soumise au [socle commun](socle-commun.md). Les règles déjà écrites dans le démonstrateur restent des références, pas des preuves d'industrialisation.

<a id="p09"></a>
## P09 — Tournées et transferts inter-dépôts

**BG-P09-001 / MOA.** Acheminer les colis dans un plan faisable avec continuité de garde et respect des engagements. Pilote : exploitation transport ; planificateur et responsables de dépôts réalisent.

**Existant / écart.** Transferts, routes de test, propositions et positions simulées sont codés et exercés localement selon le guide. Pas d'optimisation multi-arrêts complète ou de recette Maps/Entra/cloud intégrée démontrée. Sources : DEC-003/005, guide technique.

**Entrée → sortie.** Demande, capacités, disponibilités, arrêts, contraintes et engagements → plan approuvé puis confirmations de départ, transferts et réceptions ; toute rupture devient une exception.

**Parcours.** Assembler livraisons, collectes et retours → vérifier distances et calendriers → calculer des candidats → coupler avec P08 → approuver une version → diffuser aux équipes → confirmer les gardes à chaque transfert → comparer réalisé/prévu → ouvrir P11 en cas d'écart.

**États.** Brouillon → proposé → approuvé → diffusé → en exécution → terminé/partiellement exécuté/interrompu. Chaque transfert possède en parallèle départ, réception attendue puis réception confirmée/contestée.

| Règle | Contenu |
|---|---|
| RG-P09-001 E | Pas de replanification opérationnelle sans approbation requise ; l'approbation porte sur une version définie. |
| RG-P09-002 E | Un transfert reste ouvert jusqu'à confirmation par l'acteur entrant autorisé ; le GPS ne clôt pas la garde. |
| RG-P09-003 T | Horaires, charge par segment, ouvertures et ressources indisponibles sont des contraintes, pas des pénalités que l'optimiseur peut ignorer. |
| RG-P09-004 E/T | Route inaccessible ou données obsolètes : résultat explicite non calculable ; aucun trajet de test substitué silencieusement en cloud. |

| Exigence | Règle → recette |
|---|---|
| FR-P09-001 : le système doit distinguer proposition approuvée et tournée réellement exécutée. | RG-P09-001 → AC-P09-001 |
| FR-P09-002 : le système doit maintenir un transfert ouvert jusqu'à réception confirmée par le bon périmètre. | RG-P09-002 → AC-P09-002 |
| FR-P09-003 : le calculateur doit exclure les candidats incompatibles avec les ressources et horaires déclarés. | RG-P09-003/004 → AC-P09-003 |

**MOE.** Réutiliser Operations/Mobility/Route/Transfer, adaptateur Maps et journal. P05/P08/P12 partagent capacités et version du plan ; pas de solveurs indépendants qui promettent le même véhicule. LLM explique ; calculateur/solveur établit la faisabilité.

**Recette.** AC-P09-001 : étant donné une proposition approuvée, quand le chauffeur n'a pas confirmé le départ, alors la tournée n'est pas annoncée exécutée. AC-P09-002 : étant donné un départ vers Lyon, quand un utilisateur non autorisé à Lyon tente la réception, alors le transfert reste ouvert. AC-P09-003 : étant donné un véhicule indisponible sur le créneau, quand les plans sont calculés, alors il n'est pas affecté.

**Mesure / incrément.** Kilomètres par remise réussie ; transferts confirmés / transferts démarrés ; engagements tenus. Démo suivante : petite tournée multi-arrêts faisable et rapprochée du chargement. Arbitrages A02/A03/A07 et limites de conduite applicables.

<a id="p10"></a>
## P10 — Livraison et remise au premier passage

**BG-P10-001 / MOA.** Obtenir une remise autorisée et prouvée, pas gonfler un compteur de statuts livrés. Pilote : responsable de distribution ; chauffeur réalise ; destinataire choisit parmi les options permises.

**Existant / écart.** Chargement, remise avec photo décodée et tentative sont exercés localement. Pas de preuve de tous les choix destinataire, relais ou gains au premier passage. Sources : FR-007/009, DEC-009/010, guide technique.

**Entrée → sortie.** Colis sous garde chauffeur, arrêt autorisé, consignes et restrictions → remise confirmée ou tentative échouée avec prochaine action.

**Parcours.** Présenter l'arrêt au chauffeur à l'arrêt → vérifier restrictions et option acceptée → confirmer résultat structuré → recueillir la preuve adaptée → faire confirmer la mutation durable → clôturer association camion si remise → sinon proposer nouvelle présentation, relais autorisé ou retour.

**États.** À présenter → tentative en cours → remis/absent/refusé/accès impossible/adresse à corriger/avarie/autre. Un échec ouvre une action distincte ; « livré » ne sert pas à cacher une remise non prouvée.

| Règle | Contenu |
|---|---|
| RG-P10-001 E | Un rappel reçu avant remise interdit celle-ci même si le colis était chargé ou le plan approuvé. |
| RG-P10-002 E/A | Toute tentative possède résultat et preuve adaptée ; la preuve d'absence n'est pas une signature de destinataire absent. Modalités à confirmer A04. |
| RG-P10-003 E | GPS proche ou photo seule ne suffisent pas à conclure à une remise certaine ou à une fraude. |
| RG-P10-004 T | Une nouvelle option n'est acquise qu'après accord requis et vérification de sa faisabilité ; pas de dépôt non autorisé « par défaut ». |

| Exigence | Règle → recette |
|---|---|
| FR-P10-001 : le système doit revérifier les restrictions au moment de confirmer la remise. | RG-P10-001 → AC-P10-001 |
| FR-P10-002 : le système doit exiger le résultat structuré et la preuve adaptée à la tentative. | RG-P10-002/003 → AC-P10-002 |
| FR-P10-003 : le système doit conserver une alternative en proposition avant accord requis. | RG-P10-004 → AC-P10-003 |

**MOE.** Application terrain et API Operations, preuve privée avec accès borné, suivi P14, actions P11/P12. Si connexion perdue, l'écran indique « non synchronisé » ; une stratégie hors ligne est à concevoir avant usage réel, sans annoncer un succès serveur.

**Recette.** AC-P10-001 : étant donné un rappel arrivé après chargement, quand la remise est confirmée, alors elle est refusée. AC-P10-002 : étant donné une tentative « absent », quand la saisie est ouverte, alors elle ne réclame pas une signature du destinataire absent mais la preuve autorisée configurée. AC-P10-003 : étant donné une proposition de relais non acceptée, quand le suivi est consulté, alors elle n'est pas affichée comme destination confirmée.

**Mesure / incrément.** Premières remises réussies / premières tentatives éligibles, avec exclusions explicites ; re-présentations / colis. Démo : choix fictif, faisabilité, consentement et résultat. Arbitrages A04/A05 et gestion réseau intermittente.

<a id="p11"></a>
## P11 — Gestion des imprévus

**BG-P11-001 / MOA.** Passer de l'alerte à une résolution confirmée, sans confondre explication, décision et action. Pilote : tour de contrôle ; équipes terrain exécutent.

**Existant / écart.** Collecteur, qualification/explication IA, GPS/retards simulés et propositions existent par briques ; raccordements et exécution intégrée restent à prouver. Sources : FR-010 à 013, DEC-004/005, `src/r4t_ai/workflow.py`.

**Entrée → sortie.** Incident sourcé ou contrainte nouvelle → périmètre qualifié, responsable et action ; clôture seulement après résultat observable.

**Parcours.** Dédupliquer → qualifier faits et incertitudes → appliquer blocages conservatoires autorisés → rechercher colis/tournées concernés → estimer impacts → informer P14 → comparer alternatives faisables → faire approuver → transmettre les ordres → confirmer exécution → vérifier et clôturer. Sans IA, conserver le dossier et instruire humainement.

**États.** Reçu → à qualifier → impact établi/incertain → action proposée → approuvée/refusée → en exécution → vérification → clos. « En attente de décision » a une échéance et un remplaçant selon délégation.

| Règle | Contenu |
|---|---|
| RG-P11-001 E | La gravité et les seuils de confiance guident la revue ; leurs valeurs restent versionnées et à calibrer. |
| RG-P11-002 E | La sécurité peut imposer un blocage sans attendre l'optimisation ; l'absence de décideur ne lève pas ce blocage. |
| RG-P11-003 E | Toute replanification exige validation humaine prévue ; un commentaire IA n'est pas un ordre appliqué. |
| RG-P11-004 E/T | Un incident n'établit ni faute, ni force majeure, ni exclusion d'indemnité ; ces examens relèvent de P15/P16. |

| Exigence | Règle → recette |
|---|---|
| FR-P11-001 : le système doit orienter une qualification incertaine vers une file humaine avec ses sources. | RG-P11-001 → AC-P11-001 |
| FR-P11-002 : le système doit maintenir un blocage applicable jusqu'à sa levée autorisée. | RG-P11-002 → AC-P11-002 |
| FR-P11-003 : le système doit distinguer une alternative approuvée de son exécution confirmée. | RG-P11-003/004 → AC-P11-003 |

**MOE.** Collector → Incident/Case → moteurs d'impact P09/P14 → API de proposition → commande autorisée. Réutiliser audit/outbox et preuve SQL autorisée, pas de données de dossier fournies sans contrôle par l'appelant. En panne d'IA ou d'annuaire, échec explicite et revue humaine, pas un faux périmètre d'impact complet.

**Recette.** AC-P11-001 : étant donné une qualification sous le seuil actif, quand elle est reçue, alors le dossier attend un humain. AC-P11-002 : étant donné un rappel et un timeout d'optimisation, quand la livraison est tentée, alors le blocage demeure. AC-P11-003 : étant donné une alternative approuvée mais non accusée par l'exécutant, quand le dossier est consulté, alors elle n'est pas marquée exécutée.

**Mesure / incrément.** Délai réception → responsable ; délai → résultat confirmé ; exceptions échues ouvertes. Démo : un incident, une alternative, une approbation et un résultat prouvé. Arbitrages A03/A07 et périmètre réel des incidents coachs.

<a id="p12"></a>
## P12 — Retours, refus et rappels

**BG-P12-001 / MOA.** Récupérer et restituer au bon acteur les colis concernés, avec continuité de garde. Pilote : responsable retours ; tour autorise ; chauffeur et dépôt réalisent.

**Existant / écart.** Rappel ciblé, remise refusée, instruction de retour et réception prouvée sont démontrés localement selon le guide. Pas de collecte optimisée des retours ou de logistique inverse complète.

**Entrée → sortie.** Refus, rappel, instruction expéditeur ou échec qualifié → destination de retour autorisée, transport, réception et disposition finale confirmées.

**Parcours.** Qualifier motif → vérifier pouvoir de demander et destination → maintenir restrictions → approuver l'instruction → planifier avec P05/P09 → confirmer mouvements et réception P06 → décider restitution/remise en stock/autre traitement autorisé → informer P14/P15.

**États.** Retour demandé → à autoriser → autorisé → collecte/acheminement → reçu → disposition à confirmer → clos. Un rappel post-livraison crée un nouveau parcours ; l'ancienne livraison n'est pas effacée.

| Règle | Contenu |
|---|---|
| RG-P12-001 E | Retour autorisé et livraison interdite peuvent coexister ; les restrictions visent des opérations précises. |
| RG-P12-002 E | Recevoir le retour ne lève pas le rappel et ne clôt pas automatiquement la décision sur la marchandise. |
| RG-P12-003 T | Une demande ne vaut pas autorisation ; la destination est vérifiée et ne provient pas d'une adresse libre non confirmée. |
| RG-P12-004 A | Marchandises dangereuses, destruction, frais de retour et responsabilités nécessitent une procédure spécialisée ; hors démo initiale. |

| Exigence | Règle → recette |
|---|---|
| FR-P12-001 : le système doit permettre un retour autorisé sans permettre la livraison bloquée. | RG-P12-001 → AC-P12-001 |
| FR-P12-002 : le système doit maintenir la restriction après réception jusqu'à décision de disposition. | RG-P12-002 → AC-P12-002 |
| FR-P12-003 : le système doit refuser l'exécution d'une instruction de retour sans destination autorisée. | RG-P12-003 → AC-P12-003 |

**MOE.** Réutiliser ReturnInstruction logique, Constraint, Transfer et preuves Operations ; liens vers commande initiale et nouvelle route, sans nouvel identifiant physique contradictoire. L'IA peut préparer le dossier, pas décider une destruction ni envoyer un ordre réel.

**Recette.** AC-P12-001 : étant donné un rappel avec retour approuvé, quand le chauffeur agit, alors le retour est possible mais pas la remise au destinataire. AC-P12-002 : étant donné le retour reçu, quand aucune levée n'existe, alors le blocage reste actif. AC-P12-003 : étant donné une destination non validée, quand le départ retour est demandé, alors il est refusé avec le motif.

**Mesure / incrément.** Retours reçus / retours autorisés échus ; délai jusqu'à disposition ; gardes non confirmées. Démo suivante : un refus hors rappel jusqu'à restitution. Arbitrages A02/A03 et facturation éventuelle vers P21.

<a id="p13"></a>
## P13 — International et partenaires

**BG-P13-001 / MOA.** Assurer un transfert transfrontalier documenté et traçable, sans simuler une autorisation douanière. Pilote : responsable international ; partenaires et expert douane consultés.

**Existant / écart.** Documents de référence et données de pays existent ; aucune chaîne internationale automatisée démontrée. Le document ICAO indexé ne constitue pas le texte de la convention applicable.

**Entrée → sortie.** Envoi international, marchandise déclarée, pays, partenaire et documents → transfert autorisé et accusé, ou dossier incomplet/bloqué avec responsable.

**Parcours.** Déterminer le régime à instruire → vérifier la liste documentaire validée → faire compléter → recueillir validation experte → émettre vers le partenaire → rapprocher accusé et événements → informer le suivi → gérer refus, douane ou retour.

**États.** À documenter → à contrôler → validé pour transmission → remis partenaire → accepté/en attente autorité/refusé → acheminé/retourné. L'absence de réponse d'une autorité est « en attente », pas accord.

| Règle | Contenu |
|---|---|
| RG-P13-001 T | Chaque exigence documentaire cite pays, service, date d'applicabilité et source validée. |
| RG-P13-002 T | Les codes marchandises ou qualifications juridiques proposés par IA restent à confirmer par un acteur compétent. |
| RG-P13-003 E/T | Un message envoyé au partenaire n'est pas un transfert accepté ; préserver les références externes et les accusés. |
| RG-P13-004 A | Régimes, documents, restrictions, responsabilités et délais locaux doivent être validés ; aucun barème juridique universel n'est inventé. |

| Exigence | Règle → recette |
|---|---|
| FR-P13-001 : le système doit identifier les pièces manquantes selon une liste documentaire applicable validée. | RG-P13-001/004 → AC-P13-001 |
| FR-P13-002 : le système doit conserver une qualification IA en proposition avant confirmation experte. | RG-P13-002 → AC-P13-002 |
| FR-P13-003 : le système doit attendre un accusé partenaire avant d'afficher son acceptation. | RG-P13-003 → AC-P13-003 |

**MOE.** Dossier documentaire versionné, références externes, adaptateur partenaire avec signature/authentification et déduplication. Interfaces P04/P09/P14/P15 ; pas d'API douanière supposée accessible. RAG pour trouver une source, pas pour conclure à la conformité.

**Recette.** AC-P13-001 : étant donné une liste fictive imposant une facture absente, quand le contrôle s'exécute, alors le dossier reste incomplet. AC-P13-002 : étant donné un code proposé par IA, quand le dossier est envoyé sans revue requise, alors l'envoi est bloqué. AC-P13-003 : étant donné un timeout partenaire, quand le transfert est consulté, alors il reste en attente d'acceptation.

**Mesure / incrément.** Dossiers complets au premier contrôle / dossiers examinés ; délais de rupture partenaire. Démo : contrôle documentaire fictif pour un corridor, sans transmission externe. Arbitrages A01/A03/A05 et expertise réglementaire.
