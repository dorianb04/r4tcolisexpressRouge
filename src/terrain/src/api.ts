import type { PublicClientApplication } from "@azure/msal-browser";

export interface Config {
  auth_mode: "local" | "entra" | "password";
  tenant_id: string;
  client_id: string;
  scope: string;
  policy_version: string;
  orders_source?: "generated" | "fabric";
  maps_client_id?: string;
  generative_explanation_enabled?: boolean;
  local_profile_switcher?: boolean;
}
export interface Robot {
  id: string; name: string; max_kg: number; max_side_cm: number; fragile: boolean;
}
export interface Vehicle {
  id: string; name: string; length_cm: number; width_cm: number;
  height_cm: number; payload_kg: number; reference_cost_cents: number;
}
export interface Parcel {
  id: string; length_cm: number; width_cm: number; height_cm: number;
  weight_kg: number; revenue_cents: number; due: string; occasion: string | null;
  sla_refund_percent?: 25 | 50 | 75 | 100 | null;
  reports: number; available: boolean; damage_hold: boolean; fragile: boolean;
  can_rotate: boolean; can_tilt?: boolean; stackable?: boolean;
  max_supported_load_kg?: number; stop: number;
}
export interface PlanRequest {
  depot_id?: string; next_presentation_date?: string | null;
  robot_id: string; vehicle_id: string; mode: "normal" | "sensitive";
  service_date: string; parcels: Parcel[];
  additional_cost_cents: number;
  planning_source?: "provided" | "fictitious-calendar";
  route_stops?: RouteStop[] | null;
}
export interface RouteStop {
  stop: number; name: string; longitude: number; latitude: number;
}
export interface DeclaredReturn {
  id: string;
  declaration: {
    lot_id: string; reference: string; stop: number;
    length_cm: number; width_cm: number; height_cm: number; weight_kg: number;
    ready_date: string; latest_date: string; fragile: boolean; can_rotate: boolean;
    transport_authorized: true;
    pickup_point?: RouteStop | null;
  };
}
export interface MapRoute {
  geometry: [number, number][]; duration_seconds: number; source: string;
  stops: RouteStop[]; order_optimized: boolean; simulation: true;
}
export interface VehicleEnergyProfile {
  vehicle_id: string; version: string; fuel: "diesel-b7";
  consumption_l_per_100km: string; factor_kgco2e_per_l: string;
  scope: "fuel-upstream-and-combustion"; geography: "France";
  assumption_status: "simulation-assumption"; consumption_source: string;
  factor_source: string; source_url: string;
}
export interface EmissionsEstimate {
  calculation_version: string; calculated_at: string; simulation: true;
  vehicle_id: string; profile: VehicleEnergyProfile | null;
  selected_count: number; demand_count: number; excluded_count: number;
  status: "estimated" | "unavailable" | "missing_profile" | "missing_distance";
  reason: string; round_trip: true;
  total_distance_km: string | null; empty_return_km: string | null;
  fuel_l: string | null; emissions_kgco2e: string | null;
  kgco2e_per_selected_parcel: string | null;
  distance_method: "geographic-road-uplift" | "operator-round-trip" | "azure-maps-matrix" | null;
  distance_uplift: string | null;
  segments: { origin_stop: number; destination_stop: number; km: string;
    parcel_count: number; return_count?: number; empty: boolean }[];
  limitations: string[];
}
export interface RuleCheck {
  id: string; title: string; status: "passed" | "blocked" | "pending";
  detail: string; parcel_ids: string[];
}
export interface DailyBudget {
  depot_id: string; service_date: string; mode: "normal" | "sensitive";
  reference_cents: number; cap_cents: number; limit_cents: number;
  committed_cents: number; remaining_cents: number; envelope_percent: number;
  opened_by: string; opened_at: string;
}
export interface Placement {
  id: string; x: number; y: number; z: number; length: number; width: number;
  height: number; stop: number; priority: number; fragile: boolean; weight_kg: number;
  stackable: boolean; tilted: boolean; supported_load_kg: number; max_supported_load_kg: number;
  supports: string[];
  priority_reason?: string;
}
export interface SlaSummary {
  potential_loss_cents: number | null; known_loss_cents: number;
  unpriced: number; at_risk: number; unknown_delivery?: number;
  scenario_ceiling_cents?: number;
}
export interface SlaExposure extends SlaSummary {
  version: string; deferral_days?: number;
  next_presentation_date?: string | null;
  selected_loss_cents: number | null; deferred_loss_cents: number | null;
  selected_ceiling_cents?: number; deferred_ceiling_cents?: number;
  rows: {
    id: string; selected: boolean; due: string; assumed_delivery: string | null;
    late_days: number | null; rate_percent: 25 | 50 | 75 | 100 | null;
    transport_price_cents: number; loss_cents: number | null;
    ceiling_cents?: number; ceiling_rate_percent?: 25 | 50 | 75 | 100;
  }[];
}
export interface PlanMetrics {
  selected: number; excluded: number; weight_kg: number; floor_percent: number;
  reference_cents: number; extra_cents: number; cost_cents: number;
  margin_cents: number; extra_percent: number; revenue_cents?: number;
  volume_percent?: number; loaded_volume_m3?: number; vehicle_volume_m3?: number;
  stacked?: number; max_height_cm?: number; floor_only_selected?: number;
}
export interface ModeSummary {
  metrics: PlanMetrics; sla: SlaSummary; blockers: string[]; exclusive_ids: string[];
}
export interface AutomaticPlanning {
  version: string; catalog_version: string; lot_id: string; data_source: string;
  source_stops: RouteStop[]; source_stop_ids: Record<string, number>;
  objective: string;
  route: { source: string; distance_m: number; duration_seconds: number;
    fetched_at: string; traffic: string };
  solver: { name: string; optimality_proven: false; evaluated_candidates: number;
    evaluated_resource_pairs: number; total_resource_pairs: number; search_truncated: boolean };
  return_bay: { x: number; y: number; z: number; length: number; width: number;
    height: number; reserved_weight_kg: number } | null;
  returns: { id: string; reference: string; stop: number; source_stop: number;
    weight_kg: number; status: string; appointment_confirmed: false; truck_id?: string }[];
  excluded_returns: { id: string; reference: string; reason: string }[];
  data_readiness: Record<string, string>;
}
export interface SimulationPlan {
  truck_id?: string;
  id: string; version: number; status: "proposed" | "approved" | "loading" | "complete" | "cancelled";
  request: PlanRequest; loaded: string[];
  emissions?: EmissionsEstimate;
  explanation?: { summary: string; fact_ids: string[]; source_plan_version: number;
    model_deployment: string; generated_at: string; advisory_only: true };
  events: { action: string; actor: string; parcel_id: string | null; at: string }[];
  execution?: {
    assigned_ids: string[]; conflicting_ids: string[]; reserved: boolean;
    budget: DailyBudget | null; projected_cents: number | null; rule_checks: RuleCheck[];
  };
  result: {
    automatic?: AutomaticPlanning;
    pickup_insertion?: {
      source_plan_id: string; source_plan_version: number; return_id: string; truck_id: string | null;
      max_detour_m: number; detour_m: number; delta_distance_m: number;
      baseline_distance_m: number; distance_m: number; delta_driving_seconds: number;
      same_delivery_stop: boolean; live_availability_confirmed: false; limitations: string[];
      operations: { source_stop: number; delivery_ids: string[]; collection_ids: string[];
        load_before_kg: number; load_after_kg: number }[];
    };
    fleet?: { routes: { truck_id: string; selected_ids: string[] }[] };
    decisions?: { id: string; selected: boolean; truck_id?: string; priority: number;
      facts: { label: string; value: string | null }[]; reason: string;
      comparison: string; search_truncated: boolean }[];
    customer_scores?: {
      version: string; source: string; policy: string; simulation: true;
      score_kind: string; values_cents: Record<string, number>;
      clients: { id: string; name: string; kind: "individual" | "business";
        at_risk: boolean; annual_revenue_cents: number; contract_amount_cents: number;
        acquisition_cost_cents: number; retention_value_cents: number;
        score_cents: number; parcel_ids: string[] }[];
    };
    policy_version: string; packing_version?: string;
    robot: Robot; vehicle: Vehicle; placements: Placement[];
    excluded: { id: string; reason: string; priority: number; arbitration: boolean;
      priority_reason?: string }[];
    load_order: string[]; blockers: string[]; limitations: string[];
    unload_order?: string[]; rule_checks?: RuleCheck[];
    metrics: PlanMetrics;
    sla?: SlaExposure;
    comparison?: {
      normal: ModeSummary; sensitive: ModeSummary; same_selection: boolean; shared_count: number;
    };
    optimizer?: { method: string; optimality_proven: boolean; objective: string };
  };
}

