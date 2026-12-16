-- Development fixtures only. Run with sqlcmd -v CommitChanges=0 (preview)
-- or CommitChanges=1 (apply). No account, schema or archived plan changes.
SET NOCOUNT ON;
SET XACT_ABORT ON;

DECLARE @commit int = TRY_CONVERT(int, '$(CommitChanges)');
IF @commit IS NULL OR @commit NOT IN (0, 1)
    THROW 51000, 'CommitChanges must be 0 (rollback) or 1 (commit).', 1;
IF DB_NAME() <> N'R4TColisExpress-45abf7f0-e176-4309-be92-2fb2b7bd6ddb'
    THROW 51000, 'This correction is restricted to the audited development database.', 1;

DECLARE @destinations TABLE (
    fixture int PRIMARY KEY,
    old_country nvarchar(32),
    old_postcode nvarchar(16),
    old_city nvarchar(64),
    postcode nvarchar(5),
    city nvarchar(64)
);
INSERT INTO @destinations VALUES
    (1, N'Belgique', N'1000', N'Bruxelles', N'59000', N'Lille'),
    (2, N'Suisse', N'1201', N'Geneve', N'74000', N'Annecy'),
    (3, N'Allemagne', N'10115', N'Berlin', N'67000', N'Strasbourg'),
    (4, N'Espagne', N'28001', N'Madrid', N'66000', N'Perpignan'),
    (5, N'Italie', N'20121', N'Milan', N'06000', N'Nice'),
    (6, N'Royaume-Uni', N'SW1A 1AA', N'Londres', N'76000', N'Rouen'),
    (7, N'Pays-Bas', N'1012 AB', N'Amsterdam', N'80000', N'Amiens'),
    (8, N'Portugal', N'1100-001', N'Lisbonne', N'64100', N'Bayonne'),
    (9, N'Canada', N'H2X 1Y4', N'Montreal', N'35000', N'Rennes'),
    (10, N'Etats-Unis', N'10001', N'New York', N'44000', N'Nantes');

DECLARE @parcels TABLE (
    id int PRIMARY KEY,
    sender_id int,
    fixture int,
    old_street nvarchar(256),
    old_postcode nvarchar(16),
    old_city nvarchar(64),
    old_country nvarchar(32)
);
DECLARE @customers TABLE (
    id int PRIMARY KEY,
    old_total decimal(19,2),
    old_annual decimal(19,2),
    old_calculated_at datetime2,
    new_total decimal(19,2)
);
DECLARE @parcel_count bigint;
DECLARE @updated_parcels int;
DECLARE @updated_customers int;

