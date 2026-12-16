# Capacité et fonctions support — P17 à P21

> Cible MOA/MOE 0.1. Aucun de ces parcours augmentés n'est démontré par la présence d'un tableau de bord ou d'un budget Azure. Le [socle commun](socle-commun.md) s'applique.

<a id="p17"></a>
## P17 — Prévision de demande et capacité

**BG-P17-001 / MOA.** Anticiper les saturations assez tôt pour proposer un renfort ou adapter les offres. Pilote : planification réseau ; commerce et dépôts contribuent.

**Existant / écart.** Des politiques saisonnières sélectionnent les colis disponibles ; ce n'est pas une prévision validée sur historique représentatif. Les 4 302 colis synthétiques ne prouvent pas la saisonnalité réelle.

**Entrée → sortie.** Historique horodaté, commandes connues, calendrier, promotions déclarées et capacités → prévisions par zone/période avec intervalle et alertes de déficit, ou qualification « historique insuffisant ».

**Parcours.** Contrôler historique et unités → séparer réalisé/commandé/prévu → découper apprentissage et validation par temps → comparer une référence simple → estimer demande et incertitude → confronter aux ressources réellement disponibles → soumettre des renforts P19/P20 et scénarios P23 → observer l'erreur.

**États.** Jeu à qualifier → prévision calculée → revue → scénario retenu → horizon clos → évalué. Un résultat validé statistiquement n'est pas une commande de capacité.

| Règle | Contenu |
|---|---|
| RG-P17-001 T | Ne pas compter une commande ferme à la fois dans la demande connue et dans un supplément prévisionnel sans règle explicite. |
| RG-P17-002 T | Aucune donnée postérieure à la date de prévision dans l'évaluation historique ; comparer à une référence naïve datée. |
| RG-P17-003 T | Afficher intervalle, horizon, version et qualité ; un intervalle étroit non calibré n'est pas une certitude. |
| RG-P17-004 A | Granularité, historique minimum, coût de sous-capacité et politique de renfort doivent être choisis par l'exploitation. |

| Exigence | Règle → recette |
|---|---|
| FR-P17-001 : le système doit séparer demande connue et demande additionnelle estimée. | RG-P17-001 → AC-P17-001 |
| FR-P17-002 : le système doit évaluer la prévision sur des horizons temporels tenus hors entraînement. | RG-P17-002 → AC-P17-002 |
| FR-P17-003 : le système doit présenter une alerte de déficit sans réserver automatiquement de ressource. | RG-P17-003/004 → AC-P17-003 |

**MOE.** Instantanés agrégés, version de modèle, registre des erreurs et projection de capacité ; interfaces P03/P09/P18/P19/P20/P23. Modèle statistique/prédictif, pas LLM chiffrant librement un volume ; synthèse narrative facultative.

**Recette.** AC-P17-001 : étant donné 100 commandes fermes et une prévision totale de 120, quand la demande additionnelle est affichée selon cette convention, alors elle vaut 20, pas 120. AC-P17-002 : étant donné une observation datée après la coupure de validation, quand le jeu d'apprentissage est construit, alors elle en est exclue. AC-P17-003 : étant donné 120 unités demandées et 100 disponibles, quand l'écart est affiché, alors un déficit de 20 est présenté sans achat.

**Mesure / incrément.** MAE par horizon ; WAPE = somme des erreurs absolues / somme du réalisé si dénominateur non nul ; couverture des intervalles. Démo : historique synthétique étiqueté, référence simple et intervalle, pas de performance industrielle annoncée. Arbitrages A07.

<a id="p18"></a>
## P18 — Gestion et maintenance de flotte

**BG-P18-001 / MOA.** Ne pas affecter un véhicule indisponible et tracer sa remise en service. Pilote : gestionnaire flotte ; atelier réalise ; exploitation adapte les départs.

**Existant / écart.** Référentiel de véhicules présent, pas de télémétrie technique ou de maintenance prédictive démontrée. La position GPS n'est pas un diagnostic mécanique.

