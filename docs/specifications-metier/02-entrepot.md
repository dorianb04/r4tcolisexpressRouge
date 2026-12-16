# Enlèvement et entrepôt — P05 à P08

> Cible MOA/MOE 0.1. Lire le [socle commun](socle-commun.md). L'opérateur conserve la responsabilité du geste ; aucune fonction d'IA ne certifie une sécurité physique.

<a id="p05"></a>
## P05 — Planification des enlèvements

**BG-P05-001 / MOA.** Collecter dans un créneau accepté sans compromettre les remises déjà promises. Pilote : responsable d'exploitation ; planificateur et chauffeur réalisent ; expéditeur confirme l'accès.

**Existant / écart.** Une prise de garde est codée, pas un planificateur conjoint de collectes/livraisons/retours. Source : processus cible § 5.1/5.4 et guide technique.

**Entrée → sortie.** Commandes prêtes, adresses d'enlèvement, créneaux, véhicules, horaires et engagements existants → plan approuvé puis collecte confirmée, ou exception affectée.

**Parcours.** Consolider les demandes → vérifier accessibilité et disponibilité → insérer les collectes dans les parcours candidats → contrôler charge à chaque étape → proposer → approuver → confirmer le créneau → faire constater la collecte et son écart éventuel. Expéditeur absent : tentative tracée puis reprogrammation autorisée.

**États.** Demandé → à qualifier → proposé → approuvé → confirmé au client → réalisé/échoué/annulé. Une collecte « prévue » ne déclenche pas la prise en charge contractuelle.

| Règle | Contenu |
|---|---|
| RG-P05-001 T | La capacité est vérifiée sur chaque segment : une collecte intermédiaire ne peut faire dépasser la charge après l'arrêt. |
| RG-P05-002 E | Le lieu d'enlèvement est distinct du dépôt ou de l'adresse de livraison ; le scan physique établit la prise en charge. |
| RG-P05-003 T | Un créneau déjà accepté ne change pas par simple recalcul ; une alternative requiert l'accord prévu. |
| RG-P05-004 A | Durées de service, accès, temps de conduite/travail et pouvoirs de reprogrammation doivent être renseignés et validés, sans seuil légal inventé. |

| Exigence | Règle → recette |
|---|---|
| FR-P05-001 : le système doit rejeter les insertions dépassant la capacité sur un segment. | RG-P05-001 → AC-P05-001 |
| FR-P05-002 : le système doit conserver le statut « prévu » jusqu'à réception d'une preuve de collecte. | RG-P05-002 → AC-P05-002 |
| FR-P05-003 : le système doit soumettre un changement de créneau accepté à confirmation. | RG-P05-003 → AC-P05-003 |

**MOE.** Service de planification partagé avec P09, calendrier P20, caractéristiques P04, disponibilité P18/P19 ; sortie `PickupPlan` versionnée, sans seconde affectation indépendante. L'IA peut structurer une consigne d'accès ; solveur et validation contrôlent la faisabilité.

**Recette.** AC-P05-001 : étant donné 800 kg déjà à bord, une collecte de 300 kg et une limite validée de 1 000 kg, quand l'insertion est calculée, alors elle est exclue sur ce segment. AC-P05-002 : étant donné une tournée approuvée non exécutée, quand le client consulte son colis, alors il n'est pas annoncé pris en charge. AC-P05-003 : étant donné un créneau confirmé, quand une alternative est proposée, alors le créneau confirmé reste en vigueur sans accord.

**Mesure / incrément.** Collectes dans le créneau / collectes avec créneau confirmé ; kilomètres par collecte réussie. Démo : insertion de trois demandes fictives dans une tournée. Arbitrages A02/A03/A07 et temps de service.

<a id="p06"></a>
## P06 — Réception, identification et contrôle

**BG-P06-001 / MOA.** Savoir ce qui a réellement été reçu, sous quelle garde, avec quels contrôles et restrictions. Pilote : responsable de dépôt ; quai réalise ; qualité autorise le traitement des écarts.

