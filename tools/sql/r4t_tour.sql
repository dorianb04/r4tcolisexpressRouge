SET NOCOUNT ON;
-- Additive tables for the Rayfin control tower (CON-007: never alters existing objects).
IF OBJECT_ID(N'dbo.r4t_tour_snapshot', N'U') IS NULL
CREATE TABLE dbo.r4t_tour_snapshot (
  id INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_r4t_tour_snapshot PRIMARY KEY,
  kind NVARCHAR(20) NOT NULL,
  scenario NVARCHAR(60) NOT NULL,
  as_of DATETIME2(0) NOT NULL,
  payload NVARCHAR(MAX) NOT NULL CONSTRAINT CK_r4t_tour_snapshot_json CHECK (ISJSON(payload) = 1),
  created_at DATETIME2(0) NOT NULL CONSTRAINT DF_r4t_tour_snapshot_created DEFAULT SYSUTCDATETIME(),
  CONSTRAINT UQ_r4t_tour_snapshot UNIQUE (kind, scenario, as_of)
);
IF OBJECT_ID(N'dbo.r4t_tour_answer', N'U') IS NULL
CREATE TABLE dbo.r4t_tour_answer (
  id INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_r4t_tour_answer PRIMARY KEY,
  question_id NVARCHAR(100) NOT NULL,
  variable NVARCHAR(100) NULL,
  answer NVARCHAR(20) NOT NULL,
  object_ref NVARCHAR(100) NULL,
  answered_at DATETIME2(0) NOT NULL CONSTRAINT DF_r4t_tour_answer_at DEFAULT SYSUTCDATETIME(),
  answered_by_oid NVARCHAR(64) NOT NULL,
  answered_by_name NVARCHAR(200) NULL,
  answered_by_role NVARCHAR(60) NOT NULL
);
SELECT name, create_date FROM sys.tables WHERE name LIKE N'r4t[_]tour[_]%';
-- Policy stamp on each governed action (own new table only).
IF COL_LENGTH(N'dbo.r4t_tour_answer', N'policy_ref') IS NULL
  ALTER TABLE dbo.r4t_tour_answer ADD policy_ref NVARCHAR(160) NULL;
IF COL_LENGTH(N'dbo.r4t_tour_answer', N'motif') IS NULL
  ALTER TABLE dbo.r4t_tour_answer ADD motif NVARCHAR(500) NULL;
