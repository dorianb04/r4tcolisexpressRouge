/* R4T · pont Rayfin de la tour de contrôle (bundle IIFE chargé comme r4t.config.js, avant le démarrage
 * de la page). Identité : SSO Fabric (Entra) via Rayfin. Lecture : connecteur natif `colis`
 * (fabric-sqldatabase → R4TColisExpress). Écritures : uniquement les fonctions gouvernées. */
import { browserSession } from '@microsoft/rayfin-auth';
import { ensureSignedInWithFabric, initEmbeddedAuth } from '@microsoft/rayfin-auth-provider-fabric';
import { RayfinClient, resolveRayfinConfig } from '@microsoft/rayfin-client';
import { connectorsService } from '@microsoft/rayfin-connectors';
import { functionsService } from '@microsoft/rayfin-functions';

import { connectorConfig as colisConfig, type ColisSchema } from '../rayfin/connectors/colis/schema';
import type { AppFunctionsSchema } from '../rayfin/functions/src/types';

type AppConnectorsSchema = { colis: ColisSchema };
type Snapshot = { kind: string; scenario: string; asOf: Date; payload: string };

const ACTIVE = ['Enregistre', 'EnTransit', 'EnLivraison'];
const env = import.meta.env;

async function createClient() {
  const resolved = await resolveRayfinConfig({
    apiUrl: env.VITE_RAYFIN_API_URL || '',
    publishableKey: env.VITE_RAYFIN_PUBLISHABLE_KEY || '',
    workspaceId: env.VITE_FABRIC_WORKSPACE_ID,
    itemId: env.VITE_FABRIC_ITEM_ID,
    portalUrl: env.VITE_FABRIC_PORTAL_URL,
    tenantId: env.VITE_FABRIC_TENANT_ID,
  });
  if (!resolved.baseUrl?.startsWith('https://') || !resolved.publishableKey) {
    throw new Error('Backend Rayfin non configuré');
  }
  const client = RayfinClient.create({
    baseUrl: resolved.baseUrl,
    publishableKey: resolved.publishableKey,
    runtimeConfig: resolved.runtimeConfig,
    auth: browserSession({ storage: false, multiTabSync: false }),
    services: {
      functions: functionsService<AppFunctionsSchema>(),
      connectors: connectorsService<AppConnectorsSchema>({ configs: { colis: colisConfig } }),
    },
  });
  const rc = client.runtimeConfig ?? {};
  if (!rc.workspaceId || !rc.itemId || !rc.portalUrl) throw new Error('Coordonnées Fabric manquantes');
  const fabric = {
    workspaceId: rc.workspaceId, projectId: rc.itemId, fabricPortalUrl: rc.portalUrl,
    tenantId: rc.tenantId, returnOrigin: window.location.origin,
  };
  let session = await initEmbeddedAuth(client.auth, fabric).catch(() => null);
  if (!session?.isAuthenticated) session = await ensureSignedInWithFabric(client.auth, fabric);
  if (!session?.isAuthenticated) throw new Error('Connexion Fabric non établie');
  return client;
}

let ready: ReturnType<typeof createClient> | null = null;
const client = () => (ready ??= createClient());

async function snapshots(c: Awaited<ReturnType<typeof createClient>>) {
  // Index first (no payload), then fetch only the latest payload of each (kind, scenario).
  const index = await c.connectors.colis.R4tTourSnapshot
    .select(['id', 'kind', 'scenario', 'asOf'])
    .orderBy({ asOf: 'desc' })
    .first(500)
    .execute();
  const ids = new Map<string, number>();
  for (const r of index) if (!ids.has(`${r.kind}/${r.scenario}`)) ids.set(`${r.kind}/${r.scenario}`, r.id);
  const rows = (await c.connectors.colis.R4tTourSnapshot
    .select(['kind', 'scenario', 'asOf', 'payload'])
    .where({ id: { in: [...ids.values()] } })
    .first(100)
    .execute()) as Snapshot[];
  const latest = new Map<string, Snapshot>();
  for (const r of rows) if (!latest.has(`${r.kind}/${r.scenario}`)) latest.set(`${r.kind}/${r.scenario}`, r);
  const get = (k: string, s: string) => {
    const r = latest.get(`${k}/${s}`);
    return r ? JSON.parse(r.payload) : null;
  };
  return { rows: [...latest.values()], get };
}

