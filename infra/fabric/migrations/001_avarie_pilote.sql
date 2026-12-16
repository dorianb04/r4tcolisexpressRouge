-- Apply only to the verified R4T dev SQL Database (not the analytics endpoint).
IF SCHEMA_ID(N'avarie_pilote') IS NULL
    EXEC (N'CREATE SCHEMA avarie_pilote AUTHORIZATION dbo');
GO

IF OBJECT_ID(N'avarie_pilote.Perimetre', N'U') IS NULL
    CREATE TABLE avarie_pilote.Perimetre (
        ColisId int NOT NULL REFERENCES dbo.Colis(Id),
        Operateur sysname NOT NULL,
        CONSTRAINT PK_AvariePilotePerimetre PRIMARY KEY (ColisId, Operateur)
    );

IF OBJECT_ID(N'avarie_pilote.Constats', N'U') IS NULL
    CREATE TABLE avarie_pilote.Constats (
        Id uniqueidentifier NOT NULL CONSTRAINT PK_AvariePiloteConstats PRIMARY KEY,
        ColisId int NOT NULL REFERENCES dbo.Colis(Id),
        PhotoSha256 char(64) NOT NULL,
        OuvertPar sysname NOT NULL,
        OuvertUtc datetime2(7) NOT NULL CONSTRAINT DF_AvariePiloteOuverture DEFAULT SYSUTCDATETIME(),
        Suggestion varchar(16) NULL,
        Deploiement varchar(64) NULL,
        VersionConsigne varchar(32) NULL,
        SuggestionUtc datetime2(7) NULL,
        ConstatHumain varchar(16) NULL,
        ValidePar sysname NULL,
        ValideUtc datetime2(7) NULL,
        CONSTRAINT CK_AvariePiloteSuggestion CHECK (Suggestion IN
            ('none_visible', 'crushed', 'torn', 'unusable', 'uncertain', 'unavailable')),
        CONSTRAINT CK_AvariePiloteConstat CHECK (ConstatHumain IN
            ('none_visible', 'crushed', 'torn', 'unusable', 'uncertain'))
    );
GO

CREATE OR ALTER PROCEDURE avarie_pilote.Ouvrir
    @Id uniqueidentifier, @ColisId int, @PhotoSha256 char(64)
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;
    BEGIN TRANSACTION;

    IF @Id IS NULL OR @PhotoSha256 IS NULL OR @PhotoSha256 LIKE '%[^0-9a-f]%'
        THROW 51000, 'Reference de preuve invalide.', 1;
    IF NOT EXISTS (SELECT 1 FROM avarie_pilote.Perimetre WHERE ColisId = @ColisId
                   AND Operateur = ORIGINAL_LOGIN())
        THROW 51001, 'Colis introuvable ou hors du perimetre pilote.', 1;

    IF NOT EXISTS (SELECT 1 FROM avarie_pilote.Constats WITH (UPDLOCK, HOLDLOCK) WHERE Id = @Id)
        INSERT avarie_pilote.Constats (Id, ColisId, PhotoSha256, OuvertPar)
        VALUES (@Id, @ColisId, @PhotoSha256, ORIGINAL_LOGIN());
    ELSE IF NOT EXISTS (SELECT 1 FROM avarie_pilote.Constats WHERE Id = @Id
                        AND ColisId = @ColisId AND PhotoSha256 = @PhotoSha256)
        THROW 51002, 'Reference de constat indisponible.', 1;

    COMMIT TRANSACTION;
    SELECT Suggestion FROM avarie_pilote.Constats WHERE Id = @Id;
END;
GO

CREATE OR ALTER PROCEDURE avarie_pilote.EnregistrerSuggestion
    @Id uniqueidentifier, @Suggestion varchar(16), @Deploiement varchar(64),
    @VersionConsigne varchar(32)
AS
BEGIN
    SET NOCOUNT ON;
    IF @Suggestion IS NULL OR @Deploiement IS NULL OR @VersionConsigne IS NULL
        THROW 51000, 'Resultat de suggestion incomplet.', 1;

    UPDATE c SET Suggestion = @Suggestion, Deploiement = @Deploiement,
                 VersionConsigne = @VersionConsigne, SuggestionUtc = SYSUTCDATETIME()
    FROM avarie_pilote.Constats AS c
    INNER JOIN avarie_pilote.Perimetre AS p
        ON p.ColisId = c.ColisId AND p.Operateur = ORIGINAL_LOGIN()
    WHERE c.Id = @Id AND c.Suggestion IS NULL;

    SELECT c.Suggestion FROM avarie_pilote.Constats AS c
    INNER JOIN avarie_pilote.Perimetre AS p
        ON p.ColisId = c.ColisId AND p.Operateur = ORIGINAL_LOGIN()
    WHERE c.Id = @Id;
    IF @@ROWCOUNT = 0
        THROW 51002, 'Reference de constat indisponible.', 1;
END;
GO

CREATE OR ALTER PROCEDURE avarie_pilote.Valider
    @Id uniqueidentifier, @Observation varchar(16)
AS
BEGIN
    SET NOCOUNT ON;
    IF @Observation IS NULL
        THROW 51000, 'Observation humaine manquante.', 1;

    UPDATE c SET ConstatHumain = @Observation,
                 ValidePar = ORIGINAL_LOGIN(), ValideUtc = SYSUTCDATETIME()
    OUTPUT inserted.ConstatHumain
    FROM avarie_pilote.Constats AS c
    INNER JOIN avarie_pilote.Perimetre AS p
        ON p.ColisId = c.ColisId AND p.Operateur = ORIGINAL_LOGIN()
    WHERE c.Id = @Id AND c.Suggestion IS NOT NULL AND c.ValideUtc IS NULL;
    IF @@ROWCOUNT = 0
        THROW 51003, 'Constat indisponible, incomplet ou deja valide.', 1;
END;
GO

CREATE OR ALTER PROCEDURE avarie_pilote.Lire
    @Id uniqueidentifier
AS
BEGIN
    SET NOCOUNT ON;
    SELECT c.ColisId, c.PhotoSha256, c.Suggestion, c.Deploiement, c.VersionConsigne,
           c.ConstatHumain, CONVERT(varchar(33), c.OuvertUtc, 126) + 'Z',
           CONVERT(varchar(33), c.ValideUtc, 126) + 'Z'
    FROM avarie_pilote.Constats AS c
    INNER JOIN avarie_pilote.Perimetre AS p
        ON p.ColisId = c.ColisId AND p.Operateur = ORIGINAL_LOGIN()
    WHERE c.Id = @Id;
    IF @@ROWCOUNT = 0
        THROW 51002, 'Reference de constat indisponible.', 1;
END;
GO

-- Membership and parcel bindings are explicitly assigned by the dev data owner.
IF DATABASE_PRINCIPAL_ID(N'avarie_pilote_operateur') IS NULL
    CREATE ROLE avarie_pilote_operateur;
GRANT EXECUTE ON OBJECT::avarie_pilote.Ouvrir TO avarie_pilote_operateur;
GRANT EXECUTE ON OBJECT::avarie_pilote.EnregistrerSuggestion TO avarie_pilote_operateur;
GRANT EXECUTE ON OBJECT::avarie_pilote.Valider TO avarie_pilote_operateur;
GRANT EXECUTE ON OBJECT::avarie_pilote.Lire TO avarie_pilote_operateur;
