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
  const rows = (await c.connectors.colis.R4tTourSnapshot
    .select(['kind', 'scenario', 'asOf', 'payload'])
    .orderBy({ asOf: 'desc' })
    .first(200)
    .execute()) as Snapshot[];
  const latest = new Map<string, Snapshot>();
  for (const r of rows) if (!latest.has(`${r.kind}/${r.scenario}`)) latest.set(`${r.kind}/${r.scenario}`, r);
  const get = (k: string, s: string) => {
    const r = latest.get(`${k}/${s}`);
    return r ? JSON.parse(r.payload) : null;
  };
  return { rows: [...latest.values()], get };
}

async function etat() {
  const c = await client();
  const [snap, colis, incidents, journal] = await Promise.all([
    snapshots(c),
    c.connectors.colis.Colis.select(['id', 'expediteurId', 'entrepotId', 'camionId', 'c19'])
      .where({ c19: { in: ACTIVE } }).first(10000).execute(),
    c.connectors.colis.R4tIncident.select(['id', 'payload', 'recordedAt'])
      .orderBy({ recordedAt: 'desc' }).first(20).execute(),
    c.connectors.colis.R4tTourAnswer
      .select(['id', 'questionId', 'variable', 'answer', 'answeredAt', 'answeredByName', 'answeredByRole', 'policyRef'])
      .orderBy({ id: 'desc' }).first(50).execute(),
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
    colis_actifs: { total: colis.length, par_statut: Object.fromEntries(ACTIVE.map((s) => [s, colis.filter((x) => x.c19 === s).length])) },
    incidents: incidents.length
      ? { source: 'dbo.r4t_incident (API des coachs)', items: incidents }
      : { source: 'imprévu de démonstration — API des coachs non raccordée (P0-12)', items: [] },
    journal,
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
  imprevu: () => Promise.reject(new Error('Lecture Decision-1.1 en direct : passer par le publieur (tools/publier_tour.py).')),
  repondre: (questionId: string, reponse: string) =>
    fn((c) => c.functions.repondreQuestion.invoke({ questionId, reponse })),
  validerPlan: (planId: string) => fn((c) => c.functions.validerPlan.invoke({ planId })),
  refuserPlan: (planId: string, motif: string) => fn((c) => c.functions.refuserPlan.invoke({ planId, motif })),
  validerEnlevement: (missionId: string) => fn((c) => c.functions.validerEnlevement.invoke({ missionId })),
  capacites: () => capacites(),
};

const w = window as unknown as Record<string, unknown>;
w.R4T_CONFIG = { ...(w.R4T_CONFIG as object | undefined), source: 'rayfin-app' };
w.R4T_SOURCE_RAYFIN = source;
w.R4T_SOURCE = source;
void client().catch((e: unknown) => console.warn('[R4T] Rayfin :', e instanceof Error ? e.message : e));
