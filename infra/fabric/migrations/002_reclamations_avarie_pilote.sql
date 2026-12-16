-- Apply after 001_avarie_pilote.sql, on the dev transaction database only.
IF OBJECT_ID(N'avarie_pilote.Reclamations', N'U') IS NULL
    CREATE TABLE avarie_pilote.Reclamations (
        Id uniqueidentifier NOT NULL CONSTRAINT PK_AvariePiloteReclamations PRIMARY KEY,
        ColisId int NOT NULL REFERENCES dbo.Colis(Id),
        Scenario varchar(24) NOT NULL,
        ConstatId uniqueidentifier NULL REFERENCES avarie_pilote.Constats(Id),
        Motif varchar(24) NOT NULL,
        MotifRevue varchar(32) NOT NULL,
        DecisionId uniqueidentifier NOT NULL,
        VersionPolitique varchar(64) NOT NULL,
        OuvertPar sysname NOT NULL,
        OuvertUtc datetime2(7) NOT NULL DEFAULT SYSUTCDATETIME(),
        CONSTRAINT CK_AvariePiloteReclamationScenario CHECK (Scenario IN
            ('damaged', 'missing-reference')),
        CONSTRAINT CK_AvariePiloteMotif CHECK (Motif IN
            ('damage', 'delay', 'loss', 'delivery_dispute', 'billing', 'other', 'unknown')),
        CONSTRAINT CK_AvariePiloteMotifRevue CHECK (MotifRevue IN
            ('classifier_unavailable', 'reference_missing', 'triage_needs_review',
             'damage_requires_review'))
    );
GO

CREATE OR ALTER PROCEDURE avarie_pilote.PreparerReclamation
    @Id uniqueidentifier, @ColisId int, @Scenario varchar(24),
    @ConstatId uniqueidentifier, @Existe bit OUTPUT
AS
BEGIN
    SET NOCOUNT ON;
    IF @Id IS NULL OR @Scenario IS NULL OR @Scenario NOT IN ('damaged', 'missing-reference')
        THROW 51004, 'Reclamation pilote invalide.', 1;
    IF NOT EXISTS (SELECT 1 FROM avarie_pilote.Perimetre WHERE ColisId = @ColisId
                   AND Operateur = ORIGINAL_LOGIN())
        THROW 51001, 'Colis introuvable ou hors du perimetre pilote.', 1;
    IF @ConstatId IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM avarie_pilote.Constats WHERE Id = @ConstatId AND ColisId = @ColisId
        AND Suggestion IS NOT NULL
    )
        THROW 51002, 'Reference de constat indisponible.', 1;

    SET @Existe = 0;
    IF EXISTS (SELECT 1 FROM avarie_pilote.Reclamations WITH (UPDLOCK, HOLDLOCK) WHERE Id = @Id)
    BEGIN
        IF NOT EXISTS (SELECT 1 FROM avarie_pilote.Reclamations
                       WHERE Id = @Id AND ColisId = @ColisId AND Scenario = @Scenario
                       AND (ConstatId = @ConstatId OR ConstatId IS NULL AND @ConstatId IS NULL))
            THROW 51005, 'Reference de reclamation indisponible.', 1;
        SET @Existe = 1;
    END;
END;
GO

CREATE OR ALTER PROCEDURE avarie_pilote.EscaladerReclamation
    @Id uniqueidentifier, @ColisId int, @Scenario varchar(24), @ConstatId uniqueidentifier,
    @Motif varchar(24), @MotifRevue varchar(32), @DecisionId uniqueidentifier,
    @VersionPolitique varchar(64)
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;
    BEGIN TRANSACTION;
    DECLARE @Existe bit;
    EXEC avarie_pilote.PreparerReclamation @Id, @ColisId, @Scenario, @ConstatId, @Existe OUTPUT;
    IF @Existe = 0
        INSERT avarie_pilote.Reclamations
            (Id, ColisId, Scenario, ConstatId, Motif, MotifRevue, DecisionId, VersionPolitique, OuvertPar)
        VALUES
            (@Id, @ColisId, @Scenario, @ConstatId, @Motif, @MotifRevue, @DecisionId,
             @VersionPolitique, ORIGINAL_LOGIN());
    COMMIT TRANSACTION;

    SELECT CONVERT(varchar(36), r.Id), r.Motif, r.MotifRevue
    FROM avarie_pilote.Reclamations AS r
    INNER JOIN avarie_pilote.Perimetre AS p
        ON p.ColisId = r.ColisId AND p.Operateur = ORIGINAL_LOGIN()
    WHERE r.Id = @Id;
END;
GO

CREATE OR ALTER PROCEDURE avarie_pilote.FileSupport
AS
BEGIN
    SET NOCOUNT ON;
    SELECT TOP (50) CONVERT(varchar(36), r.Id), r.ColisId, r.Scenario, r.Motif, r.MotifRevue,
           CONVERT(varchar(36), r.ConstatId), CONVERT(varchar(33), r.OuvertUtc, 126) + 'Z'
    FROM avarie_pilote.Reclamations AS r
    INNER JOIN avarie_pilote.Perimetre AS p
        ON p.ColisId = r.ColisId AND p.Operateur = ORIGINAL_LOGIN()
    ORDER BY r.OuvertUtc, r.Id;
END;
GO

IF DATABASE_PRINCIPAL_ID(N'avarie_pilote_support') IS NULL
    CREATE ROLE avarie_pilote_support;
GRANT EXECUTE ON OBJECT::avarie_pilote.PreparerReclamation TO avarie_pilote_operateur;
GRANT EXECUTE ON OBJECT::avarie_pilote.EscaladerReclamation TO avarie_pilote_operateur;
GRANT EXECUTE ON OBJECT::avarie_pilote.FileSupport TO avarie_pilote_support;
GRANT EXECUTE ON OBJECT::avarie_pilote.Lire TO avarie_pilote_support;
