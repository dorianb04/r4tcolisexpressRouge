-- Apply once with a deployment identity, never with the runtime API identity.
-- Simulation-only tables; business parcel and tour tables stay unchanged.
SET NOCOUNT ON;
SET XACT_ABORT ON;

IF OBJECT_ID(N'dbo.TransportSimulationVehicleEnergyProfiles', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.TransportSimulationVehicleEnergyProfiles (
        vehicle_id varchar(64) NOT NULL PRIMARY KEY,
        payload nvarchar(max) NOT NULL,
        CONSTRAINT CK_TransportSimulationVehicleEnergyProfiles_Json CHECK (ISJSON(payload) = 1)
    );
END;

IF OBJECT_ID(N'dbo.TransportSimulationLots', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.TransportSimulationLots (
        id varchar(64) NOT NULL PRIMARY KEY,
        payload nvarchar(max) NOT NULL,
        CONSTRAINT CK_TransportSimulationLots_Json CHECK (ISJSON(payload) = 1),
        CONSTRAINT CK_TransportSimulationLots_Synthetic
            CHECK (JSON_VALUE(payload, '$.simulation') IS NOT NULL
                   AND JSON_VALUE(payload, '$.simulation') = 'true')
    );
END;

IF OBJECT_ID(N'dbo.TransportSimulationPlans', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.TransportSimulationPlans (
        id varchar(36) NOT NULL PRIMARY KEY,
        owner varchar(100) NOT NULL,
        version int NOT NULL,
        payload nvarchar(max) NOT NULL,
        CONSTRAINT CK_TransportSimulationPlans_Version CHECK (version >= 0),
        CONSTRAINT CK_TransportSimulationPlans_Json CHECK (ISJSON(payload) = 1)
    );
    CREATE INDEX IX_TransportSimulationPlans_Owner
        ON dbo.TransportSimulationPlans(owner);
END;

IF OBJECT_ID(N'dbo.TransportSimulationDailyBudgets', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.TransportSimulationDailyBudgets (
        depot_id varchar(64) NOT NULL,
        service_date date NOT NULL,
        mode varchar(16) NOT NULL,
        reference_cents int NOT NULL,
        cap_cents int NOT NULL,
        committed_cents int NOT NULL,
        opened_by varchar(100) NOT NULL,
        opened_at varchar(40) NOT NULL,
        CONSTRAINT PK_TransportSimulationDailyBudgets PRIMARY KEY (depot_id, service_date),
        CONSTRAINT CK_TransportSimulationDailyBudgets_Amounts
            CHECK (reference_cents > 0 AND cap_cents >= 0 AND committed_cents >= 0),
        CONSTRAINT CK_TransportSimulationDailyBudgets_Mode CHECK (mode IN ('normal', 'sensitive'))
    );
END;

IF OBJECT_ID(N'dbo.TransportSimulationReservations', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.TransportSimulationReservations (
        parcel_id varchar(64) NOT NULL PRIMARY KEY,
        plan_id varchar(36) NOT NULL,
        CONSTRAINT FK_TransportSimulationReservations_Plan
            FOREIGN KEY (plan_id) REFERENCES dbo.TransportSimulationPlans(id)
    );
    CREATE INDEX IX_TransportSimulationReservations_Plan
        ON dbo.TransportSimulationReservations(plan_id);
END;

IF OBJECT_ID(N'dbo.TransportSimulationPlanningCatalogs', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.TransportSimulationPlanningCatalogs (
        id varchar(64) NOT NULL PRIMARY KEY,
        payload nvarchar(max) NOT NULL,
        CONSTRAINT CK_TransportSimulationPlanningCatalogs_Json CHECK (ISJSON(payload) = 1),
        CONSTRAINT CK_TransportSimulationPlanningCatalogs_Simulation
            CHECK (JSON_VALUE(payload, '$.simulation') IS NOT NULL
                   AND JSON_VALUE(payload, '$.simulation') = 'true')
    );
END;

IF OBJECT_ID(N'dbo.TransportSimulationReturns', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.TransportSimulationReturns (
        id varchar(36) NOT NULL PRIMARY KEY,
        owner varchar(100) NOT NULL,
        lot_id varchar(64) NOT NULL,
        reference varchar(64) NOT NULL,
        payload nvarchar(max) NOT NULL,
        CONSTRAINT UQ_TransportSimulationReturns_Reference UNIQUE (owner, lot_id, reference),
        CONSTRAINT CK_TransportSimulationReturns_Json CHECK (ISJSON(payload) = 1),
        CONSTRAINT CK_TransportSimulationReturns_Simulation
            CHECK (JSON_VALUE(payload, '$.simulation') IS NOT NULL
                   AND JSON_VALUE(payload, '$.simulation') = 'true')
    );
    CREATE INDEX IX_TransportSimulationReturns_Owner ON dbo.TransportSimulationReturns(owner);
END;

IF OBJECT_ID(N'dbo.TransportSimulationReturnReservations', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.TransportSimulationReturnReservations (
        return_id varchar(36) NOT NULL PRIMARY KEY,
        plan_id varchar(36) NOT NULL,
        CONSTRAINT FK_TransportSimulationReturnReservations_Return
            FOREIGN KEY (return_id) REFERENCES dbo.TransportSimulationReturns(id),
        CONSTRAINT FK_TransportSimulationReturnReservations_Plan
            FOREIGN KEY (plan_id) REFERENCES dbo.TransportSimulationPlans(id)
    );
    CREATE INDEX IX_TransportSimulationReturnReservations_Plan
        ON dbo.TransportSimulationReturnReservations(plan_id);
END;
GO

CREATE OR ALTER VIEW dbo.TransportSimulationOrders AS
SELECT l.id AS lot_id, p.*
FROM dbo.TransportSimulationLots AS l
CROSS APPLY OPENJSON(l.payload, '$.parcels')
WITH (
    id varchar(64) '$.id',
    length_cm int '$.length_cm',
    width_cm int '$.width_cm',
    height_cm int '$.height_cm',
    weight_kg decimal(8,3) '$.weight_kg',
    revenue_cents int '$.revenue_cents',
    sla_refund_percent int '$.sla_refund_percent',
    due date '$.due',
    occasion date '$.occasion',
    reports int '$.reports',
    available bit '$.available',
    damage_hold bit '$.damage_hold',
    fragile bit '$.fragile',
    can_rotate bit '$.can_rotate',
    can_tilt bit '$.can_tilt',
    stackable bit '$.stackable',
    max_supported_load_kg decimal(8,3) '$.max_supported_load_kg',
    stop int '$.stop'
) AS p;
GO

CREATE OR ALTER VIEW dbo.TransportSimulationStops AS
SELECT l.id AS lot_id, s.*
FROM dbo.TransportSimulationLots AS l
CROSS APPLY OPENJSON(l.payload, '$.route_stops')
WITH (
    stop int '$.stop', name nvarchar(80) '$.name',
    longitude float '$.longitude', latitude float '$.latitude'
) AS s;
GO