let identity: PublicClientApplication | undefined;
let configuration: Config;
let initialization: Promise<Config> | undefined;
let temporarySession: string | undefined;

export function initialize(): Promise<Config> {
  initialization ??= initializeIdentity();
  return initialization;
}

async function initializeIdentity(): Promise<Config> {
  configuration = await request<Config>("/api/config", undefined, false);
  if (configuration.auth_mode === "entra") {
    const { PublicClientApplication } = await import("@azure/msal-browser");
    identity = new PublicClientApplication({
      auth: {
        clientId: configuration.client_id,
        authority: `https://login.microsoftonline.com/${configuration.tenant_id}`,
        redirectUri: window.location.origin,
      },
      cache: { cacheLocation: "memoryStorage" },
    });
    await identity.initialize();
    const result = await identity.handleRedirectPromise();
    if (result) identity.setActiveAccount(result.account);
    if (!identity.getActiveAccount()) {
      const accounts = identity.getAllAccounts();
      if (accounts.length === 1) identity.setActiveAccount(accounts[0]);
    }
  }
  return configuration;
}

export function signedIn(): boolean {
  return configuration.auth_mode === "local" || (configuration.auth_mode === "password"
    ? Boolean(temporarySession) : Boolean(identity?.getActiveAccount()));
}

