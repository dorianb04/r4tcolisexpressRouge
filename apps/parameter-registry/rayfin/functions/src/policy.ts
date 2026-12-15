export interface Policy {
  policy_version: string;
  question_version: string;
  model_version: string;
  source: string;
  registry: 'fabric-apps-rayfin';
  thresholds: { automatic: number; human_validates: number; guard_block: number };
  tariff_grid: {
    status: 'unconfigured' | 'configured';
    currency: 'EUR';
    entries: { code: string; price_eur: number }[];
  };
  calendar: {
    status: 'unconfigured' | 'configured';
    timezone: string;
    working_weekdays: number[];
    holidays: string[];
  };
}

function object(value: unknown, keys: string[]): Record<string, unknown> {
  if (!value || typeof value !== 'object' || Array.isArray(value)) {
    throw new Error('INVALID_POLICY: objet JSON attendu.');
  }
  const record = value as Record<string, unknown>;
  if (Object.keys(record).some((key) => !keys.includes(key)) ||
      keys.some((key) => !Object.hasOwn(record, key))) {
    throw new Error('INVALID_POLICY: propriétés manquantes ou inconnues.');
  }
  return record;
}

function text(value: unknown, max: number): asserts value is string {
  if (typeof value !== 'string' || value.trim() !== value || !value.length ||
      value.length > max || [...value].some((char) => char.charCodeAt(0) < 32)) {
    throw new Error('INVALID_POLICY: texte vide, trop long ou invalide.');
  }
}

function unit(value: unknown): asserts value is number {
  if (typeof value !== 'number' || !Number.isFinite(value) || value < 0 || value > 1) {
    throw new Error('INVALID_POLICY: seuil attendu dans [0,1].');
  }
}

export function parsePolicy(json: string): Policy {
  if (typeof json !== 'string' || json.length > 4000) {
    throw new Error('INVALID_POLICY: 4000 caractères au maximum.');
  }
  const policy = object(JSON.parse(json), [
    'policy_version', 'question_version', 'model_version', 'source', 'registry',
    'thresholds', 'tariff_grid', 'calendar',
  ]);
  for (const key of ['policy_version', 'question_version', 'model_version']) text(policy[key], 100);
  text(policy.source, 500);
  if (policy.registry !== 'fabric-apps-rayfin') throw new Error('INVALID_POLICY: registre incorrect.');
  const thresholds = object(policy.thresholds, ['automatic', 'human_validates', 'guard_block']);
  unit(thresholds.automatic);
  unit(thresholds.human_validates);
  unit(thresholds.guard_block);
  if (thresholds.human_validates >= thresholds.automatic) {
    throw new Error('INVALID_POLICY: human_validates doit être inférieur à automatic.');
  }
  const tariffs = object(policy.tariff_grid, ['status', 'currency', 'entries']);
  if (!['configured', 'unconfigured'].includes(tariffs.status as string) ||
      tariffs.currency !== 'EUR' || !Array.isArray(tariffs.entries) || tariffs.entries.length > 40) {
    throw new Error('INVALID_POLICY: grille tarifaire incorrecte.');
  }
  const codes = new Set<string>();
  for (const value of tariffs.entries) {
    const entry = object(value, ['code', 'price_eur']);
    text(entry.code, 64);
    if (codes.has(entry.code) || typeof entry.price_eur !== 'number' ||
        !Number.isFinite(entry.price_eur) || entry.price_eur < 0 ||
        entry.price_eur > 1_000_000 ||
        Math.abs(Math.round(entry.price_eur * 100) - entry.price_eur * 100) > 1e-7) {
      throw new Error('INVALID_POLICY: tarif dupliqué ou montant incorrect.');
    }
    codes.add(entry.code);
  }
  if ((tariffs.status === 'configured') !== (tariffs.entries.length > 0)) {
    throw new Error('INVALID_POLICY: état de la grille incohérent.');
  }
  const calendar = object(policy.calendar, ['status', 'timezone', 'working_weekdays', 'holidays']);
  text(calendar.timezone, 100);
  try { new Intl.DateTimeFormat('fr', { timeZone: calendar.timezone }); }
  catch { throw new Error('INVALID_POLICY: fuseau horaire inconnu.'); }
  if (!['configured', 'unconfigured'].includes(calendar.status as string) ||
      !Array.isArray(calendar.working_weekdays) || calendar.working_weekdays.length > 7 ||
      calendar.working_weekdays.some((day) => !Number.isInteger(day) || day < 1 || day > 7) ||
      new Set(calendar.working_weekdays).size !== calendar.working_weekdays.length ||
      !Array.isArray(calendar.holidays) || calendar.holidays.length > 80) {
    throw new Error('INVALID_POLICY: calendrier incorrect.');
  }
  for (const day of calendar.holidays) {
    if (typeof day !== 'string' || !/^\d{4}-\d{2}-\d{2}$/u.test(day) ||
        !Number.isFinite(Date.parse(day)) || new Date(day).toISOString().slice(0, 10) !== day) {
      throw new Error('INVALID_POLICY: date de fermeture incorrecte.');
    }
  }
  if (new Set(calendar.holidays).size !== calendar.holidays.length ||
      (calendar.status === 'configured') !== (calendar.working_weekdays.length > 0) ||
      (calendar.status === 'unconfigured' && calendar.holidays.length > 0)) {
    throw new Error('INVALID_POLICY: état du calendrier incohérent.');
  }
  return policy as unknown as Policy;
}

export function requireRole(subject: string, ids: readonly string[]): void {
  if (!subject || subject.length > 200 || !ids.includes(subject)) throw new Error('FORBIDDEN');
}

export function requireReason(reason: string): void {
  text(reason, 1000);
}

export function nextRevision(expectedRevision: number): number {
  if (!Number.isInteger(expectedRevision) || expectedRevision < 0 || expectedRevision >= 2_147_483_647) {
    throw new Error('INVALID_REVISION');
  }
  return expectedRevision + 1;
}
