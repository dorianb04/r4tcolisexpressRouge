import bindingsFile from './role-bindings.json' with { type: 'json' };

// Personas (docs/raci.md, docs/processus-metier-colis.md §4) and the actions each may perform.
export const ROLE_ACTIONS: Record<string, readonly string[]> = {
  'Tour de contrôle': ['question.repondre', 'question.poser', 'plan.valider', 'plan.refuser',
    'compte.proteger', 'enlevement.affecter', 'expediteurs.prevenir'],
  'Superviseur de dépôt': ['depart.valider', 'enlevement.affecter', 'question.poser'],
  'Support': ['compte.proteger', 'avis.client', 'expediteurs.prevenir'],
  'Quai': ['quai.repondre'],
  'Direction': [],
};

type Binding = { oid?: string; upn?: string; nom?: string; roles: string[] };
const BINDINGS: Binding[] = (bindingsFile as { bindings: Binding[] }).bindings;

export type Caller = { sub: string; email: string };

export function rolesOf(caller: Caller, bindings: Binding[] = BINDINGS) {
  const email = caller.email.trim().toLowerCase();
  const found = bindings.filter((b) => (b.oid && b.oid === caller.sub)
    || (b.upn && email && b.upn.trim().toLowerCase() === email));
  const roles = [...new Set(found.flatMap((b) => b.roles.filter((r) => r in ROLE_ACTIONS)))];
  return { roles, nom: found.find((b) => b.nom)?.nom ?? (caller.email || 'Utilisateur Fabric') };
}

export function actionsOf(roles: readonly string[]) {
  return [...new Set(roles.flatMap((r) => ROLE_ACTIONS[r] ?? []))];
}

// Maps the front's (questionId, answer) to the governed action it requires.
export function requiredAction(questionId: string, answer: string): string {
  if (questionId === 'plan') return answer === 'refuser' ? 'plan.refuser' : 'plan.valider';
  if (questionId.startsWith('compte:')) return 'compte.proteger';
  if (questionId.startsWith('depart:')) return 'depart.valider';
  if (questionId.startsWith('enlevement:') || questionId === 'vb') return 'enlevement.affecter';
  if (questionId === 'big' || questionId.startsWith('expediteurs:')) return 'expediteurs.prevenir';
  if (questionId.startsWith('avis:')) return 'avis.client';
  if (questionId.startsWith('quai:')) return answer === 'question_envoyee' ? 'question.poser' : 'quai.repondre';
  return 'question.repondre';
}

export class ForbiddenError extends Error {
  readonly status = 403;
  constructor(message: string) {
    super(message);
    this.name = 'ForbiddenError';
  }
}

export function authorize(caller: Caller, action: string, bindings: Binding[] = BINDINGS) {
  const { roles, nom } = rolesOf(caller, bindings);
  const allowed = roles.find((r) => ROLE_ACTIONS[r]?.includes(action));
  if (!allowed) {
    throw new ForbiddenError(
      `403 — Action « ${action} » refusée : aucun de vos rôles (${roles.join(', ') || 'aucun'}) ne l'autorise.`);
  }
  return { role: allowed, nom };
}
