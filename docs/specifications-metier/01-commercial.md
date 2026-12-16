# Commercialisation et engagement — P01 à P04

> Cible MOA/MOE 0.1. Les [règles communes](socle-commun.md) s'appliquent. Toutes les FR de chaque fiche servent son BG ; E = exigence existante, T = cible proposée, A = arbitrage.

<a id="p01"></a>
## P01 — Prospection et gestion des comptes

**BG-P01-001 / MOA.** Transformer une demande commerciale en besoin logistique qualifié, sans vendre une capacité inexistante. Pilote proposé : direction commerciale ; réalisateur : commercial ; exploitation consultée sur la faisabilité.

**Existant / écart.** L'analyse identifie ce processus nécessaire ; aucun parcours commercial augmenté ni CRM intégré n'a été démontré. Source : analyse métier § 2.A ; inspection de l'arbre `src` sur la révision de référence.

**Entrée → sortie.** Demande ou renouvellement, flux déclarés et autorisation d'usage des données → dossier qualifié transmis à P02, ou clôture motivée. Une opportunité n'est ni une commande ni une réservation de capacité.

**Parcours.** Le commercial enregistre la provenance → identifie le compte → recueille volumes, destinations, saisonnalité et contraintes → distingue déclarations et mesures → sollicite l'exploitation → fait confirmer le besoin → transmet le dossier versionné au devis. Sans réponse, relance selon politique à définir puis suspension ; aucun accord implicite.

**États.** Nouveau → à compléter → qualifié → transmis au devis → gagné/perdu/abandonné. Une demande de changement rouvre une version, pas l'historique signé.

| Règle | Contenu |
|---|---|
| RG-P01-001 T | Un rapprochement probabiliste de comptes est une suggestion ; une fusion demande confirmation et conservation des références d'origine. |
| RG-P01-002 T | Volumes prévisionnels, observations historiques et engagements d'achat sont stockés séparément. |
| RG-P01-003 T | Un besoin sans destination, période ou caractéristiques minimales reste « à compléter » ; l'IA ne remplit pas ces éléments à la place du prospect. |
| RG-P01-004 A | Canal autorisé, rythme de relance et critères d'acceptation d'un compte doivent être approuvés ; aucune campagne réelle dans la démo. |

| Exigence | Règle → recette |
|---|---|
| FR-P01-001 : le système doit produire une fiche de besoin avec la provenance de chaque champ extrait, à réception d'une demande. | RG-P01-002/003 → AC-P01-001 |
| FR-P01-002 : le système doit soumettre les rapprochements incertains à une validation avant fusion. | RG-P01-001 → AC-P01-002 |
| FR-P01-003 : le système doit transmettre au devis uniquement une version confirmée du besoin. | RG-P01-003 → AC-P01-003 |

**MOE / données et interfaces.** Compte, contacts minimisés, autorisations de canal, besoin, pièces et versions ; futur adaptateur CRM à définir. Contrat sortant : ID du besoin/version vers P02. L'IA extrait/résume ; pas d'offre autonome ni d'enrichissement externe non autorisé.

**Recette.** AC-P01-001 : étant donné un mail sans volume, quand il est analysé, alors le champ reste inconnu et sa collecte est demandée. AC-P01-002 : étant donné deux comptes homonymes, quand un rapprochement est proposé, alors aucune fusion n'a lieu avant confirmation. AC-P01-003 : étant donné un besoin non confirmé, quand sa transmission est demandée, alors elle est refusée avec le motif.

**Mesure / premier incrément.** Taux de besoins complets = besoins confirmés complets / besoins examinés ; délai médian de qualification. Démo : trois demandes fictives, extraction avec provenance et transmission simulée. Arbitrages : définition du compte, A05/A07 ; aucun taux de conversion cible inventé.

<a id="p02"></a>
## P02 — Tarification et devis

**BG-P02-001 / MOA.** Proposer un prix explicable pour un service réalisable. Pilote : direction commerciale ; finance valide la politique tarifaire ; exploitation confirme les capacités.

**Existant / écart.** Une grille fictive est envisagée dans HYP-002 et DD-010 ; la recette de chargement n'est pas un devis commercial. Pas de moteur tarifaire intégré démontré.

**Entrée → sortie.** Besoin qualifié, service, caractéristiques et tarifs versionnés → devis daté avec validité, hypothèses, prix et option de service P03, ou résultat « non chiffrable ».

