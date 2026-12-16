-- Extraction en lecture seule pour le tableau de bord du SLA (tools/sla_dashboard.py, FR-023).
-- Aucune donnée personnelle : ni nom, ni adresse postale, ni e-mail, ni téléphone.
-- Exécution : sqlcmd ... -W -s "|" -w 4000 -i tools/sql/extraction_sla.sql -o extraction.psv
SET NOCOUNT ON;
WITH ev AS (
  SELECT h.ColisId,
    MIN(CASE WHEN h.C19 = N'Enregistre' THEN h.C28 END) AS enregistre_le,
    MIN(CASE WHEN h.C19 = N'EnTransit' THEN h.C28 END) AS pris_en_charge_le,
    MIN(CASE WHEN h.C19 = N'Livre'
              OR (h.C19 = N'EnTransit' AND (h.C29 LIKE N'Destinataire absent%' OR h.C29 LIKE N'Acces impossible%'))
              OR (h.C19 = N'Retourne' AND h.C29 LIKE N'%refus%') THEN h.C28 END) AS premiere_presentation_le,
    MIN(CASE WHEN h.C19 = N'Livre' THEN h.C28 END) AS livre_le,
    MAX(CASE WHEN h.C19 = N'EnTransit' AND (h.C29 LIKE N'Destinataire absent%') THEN 1 ELSE 0 END) AS a_eu_absence,
    MAX(CASE WHEN h.C19 = N'EnTransit' AND (h.C29 LIKE N'Acces impossible%') THEN 1 ELSE 0 END) AS a_eu_acces_impossible,
    MAX(CASE WHEN h.C19 = N'Retourne' AND h.C29 LIKE N'%refus%' THEN 1 ELSE 0 END) AS a_eu_refus
  FROM dbo.HistoriqueColis h GROUP BY h.ColisId
)
SELECT c.Id AS colis_id, c.ExpediteurId AS expediteur_id,
  ISNULL(t.TypologieClient, N'inconnu') AS typologie_client,
  ISNULL(t.NombreColisAnnuelEstime, 0) AS colis_annuels_estimes,
  c.C08 AS longueur_cm, c.C09 AS largeur_cm, c.C10 AS hauteur_cm, c.C11 AS poids_kg,
  e.C22 AS cp_enlevement, e.C23 AS ville_enlevement, e.C24 AS pays_enlevement,
  c.C16 AS cp_livraison, c.C17 AS ville_livraison, c.C18 AS pays_livraison,
  c.C19 AS etat_courant,
  CONVERT(varchar(19), ev.enregistre_le, 126) AS enregistre_le,
  CONVERT(varchar(19), ev.pris_en_charge_le, 126) AS pris_en_charge_le,
  CONVERT(varchar(19), ev.premiere_presentation_le, 126) AS premiere_presentation_le,
  CONVERT(varchar(19), ev.livre_le, 126) AS livre_le,
  ev.a_eu_absence, ev.a_eu_acces_impossible, ev.a_eu_refus,
  v.CoutBaremeHT AS cout_bareme_vue_ht
FROM dbo.Colis c
JOIN dbo.Expediteurs e ON e.Id = c.ExpediteurId
LEFT JOIN dbo.TypologieClients t ON t.ExpediteurId = c.ExpediteurId
LEFT JOIN ev ON ev.ColisId = c.Id
LEFT JOIN dbo.v_TarificationColis v ON v.ColisId = c.Id
ORDER BY c.Id;
