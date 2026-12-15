export const INSERT_DRAFT = `
INSERT INTO [dbo].[RegistryPolicies]
([id], [version], [payload], [sha256], [createdAt], [actor], [provenance])
VALUES (@id, @version, @payload, @sha256, SYSUTCDATETIME(), @actor, @provenance)`;

// The unique revision constraint arbitrates concurrent inserts; policy and audit are one row.
export const INSERT_ACTIVATION = `
INSERT INTO [dbo].[RegistryActivations]
([id], [revision], [policyId], [activatedAt], [actor], [reason])
SELECT @id, @nextRevision, p.[id], SYSUTCDATETIME(), @actor, @reason
FROM [dbo].[RegistryPolicies] AS p
WHERE p.[id] = @policyId
AND COALESCE((SELECT MAX(a.[revision]) FROM [dbo].[RegistryActivations] AS a), 0) = @expectedRevision`;