// SQL datetime columns hold UTC without offset: never let the browser read them as local time.
const utc = (v: unknown): string | null => {
  if (v == null) return null;
  if (v instanceof Date) return v.toISOString();
  const s = String(v);
  return new Date(/[zZ]|[+-]\d\d:?\d\d$/u.test(s) ? s : `${s}Z`).toISOString();
};
const STALE_MS = 2 * 60_000;

async function live() {
  const c = await client();
  const [positions, transfers] = await Promise.all([
    c.connectors.colis.R4tPosition
      .select(['id', 'tour', 'truck', 'sequence', 'latitude', 'longitude', 'occurredAt', 'eta', 'simulated'])
      .orderBy({ occurredAt: 'desc' }).first(500).execute(),
    c.connectors.colis.R4tTransfer.select(['id', 'parcelId', 'sender', 'destination', 'tour', 'receivedAt'])
      .where({ receivedAt: { isNull: true } }).first(500).execute(),
  ]);
  const now = Date.now();
  const latest = new Map<string, (typeof positions)[number]>();
  const previous = new Map<string, (typeof positions)[number]>();
  for (const p of positions) {
    if (!latest.has(p.truck)) latest.set(p.truck, p);
    else if (!previous.has(p.truck)) previous.set(p.truck, p);
  }
  return {
    lu_a: new Date(now).toISOString(),
    positions: [...latest.values()].map((p) => {
      const at = utc(p.occurredAt)!;
      const ageMs = now - Date.parse(at);
      const prev = previous.get(p.truck);
      return {
        truck: p.truck, tour: p.tour, sequence: p.sequence, lat: p.latitude, lon: p.longitude,
        occurred_at: at, eta: utc(p.eta), simulated: Boolean(p.simulated), age_s: Math.round(ageMs / 1000),
        prev: prev ? { lat: prev.latitude, lon: prev.longitude, occurred_at: utc(prev.occurredAt) } : null,
        perimee: ageMs > STALE_MS,
        libelle: ageMs > STALE_MS
          ? `position indisponible depuis ${Math.round(ageMs / 60_000)} min (dernier créneau ${at.slice(11, 16)} UTC)`
          : `${p.simulated ? 'simulé' : 'réel'} · il y a ${Math.round(ageMs / 1000)} s`,
      };
    }),
    transferts_ouverts: transfers.map((t) => ({ ...t, receivedAt: utc(t.receivedAt) })),
    source_direct: 'dbo.r4t_position / dbo.r4t_transfer (connecteur Rayfin, lecture directe)',
  };
}