**Entrée → sortie.** Signalement, échéance d'entretien ou relevé technique autorisé → immobilisation/contrôle, intervention, puis disponibilité confirmée ou maintien du blocage.

**Parcours.** Enregistrer la source → qualifier l'urgence avec un professionnel → bloquer les affectations concernées → proposer créneau atelier et remplacement → approuver l'intervention → enregistrer les travaux et contrôles → autoriser la remise en service → notifier P09/P17.

**États.** Disponible → signalé → à diagnostiquer → immobilisé/en intervention → à contrôler → remis en service. Le coût accepté ne prouve pas l'aptitude à rouler.

| Règle | Contenu |
|---|---|
| RG-P18-001 T | Une immobilisation interdit l'affectation sur sa période, y compris pour un plan calculé auparavant. |
| RG-P18-002 T | Un score de panne ne vaut ni diagnostic ni autorisation de circulation ; la validation est professionnelle. |
| RG-P18-003 T | L'historique technique et l'acte de remise en service sont conservés sans réécriture du signalement. |
| RG-P18-004 A | Périodicités, contrôles et habilitations sont définis selon parc et règles applicables ; aucun kilométrage légal générique inventé. |

| Exigence | Règle → recette |
|---|---|
| FR-P18-001 : le système doit exclure un véhicule immobilisé des affectations sur sa période. | RG-P18-001 → AC-P18-001 |
| FR-P18-002 : le système doit maintenir un diagnostic IA en proposition avant avis habilité. | RG-P18-002 → AC-P18-002 |
| FR-P18-003 : le système doit exiger une validation de remise en service avant disponibilité. | RG-P18-003/004 → AC-P18-003 |

**MOE.** Asset, indisponibilité, intervention, contrôle, décision ; interface disponibilité P09/P17 et coût P21. Intégration future logiciel atelier à définir. Commencer par maintenance préventive et workflow ; apprentissage prédictif seulement après disponibilité de données techniques.

**Recette.** AC-P18-001 : étant donné un véhicule immobilisé jusqu'à 18 h, quand une tournée de 16 h est affectée, alors l'affectation est refusée. AC-P18-002 : étant donné un score de panne élevé, quand il est reçu, alors il ouvre une revue sans diagnostic affirmatif. AC-P18-003 : étant donné une intervention terminée sans contrôle final, quand la disponibilité est demandée, alors le véhicule reste non libéré.

**Mesure / incrément.** Disponibilité = heures disponibles / heures requises définies ; pannes imprévues / kilomètres observés. Démo : indisponibilité, substitution proposée, remise en service signée. Arbitrages A02/A03/A07.

<a id="p19"></a>
## P19 — Achats et sous-traitance de capacité

**BG-P19-001 / MOA.** Obtenir une capacité réellement confirmée à coût autorisé, avec exigences de service et de preuve. Pilote : achats transport ; exploitation exprime le besoin ; finance valide le budget.

**Existant / écart.** Pas de comparaison/réservation partenaire démontrée. Un appel de modèle ou une recommandation de renfort n'est pas une capacité achetée.

**Entrée → sortie.** Déficit qualifié, corridors, période et exigences → offre approuvée puis capacité confirmée, ou échec/escalade avant l'échéance.

**Parcours.** Formaliser le besoin → sélectionner les partenaires éligibles → demander disponibilités → normaliser offres et surcharges → comparer coût/service/incertitude/carbone sourcé si disponible → approuver → commander dans un canal simulé → attendre acceptation → suivre prestation et rapprochement P21/P22.

**États.** Besoin ouvert → consultation → offres reçues → sélection → approbation → commande transmise → confirmée/refusée/expirée → prestation suivie → rapprochée.