export async function passwordSignIn(username: string, password: string): Promise<void> {
  const value = await request<{ access_token: string; token_type: string }>(
    "/api/identity/login", { username, password }, false);
  if (!value.access_token || value.token_type !== "Bearer") {
    throw new Error("Session de démonstration invalide.");
  }
  temporarySession = value.access_token;
}

export async function workshopSignIn(): Promise<void> {
  const value = await request<{ access_token: string; token_type: string }>(
    "/api/identity/workshop", {}, false);
  if (!value.access_token || value.token_type !== "Bearer") {
    throw new Error("Session de démonstration invalide.");
  }
  temporarySession = value.access_token;
}

export async function passwordSignOut(): Promise<void> {
  try { await request("/api/identity/logout", {}); }
  finally { temporarySession = undefined; }
}

export async function signIn(): Promise<void> {
  await identity?.loginRedirect({ scopes: [configuration.scope] });
}

export async function request<T>(
  path: string, body?: unknown, authenticated = true,
): Promise<T> {
  const headers: Record<string, string> = {};
  const session = temporarySession;
  if (authenticated && configuration?.auth_mode === "password") {
    if (!session) throw new Error("Connectez-vous avec votre compte de démonstration.");
    headers.Authorization = `Bearer ${session}`;
  } else if (authenticated && identity) {
    const account = identity.getActiveAccount();
    if (!account) throw new Error("Connectez-vous pour accéder au simulateur.");
    const result = await identity.acquireTokenSilent({
      account, scopes: [configuration.scope],
    });
    headers.Authorization = `Bearer ${result.accessToken}`;
  }
  if (body !== undefined) headers["Content-Type"] = "application/json";
  const response = await fetch(path, {
    method: body === undefined ? "GET" : "POST", headers,
    ...(body === undefined ? {} : { body: JSON.stringify(body) }),
    signal: AbortSignal.timeout(20_000),
    credentials: "same-origin",
  });
  if (!response.ok) {
    if (response.status === 401 && session === temporarySession) temporarySession = undefined;
    const data: { detail?: unknown } = await response.json().catch(() => ({}));
    throw new Error(typeof data.detail === "string" ? data.detail
      : `Action refusée (${response.status}). Vérifiez les données ou reconnectez-vous.`);
  }
  return response.json() as Promise<T>;
}