BEGIN TRY
    BEGIN TRANSACTION;
    SELECT @parcel_count = COUNT_BIG(*) FROM dbo.Colis WITH (UPDLOCK, HOLDLOCK);

    INSERT INTO @parcels
    SELECT c.Id, c.ExpediteurId, d.fixture, c.C15, c.C16, c.C17, c.C18
    FROM dbo.Colis c
    JOIN @destinations d ON c.C18 = d.old_country
        AND c.C16 = d.old_postcode AND c.C17 = d.old_city
        AND c.C15 = CONCAT(d.fixture, N' Example Street')
        AND c.C14 = CONCAT(N'logistique-test-international-', d.fixture, N'@example.invalid')
    WHERE c.Id BETWEEN 3201 AND 3300;

    IF EXISTS (
        SELECT 1 FROM dbo.Colis c
        WHERE (c.C18 IS NULL OR c.C18 NOT IN (N'France', N'FR'))
          AND NOT EXISTS (SELECT 1 FROM @parcels p WHERE p.id = c.Id)
    )
        THROW 51001, 'Unrecognized destination: review it; never rewrite real customer data.', 1;
    IF EXISTS (
        SELECT 1 FROM dbo.ColisTournees t JOIN @parcels p ON p.id = t.ColisId
    )
        THROW 51002, 'A target parcel has a tour: review linked delivery stops before correction.', 1;

    INSERT INTO @customers (id, old_total, old_annual, old_calculated_at)
    SELECT t.ExpediteurId, t.CoutTotalEnvoisHT, t.CoutAnnuelEstimeHT, t.DateCalculUTC
    FROM dbo.TypologieClients t WITH (UPDLOCK, HOLDLOCK)
    WHERE EXISTS (SELECT 1 FROM @parcels p WHERE p.sender_id = t.ExpediteurId);

    IF EXISTS (
        SELECT 1 FROM @parcels p
        WHERE NOT EXISTS (SELECT 1 FROM @customers t WHERE t.id = p.sender_id)
    ) OR EXISTS (
        SELECT 1 FROM @customers t
        JOIN dbo.TypologieClients c ON c.ExpediteurId = t.id
        OUTER APPLY (
            SELECT SUM(v.CoutBaremeHT) AS total FROM dbo.v_TarificationColis v
            WHERE v.ExpediteurId = t.id
        ) v
        WHERE v.total IS NULL OR t.old_total <> v.total
           OR c.NombreJoursObservation <= 0 OR c.NombreJoursObservation IS NULL
           OR t.old_annual <> ROUND(t.old_total * 365.0 / NULLIF(c.NombreJoursObservation, 0), 2)
           OR t.old_total IS NULL OR t.old_annual IS NULL
    )
        THROW 51003, 'Customer snapshot differs from the audited formula: review before correction.', 1;

    UPDATE c SET
        C15 = CONCAT(p.fixture, N' rue des livraisons fictives'),
        C16 = d.postcode, C17 = d.city, C18 = N'France'
    FROM dbo.Colis c JOIN @parcels p ON p.id = c.Id
    JOIN @destinations d ON d.fixture = p.fixture;
    SET @updated_parcels = @@ROWCOUNT;

    IF EXISTS (
        SELECT 1 FROM dbo.v_TarificationColis v JOIN @parcels p ON p.id = v.ColisId
        WHERE v.CoutBaremeHT IS NULL
    )
        THROW 51004, 'A corrected parcel has no domestic tariff: review dimensions and weight.', 1;

    UPDATE t SET new_total = v.total
    FROM @customers t CROSS APPLY (
        SELECT CAST(SUM(v.CoutBaremeHT) AS decimal(19,2)) AS total
        FROM dbo.v_TarificationColis v WHERE v.ExpediteurId = t.id
    ) v;
    IF EXISTS (
        SELECT 1 FROM @customers t
        JOIN dbo.TypologieClients c ON c.ExpediteurId = t.id
        WHERE t.new_total IS NULL
           OR (c.TypologieClient = N'grand compte'
               AND t.new_total * 365.0 / c.NombreJoursObservation < 1000)
    )
        THROW 51005, 'Customer classification requires review; it is not changed automatically.', 1;

    UPDATE c SET
        CoutTotalEnvoisHT = t.new_total,
        CoutAnnuelEstimeHT = ROUND(t.new_total * 365.0 / c.NombreJoursObservation, 2),
        DateCalculUTC = SYSUTCDATETIME()
    FROM dbo.TypologieClients c JOIN @customers t ON t.id = c.ExpediteurId;
    SET @updated_customers = @@ROWCOUNT;

    IF @parcel_count <> (SELECT COUNT_BIG(*) FROM dbo.Colis)
       OR EXISTS (
           SELECT 1 FROM dbo.Colis
           WHERE C18 IS NULL OR C18 NOT IN (N'France', N'FR')
              OR NULLIF(LTRIM(RTRIM(C15)), N'') IS NULL
              OR NULLIF(LTRIM(RTRIM(C17)), N'') IS NULL
              OR C16 IS NULL OR LEN(C16) <> 5 OR C16 LIKE '%[^0-9]%'
       )
        THROW 51006, 'French destination or parcel-count validation failed.', 1;

    SELECT p.*, c.C15 AS new_street, c.C16 AS new_postcode,
           c.C17 AS new_city, c.C18 AS new_country
    FROM @parcels p JOIN dbo.Colis c ON c.Id = p.id ORDER BY p.id;
    SELECT * FROM @customers ORDER BY id;

    IF @commit = 1
        COMMIT TRANSACTION;
    ELSE
        ROLLBACK TRANSACTION;
    SELECT @commit AS committed, @updated_parcels AS corrected_parcels,
           @updated_customers AS refreshed_customer_estimates;
    SELECT C18 AS delivery_country, COUNT_BIG(*) AS parcel_count
    FROM dbo.Colis GROUP BY C18;
END TRY
BEGIN CATCH
    IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
    THROW;
END CATCH;