**Existant / écart actualisé.** `src/operations/receipts.py` ajoute un manifeste d'attendus figé, le rapprochement attendu/reçu/absent/inattendu et une clôture conservée comme instantané. Une réception ultérieure reste possible et rend l'ancienne clôture périmée sans la réécrire. `tests/unit/test_receipt_manifests.py` couvre cet incrément exercé localement. Les mesures physiques inconnues restent inconnues ; ni pesée automatisée, quarantaine physique complète, levée autoritative de blocage ni lecture d'étiquette par vision ne sont ainsi démontrées. Un contrôle conforme ou un rapprochement ne lève jamais seul une contrainte. **Codé et exercé localement, processus cible partiel ; déploiement et recette cloud non attestés dans cette fiche.** Voir les [états et la recette bornée](README.md#4-parcours-transverses-à-recetter).

**Entrée → sortie.** Transfert attendu ou colis inattendu physiquement présenté → rapprochement, garde confirmée si prise effective, contrôles renseignés, puis libération autorisée ou mise à l'écart suivie. Un colis refusé avant prise de garde doit être distingué d'un colis reçu mais bloqué.

**Parcours.** Identifier l'opérateur et le quai → scanner la référence → rapprocher attendu/reçu → qualifier un inconnu sans inventer son identité → confirmer la garde → relever les contrôles requis selon risque → enregistrer mesures avec unité et instrument → ouvrir l'écart → placer en zone bloquée si nécessaire → faire décider traitement/libération → transférer vers P07. Après fenêtre de réception, les attendus absents deviennent des écarts, pas automatiquement des pertes.

**États.** Attendu → présenté → identifié/identité à résoudre → reçu sous garde → contrôlé → libéré ou bloqué/en instruction → libéré/retour autorisé. La **garde**, le **contrôle** et le **blocage** sont trois dimensions, pas un seul statut.

| Règle | Contenu |
|---|---|
| RG-P06-001 E | Sortie et réception sont deux événements ; un rapprochement prévu ne prouve pas une présence physique. |
| RG-P06-002 E/T | L'inspection apparente décrit seulement ce qui est contrôlé ; ni intérieur du colis, ni poids non mesuré, ni innocuité ne sont garantis. |
| RG-P06-003 T | Un reçu inattendu ouvre une investigation ; il n'est pas rattaché définitivement à un colis sur une simple ressemblance d'étiquette. |
| RG-P06-004 E/T | Un résultat conforme ne lève pas un blocage actif ; la levée exige une instruction autorisée, son périmètre et sa preuve. |
| RG-P06-005 A | Liste des contrôles obligatoires, tolérances, instruments, zone et autorité de quarantaine à valider avec A02. L'absence de mesure ne vaut pas conformité. |

| Exigence | Règle → recette |
|---|---|
| FR-P06-001 : le système doit produire les catégories attendu/reçu, attendu absent et reçu inattendu pour un manifeste et une fenêtre définis. | RG-P06-001/003 → AC-P06-001 |
| FR-P06-002 : le système doit conserver chaque contrôle avec périmètre, source, unité éventuelle et résultat inconnu/conforme/anomalie. | RG-P06-002/005 → AC-P06-002 |
| FR-P06-003 : le système doit refuser la libération d'un colis bloqué sans instruction de levée autorisée. | RG-P06-004 → AC-P06-003 |

**MOE.** Réutiliser Parcel/Transfer/Constraint/Proof/Event et le manifeste implémenté (`ReceiptManifest`, commandes dans `src/parcel_core/database.py`). Les observations instrumentées et décisions de levée restent à concevoir ; une donnée absente n'est pas produite par le rapprochement. Zone physique et emplacement logique concordent par confirmation opérateur. OCR facultatif avec score et confirmation ; aucune ouverture de barrière, commande de balance ou automate supposée.

**Recette.** AC-P06-001 : étant donné A/B attendus et A/C reçus, quand le manifeste est clôturé, alors B est absent et C inattendu. AC-P06-002 : étant donné un contrôle apparent sans pesée, quand le dossier est consulté, alors le poids mesuré reste inconnu. AC-P06-003 : étant donné un blocage avarie et un nouveau contrôle conforme, quand la sortie est tentée sans levée autorisée, alors elle reste interdite.

