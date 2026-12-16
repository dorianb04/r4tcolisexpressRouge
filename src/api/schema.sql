-- Apply once with a deployment identity, never with the runtime API identity.
-- Simulation-only tables; business parcel and tour tables stay unchanged.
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
