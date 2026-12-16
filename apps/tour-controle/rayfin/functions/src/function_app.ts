import { AudienceType, UserDataFunctions, type RayfinContext } from '@microsoft/fabric-user-data-functions';
import type { AppSchema } from '../../data/schema.js';
import { capabilitiesOf, recordAnswer, recordDecision } from './tour.js';

const udf = new UserDataFunctions();

type Audit = { ok: boolean; id: number; action: string; role: string; politique: string; horodatage: string };

udf.func('capacites', (ctx: RayfinContext<AppSchema>): {
  sujet: string; nom: string; roles: string[]; actions: string[]; refus: Record<string, string>;
} => capabilitiesOf(ctx), []);

udf.func('repondreQuestion', async (
  questionId: string, reponse: string, ctx: RayfinContext<AppSchema, AudienceType.Sql>,
): Promise<Audit> => recordAnswer(questionId, reponse, ctx), []);

udf.func('validerPlan', async (
  planId: string, ctx: RayfinContext<AppSchema, AudienceType.Sql>,
): Promise<Audit> => recordDecision('plan.valider', planId, null, ctx), []);

udf.func('refuserPlan', async (
  planId: string, motif: string, ctx: RayfinContext<AppSchema, AudienceType.Sql>,
): Promise<Audit> => recordDecision('plan.refuser', planId, motif, ctx), []);

udf.func('validerEnlevement', async (
  missionId: string, ctx: RayfinContext<AppSchema, AudienceType.Sql>,
): Promise<Audit> => recordDecision('enlevement.affecter', missionId, null, ctx), []);
