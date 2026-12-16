/**
 * Function schema types for RayfinClient.
 *
 * AUTO-GENERATED — do not edit manually.
 * Re-generated automatically when function source files change.
 *
 * If this file is not updating automatically, run:
 *   rayfin dev functions apply
 *
 * The schema is a closed object type: only the function names listed
 * below are accepted by RayfinClient.functions.<name>.invoke(...).
 * Adding, renaming, or changing the signature of a udf.func() call
 * regenerates this file and surfaces type errors at every consumer.
 *
 * IMPORTANT: This file must NOT import any Node.js packages — it is
 * resolved by the frontend app's TypeScript compiler.
 */

export type AppFunctionsSchema = {
  capacites: {
    input: Record<string, never>;
    output: { sujet: string; nom: string; roles: string[]; actions: string[]; refus: { [k: string]: string } };
  };
  repondreQuestion: {
    input: { questionId: string; reponse: string };
    output: { ok: boolean; id: number; action: string; role: string; politique: string; horodatage: string };
  };
  validerPlan: {
    input: { planId: string };
    output: { ok: boolean; id: number; action: string; role: string; politique: string; horodatage: string };
  };
  refuserPlan: {
    input: { planId: string; motif: string };
    output: { ok: boolean; id: number; action: string; role: string; politique: string; horodatage: string };
  };
  validerEnlevement: {
    input: { missionId: string };
    output: { ok: boolean; id: number; action: string; role: string; politique: string; horodatage: string };
  };
};