async function etat() {
  const c = await client();
  const [snap, colis, incidents, journal, direct, evenements] = await Promise.all([
    snapshots(c),
    c.connectors.colis.Colis.select(['id', 'expediteurId', 'entrepotId', 'camionId', 'c19'])
      .where({ c19: { in: ACTIVE } }).first(10000).execute(),
    c.connectors.colis.R4tIncident.select(['id', 'payload', 'recordedAt'])
      .orderBy({ recordedAt: 'desc' }).first(20).execute(),
    c.connectors.colis.R4tTourAnswer
      .select(['id', 'questionId', 'variable', 'answer', 'answeredAt', 'answeredByName', 'answeredByRole', 'policyRef'])
      .orderBy({ id: 'desc' }).first(50).execute(),
    live(),
    c.connectors.colis.R4tEvent.select(['id', 'parcelId', 'action', 'actor', 'occurredAt'])
      .orderBy({ occurredAt: 'desc' }).first(30).execute(),
  ]);
  const comptes = snap.get('comptes', 'a-risque');
  const politique = snap.get('politique', 'active');
  const asOf = snap.rows.reduce<Date | null>((m, r) => (!m || r.asOf > m ? r.asOf : m), null);
  return {
    mode: 'direct',
    source: 'Rayfin · connecteur fabric-sqldatabase R4TColisExpress',
    as_of: asOf ? new Date(asOf).toISOString() : null,
    plans: { avant: snap.get('plan', 'avant'), si_oui: snap.get('plan', 'si-oui'), si_non: snap.get('plan', 'si-non') },
    croyances: [snap.get('croyance', 'zara-360'), snap.get('croyance', 'sans-nouvelles')].filter(Boolean),
    impact: snap.get('impact', 'neige-lyon'),
    comptes: comptes?.accounts_at_risk ?? comptes,
    politique,
    parametres: snap.get('parametres', 'tour'),
    questions_quai: snap.get('quai', 'questions'),
    croyances_transferts: snap.rows.filter((r) => r.kind === 'croyance' && r.scenario.startsWith('transfert-'))
      .map((r) => JSON.parse(r.payload)),
    colis_actifs: { total: colis.length, par_statut: Object.fromEntries(ACTIVE.map((s) => [s, colis.filter((x) => x.c19 === s).length])) },
    incidents: incidents.length
      ? { source: 'dbo.r4t_incident (API des coachs)', items: incidents }
      : { source: 'imprévu de démonstration — API des coachs non raccordée (P0-12)', items: [] },
    journal: journal.map((j) => ({ ...j, answeredAt: utc(j.answeredAt) })),
    ...direct,
    evenements: evenements.map((e) => ({ ...e, occurredAt: utc(e.occurredAt) })),
    fraicheur: { snapshots_as_of: asOf ? utc(asOf) : null, lu_a: direct.lu_a, alerte_apres_s: 300 },
  };
}

async function capacites() {
  const c = await client();
  const cap = await c.functions.capacites.invoke();
  return { ...cap, simule: false, libelle: 'identité Fabric (SSO Entra)' };
}

const fn = async <T>(call: (c: Awaited<ReturnType<typeof createClient>>) => Promise<T>) => call(await client());

const source = {
  nom: 'rayfin',
  etat: () => etat(),
  live: () => live(),
  positions: async () => {
    const l = await live();
    return { mode: 'direct', fetched_at: l.lu_a, positions: l.positions, source: l.source_direct };
  },
  imprevu: () => Promise.reject(new Error('Lecture Decision-1.1 en direct : passer par le publieur (tools/publier_tour.py).')),
  repondreQuestion: (questionId: string, reponse: string) =>
    fn((c) => c.functions.repondreQuestion.invoke({ questionId, reponse })),
  validerPlan: (planId: string) => fn((c) => c.functions.validerPlan.invoke({ planId })),
  refuserPlan: (planId: string, motif: string) => fn((c) => c.functions.refuserPlan.invoke({ planId, motif })),
  validerEnlevement: (missionId: string) => fn((c) => c.functions.validerEnlevement.invoke({ missionId })),
  capacites: () => capacites(),
};

// Visible sign-in state while the Fabric session is being established (never a silent fallback).
function banner() {
  const el = document.createElement('div');
  el.id = 'r4t-fabric-auth';
  el.setAttribute('role', 'status');
  el.style.cssText = 'position:fixed;top:10px;left:50%;transform:translateX(-50%);z-index:99999;'
    + 'background:#0f1f26;color:#eaf4f2;border:1px solid #31545f;border-radius:10px;padding:8px 14px;'
    + 'font:13px "Segoe UI",system-ui,sans-serif;box-shadow:0 4px 18px #0008';
  el.textContent = 'connexion à Fabric…';
  document.body.appendChild(el);
  client().then(
    () => { el.textContent = 'connecté à Fabric'; setTimeout(() => el.remove(), 1500); },
    (e: unknown) => {
      el.style.borderColor = '#f87171';
      el.textContent = `Connexion Fabric impossible : ${e instanceof Error ? e.message : String(e)}`;
    },
  );
}

const w = window as unknown as Record<string, unknown>;
w.R4T_CONFIG = { ...(w.R4T_CONFIG as object | undefined), source: 'rayfin' };
w.R4T_RAYFIN_BRIDGE = source;
void client().catch((e: unknown) => console.warn('[R4T] Rayfin :', e instanceof Error ? e.message : e));
if (document.body) banner();
else document.addEventListener('DOMContentLoaded', banner, { once: true });