| Règle | Contenu |
|---|---|
| RG-P19-001 T | Une offre doit préciser périmètre, capacité, validité et exclusions ; « disponible » sans date n'est pas une ressource planifiable. |
| RG-P19-002 T | Vérifier les critères obligatoires d'éligibilité avant le classement économique ; l'offre moins chère ne les contourne pas. |
| RG-P19-003 T | Aucun engagement de dépense sans délégation et budget ; une commande envoyée n'est pas une acceptation fournisseur. |
| RG-P19-004 A | Documents partenaires requis, pouvoirs d'achat, limites et critères environnementaux doivent être approuvés. |

| Exigence | Règle → recette |
|---|---|
| FR-P19-001 : le système doit rendre les offres comparables sur un même besoin et exclure les non-éligibles. | RG-P19-001/002 → AC-P19-001 |
| FR-P19-002 : le système doit demander l'approbation requise avant la commande simulée. | RG-P19-003 → AC-P19-002 |
| FR-P19-003 : le système doit exposer uniquement les capacités confirmées au planificateur. | RG-P19-001/003 → AC-P19-003 |

**MOE.** Besoin de capacité, offre/version, qualification partenaire, approbation, commande et accusé ; adaptateurs achat/partenaire à définir. P09 ne consomme pas la liste des simples offres comme stock disponible. IA de lecture des propositions, calcul et décision séparés.

**Recette.** AC-P19-001 : étant donné deux offres dont une manque un critère obligatoire, quand le comparatif est produit, alors elle est signalée non-éligible et non retenable. AC-P19-002 : étant donné un achat hors délégation, quand l'ordre est demandé, alors il reste en attente. AC-P19-003 : étant donné une commande sans accusé, quand P09 lit les capacités, alors cette capacité n'est pas confirmée.

**Mesure / incrément.** Coût par capacité confirmée ; délai de confirmation ; prestations conformes / prestations reçues. Démo : trois offres fictives, comparaison justifiée, approbation et accusé simulé. Arbitrages A03/A07.

<a id="p20"></a>
## P20 — Planning des équipes et formation

**BG-P20-001 / MOA.** Affecter des personnes disponibles et habilitées, avec règles de travail explicites et possibilité de contestation. Pilote : responsable planning ; RH valide le cadre ; équipes confirment les changements.

**Existant / écart.** Pas de processus RH augmenté identifié. Aucun besoin de notation individuelle, d'inférence de santé ou de surveillance comportementale pour ce démonstrateur.

**Entrée → sortie.** Besoin de postes, disponibilités déclarées, habilitations et règles de travail validées → proposition puis planning confirmé ; besoin non couvert explicitement escaladé.

**Parcours.** Agréger le besoin → vérifier habilitations/disponibilités → construire des affectations sans chevauchement → expliquer les contraintes → revue humaine → publier par canal simulé → traiter échange/absence → proposer formation sur une procédure versionnée.

**États.** Besoin → planning proposé → en revue → publié → modification demandée → confirmé → réalisé. Une formation assignée n'est pas une habilitation acquise.

| Règle | Contenu |
|---|---|
| RG-P20-001 T | Aucun chevauchement d'affectation ni dérogation implicite à une règle de travail configurée. |
| RG-P20-002 T | Une habilitation expirée ou inconnue ne satisfait pas un poste qui l'exige. |
| RG-P20-003 E/T | Pas de profilage opaque ni de sanction automatique ; seules données nécessaires et déclarées, avec revue humaine. |
| RG-P20-004 A | Cadre de travail, critères d'équité, modalités de changement et validation des formations doivent être approuvés avant usage réel. |

| Exigence | Règle → recette |
|---|---|
| FR-P20-001 : le système doit signaler les affectations incompatibles avec disponibilité ou habilitation. | RG-P20-001/002 → AC-P20-001 |
| FR-P20-002 : le système doit soumettre une modification de planning aux validations prévues avant confirmation. | RG-P20-004 → AC-P20-002 |
| FR-P20-003 : le système doit distinguer formation proposée et habilitation validée. | RG-P20-002/003 → AC-P20-003 |