**Parcours.** Valider les données → demander les options réalisables à P03 → appliquer grille et suppléments connus → exposer taxes/exclusions → faire valider toute dérogation → émettre une version → recueillir acceptation ou expiration. Une capacité devenue indisponible impose une nouvelle vérification avant commande.

**États.** Brouillon → données manquantes/à valider → émis → accepté/refusé/expiré/remplacé.

| Règle | Contenu |
|---|---|
| RG-P02-001 T | Même entrée et même grille donnent le même prix ; devise, HT/TTC et arrondi sont explicites. |
| RG-P02-002 T | Remise et supplément doivent citer règle ou délégation ; le LLM n'invente pas de réduction. |
| RG-P02-003 T | Un devis accepté conserve son prix et ses conditions d'origine ; une modification crée une nouvelle version soumise à accord. |
| RG-P02-004 A | Validité, marge plancher, taxes, prix de transport de référence et pouvoirs de remise sont à approuver avec A01/A03. |

| Exigence | Règle → recette |
|---|---|
| FR-P02-001 : le moteur doit restituer les composantes d'un prix pour une grille applicable et complète. | RG-P02-001 → AC-P02-001 |
| FR-P02-002 : le système doit bloquer l'émission d'une remise hors délégation sans approbation. | RG-P02-002/004 → AC-P02-002 |
| FR-P02-003 : le système doit conserver la version acceptée lors d'un changement ultérieur de tarif. | RG-P02-003 → AC-P02-003 |

**MOE.** Objets devis/lignes/tarif/version/approbation ; échanges P01/P03/P04 et référence financière P21. Une option P03 peut être chiffrée à titre exploratoire puis recalculée après sélection : ne pas créer une boucle de dépendance sans point de terminaison. Le prix proposé n'est pas une facture ni une indemnité.

**Recette.** AC-P02-001 : étant donné une grille fictive à 10 € et un supplément autorisé de 2 €, quand le devis est calculé, alors le total vaut exactement 12 € dans la devise déclarée. AC-P02-002 : étant donné une remise sans délégation, quand l'émission est demandée, alors le devis attend une approbation. AC-P02-003 : étant donné un devis accepté, quand la grille change, alors sa version acceptée reste inchangée.

**Mesure / incrément.** Devis corrigés / devis émis ; temps jusqu'au devis complet. Démo : grille synthétique versionnée et cas hors délégation ; pas de tarification dynamique réelle. Décisions : A01/A03 et durée de validité.

<a id="p03"></a>
## P03 — Promesse de livraison réalisable

**BG-P03-001 / MOA.** N'engager que des services compatibles avec la capacité connue, tout en séparant souhait, estimation et contrat. Pilote : direction des opérations ; commercial recueille l'accord client.

**Existant / écart.** La gestion des dates est cadrée dans le processus cible § 3.3 et FR-003 ; pas de calcul de promesse avant acceptation démontré. Les dates pédagogiques du chargement ne constituent pas une réservation de bout en bout.

**Entrée → sortie.** Origine/destination, colis, créneaux, capacité fraîche, calendrier et service → options faisables avec durée de validité et limites, ou refus argumenté. L'engagement ne naît qu'après acceptation et confirmation de disponibilité.

**Parcours.** Vérifier les contraintes → construire des chemins/présentations candidats → vérifier chaque maillon et sa fraîcheur → afficher coût, service et incertitude → sélectionner → réserver selon politique → confirmer avec P04. Si la réservation échoue, reproposer, sans annoncer que le service est acquis.

**États.** À instruire → options proposées → option choisie → réservation en attente → confirmée/expirée/refusée. L'engagement initial reste une référence immuable.

| Règle | Contenu |
|---|---|
| RG-P03-001 E | Une date souhaitée, notamment avant Noël, n'est pas un engagement accepté ; une ETA n'est pas un SLA. |
| RG-P03-002 T | Un maillon sans capacité ou calendrier vérifiables ne permet pas une confirmation ferme. |
| RG-P03-003 T | Deux engagements concurrents ne peuvent consommer la même capacité restante ; une réservation expirée est libérée de façon traçable. |
| RG-P03-004 A | Horizon, durée de réservation, marges de prudence et niveau de service proposé doivent être décidés, pas déduits d'un score IA. |

| Exigence | Règle → recette |
|---|---|
| FR-P03-001 : le système doit exposer les options et motifs d'infaisabilité à partir d'un instantané de capacité identifié. | RG-P03-002 → AC-P03-001 |
| FR-P03-002 : le système doit confirmer l'engagement seulement après réservation réussie de ses ressources requises. | RG-P03-003 → AC-P03-002 |
| FR-P03-003 : le système doit conserver séparément souhait et engagement accepté. | RG-P03-001 → AC-P03-003 |

