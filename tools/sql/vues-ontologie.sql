-- Généré par tools/ontology_export.py depuis src/r4t_ontology/ontology.json — ne pas modifier à la main.
-- Vues de noms métier sur les colonnes codées, pour lier l'ontologie Fabric IQ et son agent de données.
-- NON EXÉCUTÉ : à relire puis appliquer par le responsable des données (CON-007).
-- Une vue par (type d'objet, table source) ; les jointures restent à définir.
IF SCHEMA_ID(N'ontologie') IS NULL EXEC(N'CREATE SCHEMA ontologie');
GO
-- Colis ← dbo.r4t_parcel
CREATE OR ALTER VIEW ontologie.[Colis_r4t_parcel] AS
SELECT
    t.[id] AS [identifiant],
    t.[source_id] AS [id_source],
    t.[stage] AS [etape],
    t.[condition] AS [etat_controle],
    t.[holder] AS [detenteur_confirme],
    t.[reference_eta] AS [eta_reference],
    t.[contract_due] AS [echeance_contractuelle],
    t.[version] AS [version],
    t.[warehouse] AS [colisRattacheA],
    t.[truck] AS [colisABordDe],
    t.[tour] AS [colisAffecteA]
FROM dbo.[r4t_parcel] AS t;
GO
-- Colis ← dbo.Colis
CREATE OR ALTER VIEW ontologie.[Colis_Colis] AS
SELECT DISTINCT
    t.[C01] AS [identifiant],
    t.[Id] AS [id_source],
    t.[C08] AS [longueur],
    t.[C09] AS [largeur],
    t.[C10] AS [hauteur],
    t.[C11] AS [poids],
    t.[C19] AS [statut_source],
    t.[ExpediteurId] AS [colisExpediePar],
    t.[Id] AS [colisDestineA],
    t.[C16] AS [colisLivreDans],
    t.[EntrepotId] AS [colisRattacheA]
FROM dbo.[Colis] AS t;
GO
-- Expéditeur ← dbo.Expediteurs
CREATE OR ALTER VIEW ontologie.[Expediteur_Expediteurs] AS
SELECT
    t.[Id] AS [identifiant],
    t.[C22] AS [code_postal_enlevement],
    t.[C23] AS [ville_enlevement],
    t.[C24] AS [pays_enlevement],
    t.[C22] AS [expediteurSitueDans]
FROM dbo.[Expediteurs] AS t;
GO
-- Expéditeur ← dbo.TypologieClients
CREATE OR ALTER VIEW ontologie.[Expediteur_TypologieClients] AS
SELECT DISTINCT
    t.[TypologieClient] AS [typologie],
    t.[NombreColisAnnuelEstime] AS [volume_annuel_estime]
FROM dbo.[TypologieClients] AS t;
GO
-- Destinataire ← dbo.Colis
CREATE OR ALTER VIEW ontologie.[Destinataire_Colis] AS
SELECT
    t.[Id] AS [identifiant]
FROM dbo.[Colis] AS t;
GO
-- Commune ← dbo.Colis
CREATE OR ALTER VIEW ontologie.[Commune_Colis] AS
SELECT DISTINCT
    t.[C16] AS [code_postal],
    t.[C17] AS [nom],
    t.[C18] AS [pays]
FROM dbo.[Colis] AS t;
GO
-- Commune ← dbo.Expediteurs
CREATE OR ALTER VIEW ontologie.[Commune_Expediteurs] AS
SELECT DISTINCT
    t.[C22] AS [code_postal],
    t.[C23] AS [nom],
    t.[C24] AS [pays]
FROM dbo.[Expediteurs] AS t;
GO
-- Commune ← dbo.Entrepots
CREATE OR ALTER VIEW ontologie.[Commune_Entrepots] AS
SELECT DISTINCT
    t.[C22] AS [code_postal],
    t.[C23] AS [nom],
    t.[C24] AS [pays]
FROM dbo.[Entrepots] AS t;
GO
-- Entrepôt ← dbo.Entrepots
CREATE OR ALTER VIEW ontologie.[Entrepot_Entrepots] AS
SELECT
    t.[Id] AS [identifiant],
    t.[C02] AS [nom],
    t.[C21] AS [adresse],
    t.[C22] AS [code_postal],
    t.[C23] AS [ville],
    t.[C24] AS [pays],
    t.[C22] AS [entrepotSitueDans]
FROM dbo.[Entrepots] AS t;
GO
-- Entrepôt ← dbo.r4t_parcel
CREATE OR ALTER VIEW ontologie.[Entrepot_r4t_parcel] AS
SELECT DISTINCT
    t.[warehouse] AS [code_demonstrateur]
FROM dbo.[r4t_parcel] AS t;
GO
-- Entrepôt ← dbo.r4t_receipt_manifest
CREATE OR ALTER VIEW ontologie.[Entrepot_r4t_receipt_manifest] AS
SELECT DISTINCT
    t.[warehouse] AS [code_demonstrateur]
FROM dbo.[r4t_receipt_manifest] AS t;
GO
-- Camion ← dbo.Camions
CREATE OR ALTER VIEW ontologie.[Camion_Camions] AS
SELECT
    t.[Id] AS [identifiant],
    t.[C02] AS [nom],
    t.[C03] AS [immatriculation],
    t.[EntrepotRattachementId] AS [entrepot_rattachement],
    t.[EntrepotRattachementId] AS [camionRattacheA]
FROM dbo.[Camions] AS t;
GO
-- Camion ← dbo.r4t_route
CREATE OR ALTER VIEW ontologie.[Camion_r4t_route] AS
SELECT DISTINCT
    t.[truck] AS [identifiant]
FROM dbo.[r4t_route] AS t;
GO
-- Mission (tournée) ← dbo.r4t_route
CREATE OR ALTER VIEW ontologie.[Mission_r4t_route] AS
SELECT
    t.[id] AS [identifiant],
    t.[truck] AS [camion],
    t.[duration_seconds] AS [duree_prevue],
    t.[source] AS [source_itineraire],
    t.[started_at] AS [demarree_le],
    t.[completed_at] AS [terminee_le],
    t.[hold_until] AS [retenue_jusqua],
    t.[progress_seconds] AS [progression],
    t.[delay_seconds] AS [retard_cumule],
    t.[geometry] AS [geometrie],
    t.[version] AS [version],
    t.[truck] AS [missionEffectueePar]
FROM dbo.[r4t_route] AS t;
GO
-- Passation de garde ← dbo.r4t_transfer
CREATE OR ALTER VIEW ontologie.[Passation_r4t_transfer] AS
SELECT
    t.[id] AS [identifiant],
    t.[sender] AS [garde_sortante],
    t.[destination] AS [garde_entrante],
    t.[tour] AS [tournee],
    t.[received_at] AS [recue_le],
    t.[parcel_id] AS [passationConcerne],
    t.[destination] AS [passationVersCamion],
    t.[destination] AS [passationVersEntrepot],
    t.[tour] AS [passationPourMission]
FROM dbo.[r4t_transfer] AS t;
GO
-- Événement de colis ← dbo.r4t_event
CREATE OR ALTER VIEW ontologie.[Evenement_r4t_event] AS
SELECT
    t.[id] AS [identifiant],
    t.[action] AS [action],
    t.[actor] AS [acteur],
    t.[occurred_at] AS [survenu_le],
    t.[recorded_at] AS [enregistre_le],
    t.[data] AS [donnees],
    t.[parcel_id] AS [evenementConcerne]
FROM dbo.[r4t_event] AS t;
GO
-- Événement de colis ← dbo.HistoriqueColis
CREATE OR ALTER VIEW ontologie.[Evenement_HistoriqueColis] AS
SELECT DISTINCT
    t.[Id] AS [identifiant],
    t.[C19] AS [action],
    t.[C28] AS [survenu_le],
    t.[C29] AS [commentaire],
    t.[ColisId] AS [evenementConcerne]
FROM dbo.[HistoriqueColis] AS t;
GO
-- Position du camion ← dbo.r4t_position
CREATE OR ALTER VIEW ontologie.[Position_r4t_position] AS
SELECT
    t.[id] AS [identifiant],
    t.[sequence] AS [sequence],
    t.[latitude] AS [latitude],
    t.[longitude] AS [longitude],
    t.[occurred_at] AS [survenue_le],
    t.[eta] AS [eta],
    t.[simulated] AS [simulee],
    t.[tour] AS [positionDe]
FROM dbo.[r4t_position] AS t;
GO
-- Preuve ← dbo.r4t_proof
CREATE OR ALTER VIEW ontologie.[Preuve_r4t_proof] AS
SELECT
    t.[id] AS [identifiant],
    t.[digest] AS [empreinte],
    t.[media_type] AS [type_media],
    t.[purpose] AS [usage],
    t.[used_by] AS [utilisee_par],
    t.[actor] AS [auteur],
    t.[created_at] AS [creee_le],
    t.[parcel_id] AS [preuveDe],
    t.[used_by] AS [preuveJustifie]
FROM dbo.[r4t_proof] AS t;
GO
-- Blocage ← dbo.r4t_constraint
CREATE OR ALTER VIEW ontologie.[Blocage_r4t_constraint] AS
SELECT
    t.[id] AS [identifiant],
    t.[reason] AS [motif],
    t.[source] AS [origine],
    t.[active] AS [actif],
    t.[created_at] AS [cree_le],
    t.[parcel_id] AS [blocageSur]
FROM dbo.[r4t_constraint] AS t;
GO
-- Exception ← dbo.r4t_exception
CREATE OR ALTER VIEW ontologie.[Exception_r4t_exception] AS
SELECT
    t.[id] AS [identifiant],
    t.[kind] AS [nature],
    t.[status] AS [statut],
    t.[owner] AS [responsable],
    t.[next_action] AS [prochaine_action],
    t.[due_at] AS [echeance],
    t.[created_at] AS [creee_le],
    t.[parcel_id] AS [exceptionSur]
FROM dbo.[r4t_exception] AS t;
GO
-- Réclamation ← dbo.r4t_exception
CREATE OR ALTER VIEW ontologie.[Reclamation_r4t_exception] AS
SELECT
    t.[id] AS [identifiant],
    t.[kind] AS [nature],
    t.[status] AS [statut],
    t.[owner] AS [responsable],
    t.[next_action] AS [prochaine_action],
    t.[due_at] AS [echeance],
    t.[created_at] AS [creee_le]
FROM dbo.[r4t_exception] AS t
WHERE t.kind = N'Indemnisation';
GO
-- Réclamation ← dbo.r4t_claim_instruction
CREATE OR ALTER VIEW ontologie.[Reclamation_r4t_claim_instruction] AS
SELECT DISTINCT
    t.[status] AS [statut_instruction],
    t.[assignee] AS [instructeur],
    t.[approved_by] AS [approuvee_par],
    t.[published_response] AS [reponse_publiee],
    t.[version] AS [version]
FROM dbo.[r4t_claim_instruction] AS t;
GO
-- Indemnité ← dbo.r4t_claim_advisory
CREATE OR ALTER VIEW ontologie.[Indemnite_r4t_claim_advisory] AS
SELECT
    t.[id] AS [identifiant],
    t.[result] AS [avis],
    t.[actor] AS [calcule_par],
    t.[recorded_at] AS [calcule_le],
    t.[case_id] AS [reclamationDonneLieuA]
FROM dbo.[r4t_claim_advisory] AS t;
GO
-- Manifeste de réception ← dbo.r4t_receipt_manifest
CREATE OR ALTER VIEW ontologie.[Manifeste_r4t_receipt_manifest] AS
SELECT
    t.[id] AS [identifiant],
    t.[window_start] AS [fenetre_debut],
    t.[window_end] AS [fenetre_fin],
    t.[expected] AS [attendus],
    t.[closed_at] AS [clos_le],
    t.[snapshot] AS [constat],
    t.[version] AS [version],
    t.[warehouse] AS [manifesteAuDepot],
    t.[expected] AS [manifesteAttend]
FROM dbo.[r4t_receipt_manifest] AS t;
GO
-- Dossier qualité ← dbo.r4t_quality_case
CREATE OR ALTER VIEW ontologie.[DossierQualite_r4t_quality_case] AS
SELECT
    t.[id] AS [identifiant],
    t.[status] AS [statut],
    t.[owner] AS [responsable],
    t.[finding] AS [constat],
    t.[scope] AS [perimetre],
    t.[cycle] AS [cycle],
    t.[due_at] AS [echeance],
    t.[version] AS [version],
    t.[parcel_id] AS [dossierQualiteSur]
FROM dbo.[r4t_quality_case] AS t;
GO
-- Imprévu ← dbo.r4t_incident
CREATE OR ALTER VIEW ontologie.[Imprevu_r4t_incident] AS
SELECT
    t.[id] AS [identifiant],
    t.[payload] AS [contenu],
    t.[recorded_at] AS [recu_le]
FROM dbo.[r4t_incident] AS t;
GO
-- Notification ← dbo.r4t_outbox
CREATE OR ALTER VIEW ontologie.[Notification_r4t_outbox] AS
SELECT DISTINCT
    t.[kind] AS [declencheur],
    t.[created_at] AS [planifiee_le],
    t.[payload] AS [notificationDeclencheePar]
FROM dbo.[r4t_outbox] AS t;
GO
-- Décision ← dbo.r4t_claim_command
CREATE OR ALTER VIEW ontologie.[Decision_r4t_claim_command] AS
SELECT
    t.[id] AS [identifiant],
    t.[actor] AS [acteur],
    t.[result] AS [resultat],
    t.[evidence] AS [preuves],
    t.[recorded_at] AS [enregistree_le]
FROM dbo.[r4t_claim_command] AS t;
GO
-- Décision ← dbo.r4t_quality_command
CREATE OR ALTER VIEW ontologie.[Decision_r4t_quality_command] AS
SELECT
    t.[id] AS [identifiant],
    t.[actor] AS [acteur],
    t.[result] AS [resultat],
    t.[evidence] AS [preuves],
    t.[recorded_at] AS [enregistree_le]
FROM dbo.[r4t_quality_command] AS t;
GO
-- Décision ← dbo.r4t_proposal
CREATE OR ALTER VIEW ontologie.[Decision_r4t_proposal] AS
SELECT DISTINCT
    t.[id] AS [identifiant],
    t.[approved_by] AS [acteur],
    t.[approved_at] AS [enregistree_le]
FROM dbo.[r4t_proposal] AS t;
GO