**MOE.** Ressources pseudonymisées pour le prototype, habilitations datées, créneaux, affectations et décisions ; contrat de disponibilité vers P05/P09. Pas d'ingestion de données RH réelles. Assistant documentaire pour la procédure, pas évaluateur de personnalité.

**Recette.** AC-P20-001 : étant donné une habilitation expirée, quand un poste la requiert, alors l'affectation est exclue. AC-P20-002 : étant donné un changement proposé sans validations requises, quand le planning est consulté, alors il reste proposé. AC-P20-003 : étant donné une formation lue sans contrôle validant, quand l'habilitation est consultée, alors elle n'est pas acquise.

**Mesure / incrément.** Postes couverts et conformes / postes requis ; changements tardifs ; habilitations à renouveler. Démo : matrice de compétences fictive et explication des conflits. Arbitrages A03/A05, cadre social et données autorisées.

<a id="p21"></a>
## P21 — Facturation, contrôle de gestion et trésorerie

**BG-P21-001 / MOA.** Facturer les prestations justifiées et rapprocher coûts, avoirs et encaissements sans créer de marge fictive présentée comme réelle. Pilote : finance ; facturation réalise ; exploitation confirme les services.

**Existant / écart.** Coûts Azure, recettes fictives et marge de simulation du chargement ne sont pas la comptabilité métier. Aucun rapprochement prestations/factures complet démontré.

**Entrée → sortie.** Commandes/services acceptés, prestations prouvées, coûts et décisions P16 → facture/avoir autorisé, rapprochement et anomalie justifiée.

**Parcours.** Rassembler les prestations facturables → appliquer tarifs versionnés → rapprocher commande/prestation/coût → isoler les écarts → approuver → émettre vers un système simulé → enregistrer retour → rapprocher encaissement/avoir → traiter contestation et correction.

**États.** À facturer → contrôlé/écart → approuvé → émis → accepté/contesté → réglé/partiellement réglé/avoir émis → rapproché.

| Règle | Contenu |
|---|---|
| RG-P21-001 T | Une prestation ou décision ne peut produire deux lignes identiques par simple rejeu ; une correction référence l'écriture d'origine. |
| RG-P21-002 T | La marge exige un périmètre de coûts et une période explicites ; revenu, coût complet et trésorerie sont distincts. |
| RG-P21-003 T | Un avoir ou un paiement ne modifie pas les faits terrain ; les écarts sont rapprochés, pas gommés. |
| RG-P21-004 A | Règles fiscales/comptables, devises, taxes, délégations et système comptable maître doivent être validés ; pas de conformité fiscale revendiquée par ce prototype. |

| Exigence | Règle → recette |
|---|---|
| FR-P21-001 : le système doit produire une seule ligne par événement facturable et règle d'agrégation approuvée. | RG-P21-001 → AC-P21-001 |
| FR-P21-002 : le système doit signaler un coût incomplet avant d'afficher une marge comme complète. | RG-P21-002 → AC-P21-002 |
| FR-P21-003 : le système doit conserver le lien entre écriture corrective et écriture d'origine. | RG-P21-003/004 → AC-P21-003 |

**MOE.** Événement facturable, tarif, ligne, facture, avoir, rapprochement ; export idempotent vers ERP à définir. Écritures financières en décimal, journal immuable et contrôles de période. IA explique un écart ; elle ne poste ni n'altère directement une écriture.

**Recette.** AC-P21-001 : étant donné une prestation déjà intégrée, quand elle est rejouée, alors aucune seconde ligne n'est créée. AC-P21-002 : étant donné un revenu connu sans coût partenaire, quand la marge est affichée, alors son périmètre incomplet est signalé. AC-P21-003 : étant donné un avoir de correction, quand l'audit est ouvert, alors la facture initiale et la décision liée sont retrouvables.

**Mesure / incrément.** Montant non rapproché / montant émis ; corrections / factures ; encours par échéance validée. Démo : rapprochement fictif de dix prestations avec anomalie et avoir simulé. Arbitrages A01/A03 et règles de période.