**MOE.** Projection de capacités de P05/P08/P09/P17, calendrier, adresses, version des contraintes ; optimiseur déterministe et réservations transactionnelles. L'IA explique les alternatives sans fabriquer des maillons ou transformer une probabilité en garantie.

**Recette.** AC-P03-001 : étant donné un dépôt fermé sur le seul passage possible, quand les options sont calculées, alors aucune option utilisant ce passage n'est confirmable. AC-P03-002 : étant donné une dernière place et deux confirmations simultanées, quand elles sont exécutées, alors une seule obtient la réservation. AC-P03-003 : étant donné un souhait au 24/12 et une acceptation au 26/12, quand le dossier est consulté, alors les deux dates distinctes restent visibles.

**Mesure / incrément.** Engagements initiaux tenus / engagements observables ; confirmations échouant après sélection / sélections. Démo : deux chemins fictifs à capacité bornée. Arbitrages A01/A07 et politiques de réservation ; ce n'est pas un petit chantier sans données fiables.

<a id="p04"></a>
## P04 — Commande et préparation de l'expédition

**BG-P04-001 / MOA.** Créer un dossier expédiable sans doublon et sans confondre déclaration et prise physique. Pilote : administration des ventes ; expéditeur responsable des déclarations ; exploitation responsable de l'acceptation physique.

**Existant / écart.** Création de colis dans le legacy fourni ; dossier opérationnel additif dans le nouveau code. Pas de nouveau parcours de commande augmenté démontré. Sources : analyse § 2.A, processus cible § 5.1.

**Entrée → sortie.** Devis accepté ou service sélectionné, coordonnées autorisées, caractéristiques et contenu déclaré → commande et étiquette liées à un colis canonique, ou demande de compléments. La prise en charge reste P05/P06.

**Parcours.** Recueillir origine distincte de la destination → contrôler champs, unités et restrictions → faire confirmer les données extraites → vérifier option P03 → créer l'identifiant et l'étiquette → transmettre à l'enlèvement. Une correction après étiquette garde l'ancienne référence réconciliable.

**États.** Brouillon → incomplet/prêt à confirmer → enregistré → étiqueté → confié aux opérations/annulé avant prise en charge. Après prise en charge, une demande d'annulation ouvre P12.

| Règle | Contenu |
|---|---|
| RG-P04-001 T | L'identifiant de commande ne remplace pas l'identifiant de chaque colis ; un envoi peut être multi-colis. |
| RG-P04-002 E | Dimensions/poids déclarés restent distincts des mesures réalisées ; absence de donnée ne vaut pas compatibilité. |
| RG-P04-003 T | Une nouvelle tentative réseau de création conserve le même dossier avec la même clé métier. |
| RG-P04-004 E/T | L'annulation administrative n'efface pas un colis déjà confié ; elle crée une instruction opérationnelle à traiter. |

| Exigence | Règle → recette |
|---|---|
| FR-P04-001 : le système doit signaler les données minimales manquantes avant émission de l'étiquette. | RG-P04-001/002 → AC-P04-001 |
| FR-P04-002 : le système doit réutiliser le dossier créé lors du rejeu de la même commande. | RG-P04-003 → AC-P04-002 |
| FR-P04-003 : le système doit orienter une annulation après prise en charge vers une demande de retour. | RG-P04-004 → AC-P04-003 |

**MOE.** Commande, ParcelRef, déclarations, adresse d'enlèvement distincte, étiquette versionnée, service accepté ; adaptateur legacy à préserver. Extraction documentaire IA facultative, confirmation expéditeur obligatoire ; pas d'écriture SQL directe depuis un agent.

**Recette.** AC-P04-001 : étant donné une masse sans unité, quand l'étiquette est demandée, alors l'incomplétude est affichée. AC-P04-002 : étant donné une création dont la réponse réseau a été perdue, quand elle est rejouée avec la même clé, alors le même colis est renvoyé. AC-P04-003 : étant donné un colis déjà reçu au dépôt, quand la commande est annulée, alors la garde n'est pas effacée et une demande de retour est ouverte.

**Mesure / incrément.** Dossiers corrigés à réception / dossiers reçus ; doublons constatés / commandes. Démo : formulaire fictif, étiquette et adaptation additive. Arbitrages : liste minimale des champs, restrictions de marchandise, A01/A02/A05.
