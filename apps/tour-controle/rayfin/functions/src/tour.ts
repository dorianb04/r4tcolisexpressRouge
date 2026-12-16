import sql from 'mssql';
import type { AudienceType, RayfinContext } from '@microsoft/fabric-user-data-functions';
import type { AppSchema } from '../../data/schema.js';
import { ROLE_ACTIONS, actionsOf, authorize, requiredAction, rolesOf, type Caller } from './roles.js';

// Parcel database R4TColisExpress (item 45abf7f0-e176-4309-be92-2fb2b7bd6ddb), reached with the
// app identity token (ctx.Tokens.Sql). Writes go to the additive dbo.r4t_tour_answer table only.
const SERVER = 'qzovzsba4mme5lekugg2h4vvju-yafhkf35mzmeplznvdd7tu2ffa.database.fabric.microsoft.com';
const DATABASE = 'R4TColisExpress-45abf7f0-e176-4309-be92-2fb2b7bd6ddb';

const INSERT_ANSWER = `
INSERT INTO dbo.r4t_tour_answer
  (question_id, variable, answer, object_ref, answered_by_oid, answered_by_name, answered_by_role, policy_ref, motif)
OUTPUT INSERTED.id, INSERTED.policy_ref, INSERTED.answered_at
SELECT @questionId, @action, @answer, @objectRef, @sujet, @nom, @role,
  (SELECT TOP 1 CONCAT(JSON_VALUE(s.payload, '$.policy_version'), N' · ', JSON_VALUE(s.payload, '$.source_effective'))
   FROM dbo.r4t_tour_snapshot AS s WHERE s.kind = N'politique' ORDER BY s.as_of DESC, s.id DESC),
  @motif`;

const ID = /^[\w:.-]{1,100}$/u;
type Ctx = RayfinContext<AppSchema> | RayfinContext<AppSchema, AudienceType.Sql>;
type SqlCtx = RayfinContext<AppSchema, AudienceType.Sql>;

function callerOf(ctx: Ctx): Caller {
  const claims = ctx.getClaims() as { email?: string };
  return { sub: ctx.user.id, email: String(claims.email ?? '') };
}

export function capabilitiesOf(ctx: RayfinContext<AppSchema>) {
  const caller = callerOf(ctx);
  const { roles, nom } = rolesOf(caller);
  const actions = actionsOf(roles);
  const refus = Object.fromEntries([...new Set(Object.values(ROLE_ACTIONS).flat())]
    .filter((a) => !actions.includes(a))
    .map((a) => [a, `Réservé aux rôles : ${Object.entries(ROLE_ACTIONS)
      .filter(([, v]) => v.includes(a)).map(([k]) => k).join(', ')}`]));
  return { sujet: caller.sub, nom, roles, actions, refus };
}

export async function recordAnswer(questionId: string, reponse: string, ctx: SqlCtx) {
  if (!ID.test(questionId ?? '')) throw new Error('400 — question_id invalide.');
  if (!/^[\w-]{1,20}$/u.test(reponse ?? '')) throw new Error('400 — réponse invalide.');
  return recordAction(requiredAction(questionId, reponse), questionId, reponse, null, ctx);
}

export async function recordDecision(
  action: 'plan.valider' | 'plan.refuser' | 'enlevement.affecter', objectId: string, motif: string | null,
  ctx: SqlCtx,
) {
  if (!ID.test(objectId ?? '')) throw new Error('400 — identifiant invalide.');
  if (action === 'plan.refuser' && !(motif ?? '').trim()) throw new Error('400 — motif de refus obligatoire.');
  const prefix = action === 'enlevement.affecter' ? 'enlevement' : 'plan';
  const answer = action === 'plan.refuser' ? 'refuser' : 'valider';
  return recordAction(action, `${prefix}:${objectId}`, answer, motif?.trim().slice(0, 500) ?? null, ctx);
}

async function recordAction(action: string, questionId: string, answer: string, motif: string | null, ctx: SqlCtx) {
  const caller = callerOf(ctx);
  const { role, nom } = authorize(caller, action);
  const objectRef = questionId.includes(':') ? questionId.split(':').slice(1).join(':') : questionId;
  const pool = await new sql.ConnectionPool({
    server: SERVER, database: DATABASE,
    options: { encrypt: true, trustServerCertificate: false },
    authentication: { type: 'azure-active-directory-access-token', options: { token: ctx.Tokens.Sql } },
  }).connect();
  try {
    const result = await pool.request()
      .input('questionId', sql.NVarChar(100), questionId)
      .input('action', sql.NVarChar(100), action)
      .input('answer', sql.NVarChar(20), answer)
      .input('objectRef', sql.NVarChar(100), objectRef)
      .input('sujet', sql.NVarChar(64), caller.sub.slice(0, 64))
      .input('nom', sql.NVarChar(200), (caller.email || nom).slice(0, 200))
      .input('role', sql.NVarChar(60), role)
      .input('motif', sql.NVarChar(500), motif)
      .query<{ id: number; policy_ref: string | null; answered_at: Date }>(INSERT_ANSWER);
    const row = result.recordset[0];
    return {
      ok: true, id: row.id, action, role, politique: row.policy_ref ?? 'aucune',
      horodatage: new Date(row.answered_at).toISOString(),
    };
  } finally {
    await pool.close();
  }
}