**Mesure / incrément.** Réceptions rapprochées / réceptions ; écarts sans responsable / écarts ouverts ; temps jusqu'à décision. Incrément réalisé : attendu/reçu et clôture figée ; mesures manuelles complètes et décision de levée tracée restent dans la cible, pas dans la livraison revendiquée. Arbitrages A02/A03/A04.

<a id="p07"></a>
## P07 — Tri et stockage temporaire

**BG-P07-001 / MOA.** Maintenir chaque colis localisable et disponible pour son prochain départ sans masquer les blocages. Pilote : responsable d'entrepôt ; agents de tri réalisent.

**Existant / écart.** Garde et chargement sont adjacents ; pas de moteur d'emplacements ni de WMS augmenté démontré. Source : analyse § 2.B et code opérationnel examiné.

**Entrée → sortie.** Réception identifiée, restrictions, prochain départ et capacité des zones → emplacement confirmé et ordre de préparation, ou mise à l'écart/investigation.

**Parcours.** Lire contraintes et échéance → proposer une zone admissible → réserver sa capacité → confirmer le dépôt physique → surveiller attente et changements de départ → demander prélèvement → confirmer sortie de zone. Emplacement plein ou scan absent : exception explicite et recherche terrain.

**États.** À orienter → emplacement proposé → stocké confirmé → à prélever → prélevé. Recherche et quarantaine restent visibles en parallèle ; une proposition ne change pas le lieu confirmé.

| Règle | Contenu |
|---|---|
| RG-P07-001 T | Un colis n'a qu'un emplacement confirmé actif ; tout déplacement clôt l'ancien et ouvre le nouveau dans la même opération. |
| RG-P07-002 E/T | Les zones interdites ou incompatibles sont exclues avant optimisation des distances de manutention. |
| RG-P07-003 T | Un colis sans mouvement au-delà d'un seuil validé ouvre une action nominative ; il n'est pas automatiquement déclaré perdu. |
| RG-P07-004 A | Capacités des zones, compatibilités et seuils d'attente doivent être définis ; aucune capacité infinie implicite. |

| Exigence | Règle → recette |
|---|---|
| FR-P07-001 : le système doit proposer uniquement des emplacements compatibles disposant de capacité. | RG-P07-002/004 → AC-P07-001 |
| FR-P07-002 : le système doit changer l'emplacement confirmé uniquement au scan de déplacement autorisé. | RG-P07-001 → AC-P07-002 |
| FR-P07-003 : le système doit ouvrir une action de recherche pour une attente dépassant le seuil configuré. | RG-P07-003 → AC-P07-003 |

**MOE.** Référentiel zones/emplacements et journal de mouvements, consommant contraintes P06/P22 et départs P08/P09. Une projection de stock n'est pas une nouvelle vérité de garde. Heuristique déterministe ; IA pour explication d'écart, pas pour déclarer où se trouve un colis non observé.

**Recette.** AC-P07-001 : étant donné une zone pleine et une libre compatible, quand le tri est demandé, alors la zone pleine n'est pas proposée. AC-P07-002 : étant donné une destination proposée sans scan, quand le stock est consulté, alors le dernier emplacement confirmé subsiste. AC-P07-003 : étant donné le seuil fictif configuré de 60 minutes et 61 minutes sans mouvement, quand la surveillance s'exécute, alors une action unique de recherche est ouverte.

**Mesure / incrément.** Colis à emplacement confirmé / colis sous garde dépôt ; délai de préparation ; recherches par 100 colis. Démo : trois zones fictives, mouvement et alerte d'attente. Arbitrages A02/A07 ; seuil de recette ≠ politique approuvée.

<a id="p08"></a>
## P08 — Chargement des véhicules

**BG-P08-001 / MOA.** Construire un départ exécutable qui protège les engagements et l'accès aux colis, sans dépasser capacités ou budget autorisé. Pilote : responsable de dépôt ; préparateur réalise ; superviseur approuve.

**Existant / écart actualisé.** L'Atelier simule placement 3D, supports, séquence, réservation unique et budget dépôt/jour. L'estimation CO₂ du véhicule/départ a été ajoutée dans la même interface, avec hypothèses énergétiques versionnées et stockage de simulation Fabric ; ce n'est pas le comparateur des trois réseaux P23. Les essais locaux et la création/relecture des profils Fabric sont rapportés par leurs propriétaires, non rejoués par cette actualisation documentaire. Le portail propose un accès à cet Atelier existant, sans nouveau service créé pour CO₂. **Codé et testé comme simulation ; déploiement et recette cloud non attestés ici, aucun chargement physique ni robot commandé.** Voir les [états de preuve](README.md#distinguer-codé-testé-déployé-et-vérifié).

**Entrée → sortie.** Colis disponibles, contraintes, véhicule fiable, arrêts, prochaine présentation confirmée et enveloppe → proposition 3D versionnée puis approbation/réservations ; chargement physique confirmé séparément.

**Parcours.** Sélectionner la politique → écarter les incompatibles → protéger les départs utiles → construire plusieurs placements et séquences → expliquer exclusions et limites de recherche → approuver avec relecture des blocages/budget → réserver atomiquement → guider les confirmations → rapprocher prévu/chargé avant départ. Une variation exige un nouveau contrôle ; jamais de contournement par un autre écran.

**États.** Proposition → bloquée/approvable → approuvée → chargement commencé → chargé → départ confirmé. Annulation avant premier chargement avec libération atomique ; après, procédure de déchargement/replanification à instruire, pas effacement.

| Règle | Contenu |
|---|---|
| RG-P08-001 E | Sécurité, dimensions dans les trois axes, masse, orientations, supports et accès au déchargement priment sur l'objectif économique. |
| RG-P08-002 E | Réserver chaque colis dans un seul plan actif ; cumuler les suppléments dans une enveloppe commune dépôt/jour. |
| RG-P08-003 E | Sans prochaine présentation confirmée, ne pas inventer le dernier départ utile ; approbation bloquée dans le prototype. |
| RG-P08-004 E | Plan proposé, simulation de chargement et chargement physique sont des objets distincts ; un résultat heuristique n'est pas une preuve d'optimum. |
| RG-P08-005 A | Les valeurs saisonnières et la fiche véhicule contradictoire exigent validation. Le plafond SLA conditionnel n'est ni un coût attendu ni une décision P16. |

| Exigence | Règle → recette |
|---|---|
| FR-P08-001 : le moteur doit restituer un placement et une séquence respectant les contraintes déclarées, ou les motifs de non-placement. | RG-P08-001/004 → AC-P08-001 |
| FR-P08-002 : le système doit réserver colis et supplément budgétaire dans une transaction d'approbation. | RG-P08-002 → AC-P08-002 |
| FR-P08-003 : le système doit interdire l'approbation si le prochain départ utile est indéterminable faute de calendrier. | RG-P08-003 → AC-P08-003 |

**MOE.** Réutiliser `src/api/app/{planner,packing,store,sla}.py` et l'UI de chargement ; adaptateur aux commandes/gardes à définir sans confondre tables de simulation et tables opérationnelles. Interface P09 fournit arrêts validés ; P06/P22 fournissent blocages. Optimisation déterministe, explications IA facultatives.

**Recette.** AC-P08-001 : étant donné un colis du premier arrêt derrière un colis indéplaçable d'un arrêt suivant, quand le plan est construit, alors ce placement n'est pas approuvable. AC-P08-002 : étant donné un même colis dans deux propositions concurrentes, quand les deux approbations arrivent, alors une seule réserve le colis. AC-P08-003 : étant donné un planning sans prochaine présentation, quand l'approbation est demandée, alors elle échoue avec le calendrier manquant identifié.

**Mesure / incrément.** Remplissage volumique = volume chargé / volume utile ; engagements protégés embarqués / admissibles ; écart plan/réel. Prochain incrément proposé : adapter un instantané autorisé et réconcilier la confirmation physique, pas commander un robot. Arbitrages A02/A03/A07 et hébergement indépendant.
