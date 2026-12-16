import { readFile } from "node:fs/promises";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { expect, test, type Page } from "@playwright/test";
import type { DeclaredReturn, Parcel, SimulationPlan } from "../src/api";

const dist = resolve(dirname(fileURLToPath(import.meta.url)), "../dist");
const origin = "https://loading.example.invalid";
const parcel = (id: string, stop: number, weight: number, fragile = false): Parcel => ({
  id, stop, weight_kg: weight, fragile, length_cm: 20, width_cm: 20, height_cm: 20,
  revenue_cents: 500, due: "2026-12-17", occasion: null, reports: 0,
  available: true, damage_hold: false, can_rotate: true,
});
const orders = [parcel("RETENU-FRAGILE", 1, 3.5, true), parcel("RETENU-STANDARD", 1, 6.5),
  parcel("RETENU-CLIENT2", 2, 4), parcel("ECARTE-SECRET", 3, 5)];
const robot = { id: "atlas", name: "Robot de test", max_kg: 50, max_side_cm: 150, fragile: true };
const vehicle = { id: "van-demo", name: "Fourgon de test", length_cm: 400, width_cm: 200,
  height_cm: 200, payload_kg: 1000, reference_cost_cents: 20_000 };
const plan: SimulationPlan = {
  id: "c5094df7-686d-4caf-9bd9-3dc2e7ae08ae", version: 1, status: "proposed", loaded: [], events: [],
  request: {
    robot_id: robot.id, vehicle_id: vehicle.id, mode: "sensitive",
    service_date: "2026-12-17", additional_cost_cents: 0, parcels: orders,
    route_stops: [
      { stop: 0, name: "Dépôt Paris", longitude: 2.3522, latitude: 48.8566 },
      { stop: 1, name: "Client Paris 1", longitude: 2.365, latitude: 48.865 },
      { stop: 2, name: "Client Paris 2", longitude: 2.38, latitude: 48.855 },
      { stop: 3, name: "Client exclu", longitude: 2.37, latitude: 48.84 },
    ],
  },
  result: {
    policy_version: "route-test", packing_version: "3d-v1", robot, vehicle,
    placements: orders.slice(0, 3).map((p, i) => ({
      id: p.id, stop: p.stop, weight_kg: p.weight_kg, fragile: p.fragile,
      x: i * 20, y: 0, z: 0, length: 20, width: 20, height: 20, priority: 1,
      stackable: true, tilted: false, supported_load_kg: 0, max_supported_load_kg: 100, supports: [],
    })),
    excluded: [{ id: "ECARTE-SECRET", reason: "Exclu de ce scénario", priority: 2, arbitration: false,
      priority_reason: "Priorité archivée : échéance et reports" }],
    load_order: ["RETENU-CLIENT2", "RETENU-FRAGILE", "RETENU-STANDARD"],
    unload_order: ["RETENU-STANDARD", "RETENU-FRAGILE", "RETENU-CLIENT2"],
    blockers: [], limitations: [],
    metrics: { selected: 3, excluded: 1, weight_kg: 14, floor_percent: 5, reference_cents: 20_000,
      extra_cents: 0, cost_cents: 20_000, margin_cents: -18_500, extra_percent: 0 },
  },
};
const geometry = [[2.3522, 48.8566], [2.361, 48.86], [2.365, 48.865],
  [2.38, 48.855], [2.3522, 48.8566]];
const automatic: NonNullable<SimulationPlan["result"]["automatic"]> = {
  version: "explicit-browser-fixture", catalog_version: "test-catalog", lot_id: "AUTO-TEST",
  data_source: "explicit-browser-fixture", source_stops: plan.request.route_stops!,
  source_stop_ids: { "1": 1, "2": 2 },
  objective: "Promesses > colis livrés > marge indicative",
  route: { source: "Azure Maps · explicit fixture", distance_m: 3200,
    duration_seconds: 601, fetched_at: "2026-12-16T12:00:00Z", traffic: "historical" },
  solver: { name: "OR-Tools Routing", optimality_proven: false, evaluated_candidates: 4,
    evaluated_resource_pairs: 4, total_resource_pairs: 4, search_truncated: false },
  return_bay: null, returns: [], excluded_returns: [], data_readiness: {},
};

function fleetFixture(truck = "CAMION-1"): SimulationPlan {
  const assignments = [
    { truck_id: truck, selected_ids: ["RETENU-FRAGILE", "RETENU-STANDARD"] },
    { truck_id: "CAMION-2", selected_ids: ["RETENU-CLIENT2"] },
  ];
  const fleet = {
    routes: assignments.map(({ truck_id, selected_ids: ids }) => ({
      truck_id, selected_ids: ids,
      request: { ...plan.request, parcels: orders.filter(p => ids.includes(p.id)) },
      result: { ...plan.result, placements: plan.result.placements.filter(p => ids.includes(p.id)),
        load_order: plan.result.load_order.filter(id => ids.includes(id)),
        unload_order: plan.result.unload_order!.filter(id => ids.includes(id)) },
      emissions: { status: "unavailable", reason: "Fixture sans estimation carbone" },
    })),
    trucks: [truck, "CAMION-2"].map(id => ({ id, vehicle_profile_id: vehicle.id })),
    unused_truck_ids: [], search_truncated: true, limitations: [],
  };
  return { ...plan, truck_id: truck,
    result: { ...plan.result, automatic: { ...automatic,
      source_stop_ids: { "1": 1, "2": 2, "3": 3 } },
      fleet,
      decisions: orders.map((p, i) => ({
        id: p.id, selected: i < 3, priority: 100 - i,
        ...(i < 3 ? { truck_id: i < 2 ? truck : "CAMION-2" } : {}),
        facts: [{ label: "Reports", value: String(i) }],
        reason: i < 3 ? `Affectation enregistrée pour ${p.id}` : "Échéance moins proche dans la sélection globale",
        comparison: "Comparaison enregistrée sur la flotte.", search_truncated: true,
      })),
    },
  };
}

// Only the SDK rendering boundary is replaced. The compiled React app and API
// requests run normally, without a server, credentials, Azure calls or DB writes.
const atlas = `
export const AuthenticationType = { anonymous: "anonymous" };
export const ControlPosition = { TopRight: "top-right" };
export const data = {
  LineString: class { constructor(coordinates) { this.coordinates = coordinates; } },
  BoundingBox: { fromPositions: positions => positions }
};
export const source = { DataSource: class {
  clear() { document.querySelector(".route-canvas").dataset.routeGeometry = ""; }
  add(line) { document.querySelector(".route-canvas").dataset.routeGeometry = JSON.stringify(line.coordinates); }
}};
export const layer = { LineLayer: class {} };
export const control = { ZoomControl: class {} };
export class HtmlMarker {
  constructor(options) { this.options = options; }
}
export class Popup {
  constructor(options) { this.content = options.content; }
  setOptions() {}
  open(map) {
    this.content.style.cssText = "position:absolute;left:8px;top:135px;z-index:5;background:white";
    map.host.append(this.content);
  }
  close() { this.content.remove(); }
}
export class Map {
  constructor(host) {
    this.host = host;
    this.events = { add: (event, callback) => {
      if (event === "ready" || (event === "error" && renderError)) queueMicrotask(callback);
    }};
    this.sources = { add() {} };
    this.layers = { add() {} };
    this.controls = { add() {} };
    let index = 0;
    this.markers = { add: marker => {
      const element = marker.options.htmlContent;
      element.style.cssText = "position:absolute;top:" + (70 + index++ * 65) + "px;left:12px";
      element.dataset.position = JSON.stringify(marker.options.position);
      host.append(element);
    }};
  }
  setCamera(options) { this.host.dataset.camera = JSON.stringify(options); }
  dispose() { this.host.replaceChildren(); }
}
`;

async function openRoute(page: Page, options: {
  maps?: boolean; missingStops?: boolean; failRoute?: boolean; failMap?: boolean;
  startEmpty?: boolean;
  explanationDisabled?: boolean;
  savedPlan?: SimulationPlan;
  declaredReturns?: DeclaredReturn[];
  returnReadFails?: boolean;
  pickupAccepted?: boolean;
  customPickup?: boolean;
  routeGeometry?: number[][];
} = {}) {
  let routeCalls = 0;
  let automaticCalls = 0;
  let explanationCalls = 0;
  const declared: DeclaredReturn[] = [...options.declaredReturns ?? []];
  let savedPlan = options.savedPlan ?? plan;
  const errors: string[] = [];
  page.on("pageerror", error => errors.push(error.message));
  await page.route("**/*", async intercepted => {
    const url = new URL(intercepted.request().url());
    if (url.origin !== origin) return intercepted.abort();
    const path = url.pathname;
    if (path === "/api/config") return intercepted.fulfill({ json: {
      auth_mode: "local", policy_version: "route-test", maps_client_id: options.maps === false ? "" : "test-maps",
      tenant_id: "", client_id: "", scope: "",
      generative_explanation_enabled: !options.explanationDisabled,
    } });
    if (path === "/api/catalog") return intercepted.fulfill({ json: { robots: [robot], vehicles: [vehicle], can_approve: false } });
    if (path.startsWith("/api/budgets/")) return intercepted.fulfill({ json: { budget: null } });
    if (path === `/api/plans/${savedPlan.id}`) return intercepted.fulfill({ json: {
      ...savedPlan, request: { ...savedPlan.request, ...(options.missingStops ? { route_stops: null } : {}) },
    } });
    if (path === "/api/orders/demo") return intercepted.fulfill({ json: {
      ...plan.request, lot_id: "AUTO-TEST",
    } });
    if (path === "/api/returns") {
      if (intercepted.request().method() === "POST") {
        expect(intercepted.request().postDataJSON()).toEqual({
          lot_id: "AUTO-TEST", reference: "RET-UI-EXPLICIT", stop: options.customPickup ? 4 : 1,
          ...(options.customPickup ? { pickup_point: {
            stop: 4, name: "Domicile fourni", longitude: 2.39, latitude: 48.87,
          } } : {}),
          length_cm: 20, width_cm: 20, height_cm: 20, weight_kg: 2,
          ready_date: plan.request.service_date, latest_date: plan.request.service_date,
          fragile: false, can_rotate: false, transport_authorized: true,
        });
        declared.push({ id: "return-browser-fixture", declaration: intercepted.request().postDataJSON() });
        return intercepted.fulfill({ status: 201, json: declared.at(-1) });
      }
      return options.returnReadFails
        ? intercepted.fulfill({ status: 503, json: { detail: "Lecture des retours indisponible pour ce test" } })
        : intercepted.fulfill({ json: { lot_id: "AUTO-TEST", returns: declared } });
    }
    if (path === "/api/plans/automatic") {
      automaticCalls++;
      expect(intercepted.request().postDataJSON()).toEqual({
        depot_id: "DEPOT-SIM", mode: "sensitive", objective_policy: "value-first-v1",
      });
      savedPlan = { ...plan, result: { ...plan.result, automatic: { ...automatic,
        returns: declared.map(item => ({
          id: item.id, reference: item.declaration.reference, stop: item.declaration.stop,
          source_stop: item.declaration.stop, weight_kg: item.declaration.weight_kg,
          status: "proposed-shared-collection", appointment_confirmed: false,
        })),
        return_bay: declared.length ? { x: 0, y: 180, z: 0, length: 400,
          width: 20, height: 200, reserved_weight_kg: 2 } : null,
      } } };
      return intercepted.fulfill({ json: savedPlan });
    }
    if (path === `/api/plans/${plan.id}/explanation`) {
      explanationCalls++;
      expect(intercepted.request().postDataJSON()).toEqual({ version: plan.version });
      savedPlan = { ...savedPlan, version: plan.version + 1,
        explanation: { summary: "Explication générée de test, sans décision ni départ réel.",
          fact_ids: ["service", "limits"], model_deployment: "explicit-test-model",
          generated_at: "2026-12-16T12:00:00Z", advisory_only: true,
          source_plan_version: plan.version } };
      return intercepted.fulfill({ json: savedPlan });
    }
    if (path === `/api/plans/${savedPlan.id}/pickup-proposal`) {
      expect(intercepted.request().postDataJSON()).toEqual({
        version: savedPlan.version, return_id: "HOME-RETURN", max_detour_m: 2000,
      });
      if (!options.pickupAccepted) return intercepted.fulfill({ json: {
        status: "alternative-date-to-confirm", detail: "Détour supérieur au seuil demandé.",
        reasons: ["Détour mesuré : 3000 m, seuil choisi : 2000 m."],
        alternative: { date: "2026-12-19", within_declared_window: false,
          detail: "Prochain passage du calendrier connu ; disponibilité camion à confirmer." },
      } });
      const point = declared.find(item => item.id === "HOME-RETURN")!.declaration.pickup_point!;
      savedPlan = { ...savedPlan, id: "c5094df7-686d-4caf-9bd9-3dc2e7ae08af",
        request: { ...savedPlan.request, route_stops: [...plan.request.route_stops!, point] },
        result: { ...savedPlan.result, automatic: { ...automatic,
          source_stops: [...plan.request.route_stops!, point],
          source_stop_ids: { "1": 1, "2": 2, "3": 3, "4": 4 },
          returns: [{ id: "HOME-RETURN", reference: "RET-HOME", stop: 4, source_stop: 4,
            weight_kg: 2, status: "proposed-shared-collection", appointment_confirmed: false }],
        }, pickup_insertion: {
          source_plan_id: plan.id, source_plan_version: plan.version, return_id: "HOME-RETURN",
          truck_id: null, max_detour_m: 2000, detour_m: 2000, delta_distance_m: 2000,
          baseline_distance_m: 3200, distance_m: 5200, delta_driving_seconds: 200,
          same_delivery_stop: false, live_availability_confirmed: false, limitations: [],
          operations: [{ source_stop: 4, delivery_ids: [], collection_ids: ["HOME-RETURN"],
            load_before_kg: 0, load_after_kg: 2 }],
        } },
      };
      return intercepted.fulfill({ json: { status: "proposed", plan: savedPlan } });
    }
    if (path === `/api/plans/${savedPlan.id}/route`) {
      expect(intercepted.request().method()).toBe("POST");
      expect(url.search).toBe(savedPlan.truck_id
        ? `?truck_id=${encodeURIComponent(savedPlan.truck_id)}` : "");
      routeCalls++;
      return options.failRoute
        ? intercepted.fulfill({ status: 503, json: { detail: "Routage indisponible pour ce test" } })
        : intercepted.fulfill({ json: { geometry: options.routeGeometry ?? geometry,
          duration_seconds: 601, source: "Azure Maps · test",
          stops: plan.request.route_stops, order_optimized: false, simulation: true } });
    }
    if (path.startsWith("/api/")) throw new Error(`Unexpected API request: ${path}`);
    if (/\/atlas-esm\.min-[\w-]+\.js$/.test(path))
      return intercepted.fulfill({ contentType: "application/javascript",
        body: `const renderError = ${Boolean(options.failMap)};\n${atlas}` });
    const file = path === "/" ? join(dist, "index.html")
      : path.startsWith("/assets/") ? join(dist, "assets", path.slice("/assets/".length)) : undefined;
    if (!file) return intercepted.abort();
    return intercepted.fulfill({ body: await readFile(file), contentType: path.endsWith(".js")
      ? "application/javascript" : path.endsWith(".css") ? "text/css" : "text/html" });
  });
  await page.goto(options.startEmpty ? origin : `${origin}/?plan=${plan.id}`);
  await page.getByRole("button", { name: savedPlan.result.fleet
    ? "Trajets et colis du lot" : "Trajet", exact: true }).click();
  return { calls: () => routeCalls, automaticCalls: () => automaticCalls,
    explanationCalls: () => explanationCalls, declarations: () => declared.length, errors };
}

test("one automatic action replaces manual preparation and generation stays explicit", async ({ page }) => {
  const state = await openRoute(page, { startEmpty: true });
  await expect(page.locator("#robot")).not.toBeVisible();
  expect(state.automaticCalls()).toBe(0);
  expect(state.explanationCalls()).toBe(0);
  await page.locator("details.preparation > summary").click();
  await expect(page.locator("#robot")).toBeVisible();
  await page.getByRole("button", { name: "Proposer une tournée", exact: true }).click();
  const decision = page.getByRole("region", { name: "Choix automatique" });
  await expect(decision).toContainText("Robot de test + Fourgon de test");
  await expect(page.getByRole("img", { name: /Chargement 3D/ })).toBeVisible();
  await expect(page.locator("#robot")).not.toBeVisible();
  expect(state.automaticCalls()).toBe(1);
  expect(state.calls()).toBe(0);
  expect(state.explanationCalls()).toBe(0);
  await decision.getByText("Pourquoi cette proposition ?", { exact: true }).click();
  await expect(decision).toContainText("Aucun score de churn");
  await decision.getByRole("button", { name: "Expliquer avec l’IA" }).click();
  await expect(decision).toContainText("Explication générée de test");
  expect(state.explanationCalls()).toBe(1);
  expect(state.automaticCalls()).toBe(1);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  expect(state.errors).toEqual([]);
});

test("disabled generative explanation is visible without blocking the automatic proposal", async ({ page }) => {
  const state = await openRoute(page, { startEmpty: true, explanationDisabled: true });
  await page.getByRole("button", { name: "Proposer une tournée", exact: true }).click();
  const decision = page.getByRole("region", { name: "Choix automatique" });
  await decision.getByText("Pourquoi cette proposition ?", { exact: true }).click();
  await expect(decision.getByRole("button", { name: "Expliquer avec l’IA" })).toBeDisabled();
  await expect(decision).toContainText("La proposition reste utilisable sans elle");
  expect(state.explanationCalls()).toBe(0);
  expect(state.automaticCalls()).toBe(1);
  expect(state.errors).toEqual([]);
});

test("contractual SLA amounts are per parcel, rounded to cents, and separate from payout conditions", async ({ page }) => {
  const missingPrice = { ...orders[3], sla_refund_percent: 50 as const };
  Reflect.deleteProperty(missingPrice, "revenue_cents");
  const savedPlan: SimulationPlan = { ...plan, request: { ...plan.request, parcels: [
    { ...orders[0], revenue_cents: 1002, sla_refund_percent: 25 },
    { ...orders[1], revenue_cents: 500, sla_refund_percent: 50 },
    { ...orders[2], sla_refund_percent: null },
    missingPrice,
  ] } };
  const state = await openRoute(page, { savedPlan, maps: false });
  const contracts = page.locator('details[aria-label="Montants contractuels SLA"]');
  await contracts.getByText("SLA contractuel · montant par colis", { exact: true }).click();
  const table = contracts.getByRole("table", { name: "Montants contractuels par colis", exact: true });
  const rounded = table.getByRole("row").filter({ hasText: "RETENU-FRAGILE" });
  await expect(rounded.getByRole("cell").nth(1)).toHaveText("2,51 €");
  await expect(rounded.getByRole("cell").nth(2)).toHaveText("10,02 € × 25 %");
  const known = table.getByRole("row").filter({ hasText: "RETENU-STANDARD" });
  await expect(known.getByRole("cell").nth(1)).toHaveText("2,50 €");
  await expect(known.getByRole("cell").nth(2)).toHaveText("5,00 € × 50 %");
  for (const id of ["RETENU-CLIENT2", "ECARTE-SECRET"]) {
    const incomplete = table.getByRole("row").filter({ hasText: id });
    await expect(incomplete.getByRole("cell").nth(1)).toHaveText("Contrat à renseigner");
    await expect(incomplete.getByRole("cell").nth(2)).toHaveText("Prix ou taux contractuel manquant");
    await expect(incomplete).not.toContainText("€");
  }
  await expect(table).not.toContainText("≤");
  const conditions = contracts.locator(":scope > p");
  await expect(conditions).toContainText("retard recevable, réclamation et absence d’exclusion");
  await expect(conditions).toContainText("ni une probabilité de retard, ni un versement automatique");
  await expect(table).not.toContainText("versement automatique");
  expect(state.calls()).toBe(0);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  expect(state.errors).toEqual([]);
});

test("a return requires explicit authorization, survives rereading and reserves an empty bay", async ({ page }) => {
  const state = await openRoute(page, { startEmpty: true });
  const panel = page.locator(".return-declaration");
  await panel.getByText("Intégrer un retour à la tournée", { exact: true }).click();
  await panel.getByRole("button", { name: "Lire les arrêts du lot source" }).click();
  await panel.getByLabel("Référence sans donnée personnelle").fill("RET-UI-EXPLICIT");
  await panel.getByLabel("Longueur (cm)", { exact: true }).fill("20");
  await panel.getByLabel("Largeur (cm)", { exact: true }).fill("20");
  await panel.getByLabel("Hauteur (cm)", { exact: true }).fill("20");
  await panel.getByLabel("Poids (kg)", { exact: true }).fill("2");
  await expect(panel.getByLabel("Rotation au sol autorisée")).not.toBeChecked();
  await panel.getByRole("button", { name: "Déclarer le retour" }).click();
  expect(state.declarations()).toBe(0);
  await panel.getByRole("checkbox", { name: /Collecte autorisée sur cette période/ }).check();
  await panel.getByRole("button", { name: "Déclarer le retour" }).click();
  await expect(panel.getByRole("status")).toContainText("Retour enregistré");
  await panel.getByRole("button", { name: "Relire les retours enregistrés" }).click();
  await expect(panel.getByRole("list", { name: "Retours déclarés" })).toContainText("RET-UI-EXPLICIT");
  expect(state.declarations()).toBe(1);
  await page.getByRole("button", { name: "Proposer une tournée", exact: true }).click();
  await expect(page.getByRole("region", { name: "Choix automatique" })).toContainText("1 retour(s)");
  await expect(page.locator("g[aria-label='Zone vide réservée aux retours']")).toHaveCount(1);
  await page.reload();
  await expect(page.getByRole("region", { name: "Choix automatique" })).toContainText("1 retour(s)");
  expect(state.automaticCalls()).toBe(1);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  expect(state.errors).toEqual([]);
});

test("a home pickup declaration persists the fixed coordinates supplied by the requester", async ({ page }) => {
  const state = await openRoute(page, { startEmpty: true, customPickup: true });
  const panel = page.locator(".return-declaration");
  await panel.getByText("Intégrer un retour à la tournée", { exact: true }).click();
  await panel.getByRole("button", { name: "Lire les arrêts du lot source" }).click();
  await panel.getByLabel("Référence sans donnée personnelle").fill("RET-UI-EXPLICIT");
  await panel.getByLabel("Point de collecte", { exact: true }).selectOption("custom");
  await panel.getByLabel("Adresse ou nom du point", { exact: true }).fill("Domicile fourni");
  await panel.getByLabel("Longitude de collecte", { exact: true }).fill("2.39");
  await panel.getByLabel("Latitude de collecte", { exact: true }).fill("48.87");
  for (const label of ["Longueur (cm)", "Largeur (cm)", "Hauteur (cm)"])
    await panel.getByLabel(label, { exact: true }).fill("20");
  await panel.getByLabel("Poids (kg)", { exact: true }).fill("2");
  await panel.getByRole("checkbox", { name: /Collecte autorisée sur cette période/ }).check();
  await panel.getByRole("button", { name: "Déclarer le retour" }).click();
  await expect(panel.getByRole("status")).toContainText("choisissez un détour maximal");
  expect(state.declarations()).toBe(1);
  expect(state.errors).toEqual([]);
});

test("map shows authorized retained and excluded parcels but traces only provider geometry", async ({ page }) => {
  const state = await openRoute(page);
  const panel = page.getByRole("region", { name: "Simulation du trajet" });
  await expect(panel.locator(".route-pin")).toHaveCount(4);
  await expect(panel.locator(".route-pin.route-status-excluded")).toContainText("Client exclu");
  expect(await panel.locator("[data-position]").evaluateAll(elements =>
    elements.map(element => JSON.parse(element.getAttribute("data-position")!))))
    .toEqual(plan.request.route_stops?.map(stop => [stop.longitude, stop.latitude]));
  expect(state.calls()).toBe(0);
  const marker = panel.getByRole("button", { name: /Arrêt 1 · Client Paris 1 .*voir les colis/ });
  await marker.focus();
  await page.keyboard.press("Enter");
  const detail = page.getByRole("region", { name: "Détail arrêt 1" });
  await expect(detail).toContainText("2 colis retenus · 10 kg");
  await expect(detail).toContainText("Échéance 17/12/2026");
  await expect(detail).toContainText("Fragile");
  expect(await detail.locator(".route-parcels li > strong").allTextContents())
    .toEqual(["RETENU-STANDARD", "RETENU-FRAGILE"]);
  await expect(detail).not.toContainText("ECARTE-SECRET");
  await detail.getByRole("button", { name: "Fermer la fiche de l’arrêt" }).focus();
  await page.keyboard.press("Escape");
  await expect(detail).toHaveCount(0);
  await expect(marker).toBeFocused();
  const secondMarker = panel.getByRole("button", { name: /Arrêt 2 · Client Paris 2 .*voir les colis/ });
  if (test.info().project.use.hasTouch) await secondMarker.tap();
  else await secondMarker.click();
  const secondDetail = page.getByRole("region", { name: "Détail arrêt 2" });
  await expect(secondDetail).toContainText("1 colis retenu · 4 kg");
  await expect(secondDetail.locator(".route-parcels li")).toHaveCount(1);
  await secondDetail.getByRole("button", { name: "Fermer la fiche de l’arrêt" }).click();
  await panel.getByRole("button", { name: /Arrêt 3 · Client exclu .*0 retenu · 1 écarté/ }).click();
  const excludedDetail = page.getByRole("region", { name: "Détail arrêt 3" });
  await expect(excludedDetail).toContainText("ECARTE-SECRET");
  await expect(excludedDetail).toContainText("Exclu de ce scénario");
  await expect(excludedDetail).toContainText("Priorité archivée : échéance et reports");
  await expect(excludedDetail).toContainText("Comparaison détaillée non disponible");
  await excludedDetail.getByRole("button", { name: "Fermer la fiche de l’arrêt" }).click();
  await panel.getByRole("button", { name: "Tracer le parcours" }).click();
  await expect(panel.getByRole("status")).toContainText("11 min de conduite estimées");
  await expect(panel.locator(".route-canvas")).toHaveAttribute("data-route-geometry", JSON.stringify(geometry));
  expect(geometry).not.toContainEqual([2.37, 48.84]);
  expect(state.calls()).toBe(1);
  await panel.locator(".route-stops > li").last().getByRole("button").click();
  await expect(page.getByRole("region", { name: "Détail arrêt 0" })).toContainText("3 colis · 14 kg");
  await panel.getByRole("button", { name: "Voir toute la tournée" }).click();
  await expect(page.getByRole("region", { name: "Détail arrêt 0" })).toHaveCount(0);
  expect(state.calls()).toBe(1);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.getByRole("button", { name: "Chargement", exact: true }).click();
  await page.getByRole("button", { name: "Trajet", exact: true }).click();
  await expect(panel.locator(".route-pin")).toHaveCount(4);
  expect(state.errors).toEqual([]);
});

test("a routing failure never draws a replacement line", async ({ page }) => {
  const state = await openRoute(page, { failRoute: true });
  const panel = page.getByRole("region", { name: "Simulation du trajet" });
  await expect(panel.locator(".route-pin")).toHaveCount(4);
  await panel.getByRole("button", { name: "Tracer le parcours" }).click();
  await expect(panel.getByRole("alert")).toContainText("Aucun trajet routier n’est inventé");
  await expect(panel.locator(".route-canvas")).toHaveAttribute("data-route-geometry", "");
  await expect(panel.locator(".route-summary")).toHaveCount(0);
  expect(state.calls()).toBe(1);
  expect(state.errors).toEqual([]);
});

test("mixed stops expose recorded business decisions without inventing comparisons", async ({ page }) => {
  const mixed = parcel("ECARTE-MIXTE", 1, 2);
  const savedPlan: SimulationPlan = {
    ...plan, request: { ...plan.request, parcels: [...orders, mixed] },
    result: { ...plan.result,
      excluded: [...plan.result.excluded, { id: mixed.id, priority: 12, arbitration: true,
        reason: "Motif archivé remplacé par la décision détaillée" }],
      decisions: [
        { id: "RETENU-STANDARD", selected: true, truck_id: "CAMION-2", priority: 87,
          facts: [{ label: "Reports antérieurs", value: "3" }], reason: "Échéance prioritaire et reports",
          comparison: "Priorité 87 contre 12 pour ECARTE-MIXTE dans la recherche évaluée.",
          search_truncated: false },
        { id: mixed.id, selected: false, priority: 12,
          facts: [{ label: "Échéance", value: "18/12/2026" }, { label: "Signal client", value: null }],
          reason: "Priorité métier inférieure dans la combinaison évaluée",
          comparison: "RETENU-STANDARD possède trois reports et une échéance plus proche.",
          search_truncated: true },
        { id: "COLIS-HORS-PLAN", selected: false, priority: 1, facts: [], reason: "HORS-PERIMETRE",
          comparison: "", search_truncated: false },
      ],
    },
  };
  const state = await openRoute(page, { savedPlan });
  const panel = page.getByRole("region", { name: "Simulation du trajet" });
  const marker = panel.locator(".route-pin.route-status-mixed");
  await expect(marker).toContainText("Mixte · 2 retenus · 1 écarté");
  await marker.click();
  const detail = page.getByRole("region", { name: "Détail arrêt 1" });
  expect(await detail.locator(".route-parcels li > strong").allTextContents())
    .toEqual(["RETENU-STANDARD", "RETENU-FRAGILE", mixed.id]);
  const selected = detail.locator(".route-parcels li").filter({ hasText: "Camion CAMION-2" });
  await expect(selected).toContainText("Échéance prioritaire et reports");
  await expect(selected).toContainText("Priorité calculée : 87");
  const excluded = detail.locator(".route-parcel-excluded");
  await expect(excluded).toContainText("Priorité métier inférieure");
  await expect(excluded).toContainText("Échéance18/12/2026");
  await expect(excluded).toContainText("Signal clientNon renseigné");
  await expect(excluded).toContainText("RETENU-STANDARD possède trois reports");
  await expect(excluded).toContainText("ne prouve pas un optimum global");
  await expect(excluded).not.toContainText("Motif archivé remplacé");
  await expect(panel).not.toContainText("HORS-PERIMETRE");
  await detail.getByRole("button", { name: "Fermer la fiche de l’arrêt" }).click();
  await panel.locator(".route-manifest > summary").click();
  await expect(panel.locator(".route-manifest")).toContainText("Priorité métier inférieure");
  expect(state.calls()).toBe(0);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  expect(state.errors).toEqual([]);
});

test("automatic maps use original source stops, not visit ranks or the unrestricted catalogue", async ({ page }) => {
  const sourceStops = plan.request.route_stops!.map((stop, i) => ({
    ...stop, stop: [0, 42, 17, 99][i],
  }));
  const savedPlan: SimulationPlan = { ...plan,
    request: { ...plan.request, parcels: [...orders, parcel("SANS-CORRESPONDANCE", 4, 1)],
      route_stops: plan.request.route_stops!.map(stop => ({
        ...stop, longitude: 0, latitude: 0, name: "Rang remappé, pas un point source",
      })) },
    result: { ...plan.result, automatic: { ...automatic,
      source_stops: [...sourceStops, { stop: 77, name: "CLIENT-HORS-PLAN", longitude: 4, latitude: 45 }],
      source_stop_ids: { "1": 42, "2": 17, "3": 99 },
      returns: [{ id: "RETURN-42", reference: "Collecte source 42", stop: 1, source_stop: 42,
        weight_kg: 1, status: "proposed", appointment_confirmed: false }],
    } },
  };
  const state = await openRoute(page, { savedPlan });
  const panel = page.getByRole("region", { name: "Simulation du trajet" });
  await expect(panel.locator(".route-pin")).toHaveCount(4);
  expect(await panel.locator("[data-position]").evaluateAll(elements =>
    elements.map(element => JSON.parse(element.getAttribute("data-position")!))))
    .toEqual([...sourceStops].sort((a, b) => a.stop - b.stop).map(stop => [stop.longitude, stop.latitude]));
  await expect(panel).not.toContainText("CLIENT-HORS-PLAN");
  await expect(panel).not.toContainText("Rang remappé");
  await panel.getByRole("button", { name: /Arrêt 42 · Client Paris 1/ }).click();
  const detail = page.getByRole("region", { name: "Détail arrêt 42" });
  await expect(detail).toContainText("RETENU-STANDARD");
  await expect(detail).toContainText("Collecte source 42");
  await expect(detail).not.toContainText("RETENU-CLIENT2");
  await detail.getByRole("button", { name: "Fermer la fiche de l’arrêt" }).click();
  await panel.getByRole("button", { name: /Arrêt 99 · Client exclu/ }).click();
  await expect(page.getByRole("region", { name: "Détail arrêt 99" })).toContainText("Exclu de ce scénario");
  await panel.getByRole("button", { name: "Tracer le parcours" }).click();
  await expect(panel.locator(".route-canvas")).toHaveAttribute("data-route-geometry", JSON.stringify(geometry));
  await panel.locator(".route-manifest > summary").click();
  await expect(panel.locator(".route-manifest")).toContainText("SANS-CORRESPONDANCE");
  await expect(panel.locator(".route-manifest")).toContainText("Statut non renseigné");
  await expect(panel).toContainText("1 colis sans coordonnées exploitables");
  expect(state.calls()).toBe(1);
  expect(state.errors).toEqual([]);
});

test("an entirely excluded demand remains visible without enabling a retained route", async ({ page }) => {
  const savedPlan: SimulationPlan = { ...plan,
    request: { ...plan.request, parcels: [orders[3]] },
    result: { ...plan.result, placements: [], load_order: [], unload_order: [] },
  };
  const state = await openRoute(page, { savedPlan });
  const panel = page.getByRole("region", { name: "Simulation du trajet" });
  await expect(panel.locator(".route-pin")).toHaveCount(2);
  await expect(panel.locator(".route-pin.route-status-excluded")).toContainText("1 écarté");
  await expect(panel.getByRole("button", { name: "Tracer le parcours" })).toBeDisabled();
  await panel.locator(".route-pin.route-status-excluded").click();
  await expect(page.getByRole("region", { name: "Détail arrêt 3" })).toContainText("Exclu de ce scénario");
  expect(state.calls()).toBe(0);
  expect(state.errors).toEqual([]);
});

test("fleet map keeps all assignments visible while tracing only the encoded selected truck", async ({ page }) => {
  const truck = "CAMION /?&é";
  const truckGeometry = [geometry[0], geometry[2], geometry[4]];
  const savedPlan = fleetFixture(truck);
  const state = await openRoute(page, { savedPlan, routeGeometry: truckGeometry });
  const panel = page.getByRole("region", { name: "Simulation du trajet" });
  await expect(page.getByText("SLA contractuel · montant par colis", { exact: true })).toBeVisible();
  const businessDetails = page.locator('details[aria-label="Critères et contrats par colis"]');
  await businessDetails.locator(":scope > summary").click();
  await expect(businessDetails).toContainText("Identité et score numérique client : non disponibles");
  await expect(businessDetails).toContainText("aucun rapprochement avec un compte client réel n’est supposé");
  await expect(panel.locator(".route-pin")).toHaveCount(4);
  await expect(panel).toContainText(`Parcours affiché : camion ${truck}`);
  await expect(panel).toContainText("1 client sur ce parcours");
  const selectedStop = panel.getByRole("button", { name: /Arrêt 1 · Client Paris 1/ });
  await expect(selectedStop).toHaveAttribute("data-traced-stop", "true");
  await expect(selectedStop).toContainText("2 sur ce parcours");
  const otherStop = panel.getByRole("button", { name: /Arrêt 2 · Client Paris 2/ });
  await expect(otherStop).toHaveAttribute("data-traced-stop", "false");
  await expect(otherStop).toHaveClass(/route-other-truck/);
  await expect(otherStop).toContainText("autre camion, hors parcours affiché");
  await otherStop.click();
  const detail = page.getByRole("region", { name: "Détail arrêt 2" });
  await expect(detail).toContainText("Retenu · Camion CAMION-2 · Autre camion, hors parcours affiché");
  await expect(detail).toContainText("Affectation enregistrée pour RETENU-CLIENT2");
  await expect(detail).toContainText("Comparaison enregistrée sur la flotte.");
  await detail.getByRole("button", { name: "Fermer la fiche de l’arrêt" }).click();
  await panel.getByRole("button", { name: "Tracer le parcours" }).click();
  await expect(panel.locator(".route-canvas")).toHaveAttribute("data-route-geometry", JSON.stringify(truckGeometry));
  await panel.locator(".route-manifest > summary").click();
  const manifest = panel.locator(".route-manifest");
  await expect(manifest).toContainText("RETENU-CLIENT2");
  await expect(manifest).toContainText("Échéance moins proche dans la sélection globale");
  await page.getByRole("group", { name: "Camions affectés" })
    .getByRole("button", { name: "CAMION-2 · 1 colis", exact: true }).click();
  await expect(panel).toContainText("Parcours affiché : camion CAMION-2");
  await expect(panel.locator(".route-canvas")).toHaveAttribute("data-route-geometry", "");
  await expect(panel.getByRole("button", { name: /Arrêt 2 · Client Paris 2/ }))
    .toHaveAttribute("data-traced-stop", "true");
  await expect(panel.getByRole("button", { name: /Arrêt 1 · Client Paris 1/ }))
    .toHaveAttribute("data-traced-stop", "false");
  expect(state.calls()).toBe(1);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  expect(state.errors).toEqual([]);
});

test("linked fictitious clients expose monetary score contributions and synthetic provenance, not trained risk", async ({ page }) => {
  const savedPlan = fleetFixture();
  savedPlan.request = { ...savedPlan.request,
    parcels: orders.map(p => ({ ...p, sla_refund_percent: 50 })) };
  savedPlan.result.customer_scores = {
    version: "UI-SYNTHETIC-v1", source: "explicit-browser-fixture",
    policy: "HYP-F16/F17 · UI-SYNTHETIC-v1", simulation: true, score_kind: "monetary-value-at-stake",
    values_cents: { "RETENU-FRAGILE": 7750, "RETENU-STANDARD": 7750,
      "RETENU-CLIENT2": 250, "ECARTE-SECRET": 250 },
    clients: [
      { id: "FICTIF-BUSINESS", name: "Atelier Boréal (fictif)", kind: "business", at_risk: true,
        annual_revenue_cents: 100_000, contract_amount_cents: 500, acquisition_cost_cents: 50_000,
        retention_value_cents: 15_000, score_cents: 15_500,
        parcel_ids: ["RETENU-FRAGILE", "RETENU-STANDARD"] },
      { id: "FICTIF-INDIVIDUAL", name: "Camille Démo (fictif)", kind: "individual", at_risk: false,
        annual_revenue_cents: 20_000, contract_amount_cents: 500, acquisition_cost_cents: 10_000,
        retention_value_cents: 0, score_cents: 500,
        parcel_ids: ["RETENU-CLIENT2", "ECARTE-SECRET"] },
    ],
  };
  const state = await openRoute(page, { savedPlan, maps: false });
  const details = page.locator('details[aria-label="Critères et contrats par colis"]');
  await details.locator(":scope > summary").click();
  await expect(details.locator(":scope > summary")).toContainText("Clients de démonstration et scores");
  const scores = details.getByRole("region", { name: "Scores des clients fictifs", exact: true });
  await expect(scores).toContainText("Jeu fictif explicitement déclaré · UI-SYNTHETIC-v1");
  await expect(scores).toContainText("pas une probabilité de churn ni une perte attendue");
  await expect(scores).not.toContainText(/modèle entraîné|risque prédit|probabilité calculée/i);
  const business = scores.locator("details").filter({ hasText: "Atelier Boréal (fictif)" });
  await business.locator(":scope > summary").click();
  await expect(business.locator(":scope > summary")).toHaveText("Atelier Boréal (fictif) · score 155,00 €");
  await expect(business).toContainText("FICTIF-BUSINESS · 2/2 colis affectés");
  for (const [label, value] of [
    ["Montants contractuels conditionnels", "5,00 €"],
    ["Contribution de rétention simulée", "150,00 €"],
    ["Chiffre d’affaires annuel synthétique", "1 000,00 €"],
    ["Coût d’acquisition de la politique", "500,00 €"],
    ["Signal de rétention déclaré dans le jeu fictif", "Compte signalé à risque"],
  ]) {
    await expect(business.getByText(label, { exact: true }).locator("+ dd")).toHaveText(value);
  }
  await expect(business).toContainText("Score = contrats + rétention. Source : HYP-F16/F17 · UI-SYNTHETIC-v1");
  await expect(business).toContainText("La valeur guide la sélection après les engagements obligatoires");
  await expect(business).toContainText("La marge et le nombre de colis ne passent pas devant cette valeur");
  const individual = scores.locator("details").filter({ hasText: "Camille Démo (fictif)" });
  await individual.locator(":scope > summary").click();
  await expect(individual.locator(":scope > summary")).toHaveText("Camille Démo (fictif) · score 5,00 €");
  await expect(individual).toContainText("FICTIF-INDIVIDUAL · 1/2 colis affectés");
  await expect(individual.getByText("Contribution de rétention simulée", { exact: true }).locator("+ dd"))
    .toHaveText("0,00 €");
  await expect(individual).toContainText("Aucun signal déclaré");
  expect(state.calls()).toBe(0);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  expect(state.errors).toEqual([]);
});

for (const accepted of [true, false]) test(`home pickup ${accepted ? "inserts the measured detour" : "offers a known alternative date"}`, async ({ page }) => {
  const saved = { ...plan, result: { ...plan.result, automatic: { ...automatic,
    source_stop_ids: { "1": 1, "2": 2, "3": 3 } } } };
  const home: DeclaredReturn = { id: "HOME-RETURN", declaration: {
    lot_id: "AUTO-TEST", reference: "RET-HOME", stop: 4, length_cm: 20, width_cm: 20,
    height_cm: 20, weight_kg: 2, ready_date: "2026-12-17", latest_date: "2026-12-17",
    fragile: false, can_rotate: true, transport_authorized: true,
    pickup_point: { stop: 4, name: "Domicile fourni", longitude: 2.39, latitude: 48.87 },
  } };
  const changedGeometry = [...geometry.slice(0, -1), [2.39, 48.87], geometry.at(-1)!];
  const state = await openRoute(page, { savedPlan: saved, declaredReturns: [home],
    pickupAccepted: accepted, routeGeometry: changedGeometry });
  const marker = page.locator(".route-pin").filter({ hasText: "Domicile fourni" });
  await expect(marker).toHaveAttribute("data-traced-stop", "false");
  await marker.click();
  const study = page.getByRole("region", { name: "Détail arrêt 4", exact: true })
    .getByRole("button", { name: "Chercher une tournée pour RET-HOME", exact: true });
  await expect(study).toBeDisabled();
  await page.getByLabel("Détour maximal accepté (m)", { exact: true }).fill("2000");
  await study.click();
  if (accepted) {
    await expect(page).toHaveURL(/plan=c5094df7-686d-4caf-9bd9-3dc2e7ae08af/);
    await expect(page.getByText("Nouvelle proposition d’enlèvement", { exact: false })).toBeVisible();
    const newPoint = page.locator(".route-pin").filter({ hasText: "Domicile fourni" });
    await expect(newPoint).toHaveAttribute("data-traced-stop", "true");
    await expect(page.locator(".route-canvas")).toHaveAttribute("data-route-geometry", JSON.stringify(changedGeometry));
    await newPoint.click();
    await expect(page.getByRole("region", { name: "Détail arrêt 4", exact: true })).toContainText("0 livraison(s), puis 1 collecte(s)");
    expect(state.calls()).toBe(1);
  } else {
    await expect(page.getByRole("status").filter({ hasText: "Date alternative à confirmer" }))
      .toContainText("2026-12-19");
    await expect(page.getByRole("status").filter({ hasText: "Date alternative à confirmer" }))
      .toContainText("Hors période demandée");
    await expect(page).toHaveURL(new RegExp(`plan=${plan.id}`));
    expect(state.calls()).toBe(0);
  }
  expect(state.errors).toEqual([]);
});

test("return markers distinguish retained collection, archived exclusion and unevaluated requests", async ({ page }) => {
  const saved = fleetFixture();
  saved.result.automatic = { ...saved.result.automatic!,
    returns: [{ id: "COLLECTION", reference: "RET-COLLECTION", stop: 1, source_stop: 2,
      weight_kg: 2, status: "proposed-shared-collection", appointment_confirmed: false,
      truck_id: "CAMION-2" }],
    excluded_returns: [{ id: "EXCLUDED", reference: "RET-EXCLUDED", reason: "Fenêtre de collecte dépassée" }],
  };
  const declarations = [
    { id: "EXCLUDED", declaration: { lot_id: "AUTO-TEST", reference: "RET-EXCLUDED", stop: 1,
      length_cm: 20, width_cm: 20, height_cm: 20, weight_kg: 2, ready_date: "2026-12-17",
      latest_date: "2026-12-17", fragile: false, can_rotate: true, transport_authorized: true as const } },
    { id: "NEW", declaration: { lot_id: "AUTO-TEST", reference: "RET-NON-EVALUE", stop: 3,
      length_cm: 20, width_cm: 20, height_cm: 20, weight_kg: 2, ready_date: "2026-12-17",
      latest_date: "2026-12-17", fragile: false, can_rotate: true, transport_authorized: true as const } },
  ];
  const original = JSON.stringify(saved);
  const state = await openRoute(page, { savedPlan: saved, declaredReturns: declarations });
  const collection = page.locator(".route-pin").filter({ hasText: "Client Paris 2" });
  await expect(collection).toContainText("1 collecte(s) retenue(s)");
  await expect(collection).toHaveAttribute("data-traced-stop", "false");
  await collection.click();
  let popup = page.getByRole("region", { name: "Détail arrêt 2", exact: true });
  await expect(popup).toContainText("RET-COLLECTION");
  await expect(popup).toContainText("Collecte retenue · Camion CAMION-2 · hors parcours affiché");
  await page.getByRole("button", { name: "Fermer la fiche de l’arrêt", exact: true }).click();
  const excluded = page.locator(".route-pin").filter({ hasText: "Client Paris 1" });
  await expect(excluded).toContainText("1 retour(s) non retenu(s)");
  await excluded.click();
  popup = page.getByRole("region", { name: "Détail arrêt 1", exact: true });
  await expect(popup).toContainText("Motif archivé : Fenêtre de collecte dépassée");
  await page.getByRole("button", { name: "Fermer la fiche de l’arrêt", exact: true }).click();
  const unevaluated = page.locator(".route-pin").filter({ hasText: "Client exclu" });
  await expect(unevaluated).toContainText("1 retour(s) non évalué(s)");
  await expect(unevaluated).toHaveAttribute("data-traced-stop", "false");
  await unevaluated.click();
  popup = page.getByRole("region", { name: "Détail arrêt 3", exact: true });
  await expect(popup).toContainText("RET-NON-EVALUE");
  await expect(popup).toContainText("Recalcul nécessaire, aucun rejet établi");
  await expect(popup).not.toContainText("Motif archivé");
  await page.getByRole("button", { name: "Relire les demandes de retour", exact: true }).click();
  expect(state.calls()).toBe(0);
  expect(JSON.stringify(saved)).toBe(original);
  expect(state.errors).toEqual([]);
});

test("failed current-return read preserves the archived collection without fabricating a rejection", async ({ page }) => {
  const saved = { ...plan, result: { ...plan.result, automatic: { ...automatic,
    returns: [{ id: "SAVED-RETURN", reference: "RET-ARCHIVED", stop: 1, source_stop: 1,
      weight_kg: 2, status: "proposed-shared-collection", appointment_confirmed: false as const }],
  } } };
  await openRoute(page, { savedPlan: saved, returnReadFails: true });
  await expect(page.getByRole("alert")).toContainText("la liste courante n’est pas confirmée");
  const marker = page.locator(".route-pin").filter({ hasText: "Client Paris 1" });
  await expect(marker).toContainText("1 collecte(s) retenue(s)");
  await marker.click();
  await expect(page.getByRole("region", { name: "Détail arrêt 1", exact: true })).toContainText("RET-ARCHIVED");
});

test("without Maps the full authorized manifest stays available and routing is disabled", async ({ page }) => {
  const state = await openRoute(page, { maps: false });
  const panel = page.getByRole("region", { name: "Simulation du trajet" });
  await expect(panel.getByRole("button", { name: "Tracer le parcours" })).toBeDisabled();
  await expect(panel.locator(".route-canvas")).toHaveCount(0);
  await expect(panel.locator(".route-manifest")).toHaveAttribute("open");
  await expect(panel.locator(".route-manifest")).toContainText("RETENU-FRAGILE");
  await expect(panel.locator(".route-manifest")).toContainText("ECARTE-SECRET");
  await expect(panel.locator(".route-manifest")).toContainText("Exclu de ce scénario");
  await expect(panel.locator(".route-stops > li")).toHaveCount(5);
  expect(state.calls()).toBe(0);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  expect(state.errors).toEqual([]);
});

test("an archived plan without supplied points gets no fabricated map or route", async ({ page }) => {
  const state = await openRoute(page, { missingStops: true });
  const panel = page.getByRole("region", { name: "Simulation du trajet" });
  await expect(panel).toContainText("Coordonnées absentes sur ce plan archivé");
  await expect(panel.getByRole("button", { name: "Tracer le parcours" })).toBeDisabled();
  await expect(panel.locator(".route-canvas")).toHaveCount(0);
  await panel.locator(".route-manifest > summary").click();
  await expect(panel.locator(".route-manifest")).toContainText("ECARTE-SECRET");
  await expect(panel.locator(".route-manifest")).toContainText("RETENU-FRAGILE");
  expect(state.calls()).toBe(0);
  expect(state.errors).toEqual([]);
});

test("a basemap error keeps the selected-parcel cards readable without claiming a replacement map", async ({ page }) => {
  const state = await openRoute(page, { failMap: true });
  const panel = page.getByRole("region", { name: "Simulation du trajet" });
  await expect(panel.getByRole("alert")).toContainText("Fond Azure Maps indisponible");
  await expect(panel.locator(".route-manifest")).toHaveAttribute("open");
  await expect(panel.locator(".route-manifest")).toContainText("RETENU-CLIENT2");
  await expect(panel.locator(".route-manifest")).toContainText("ECARTE-SECRET");
  expect(state.calls()).toBe(0);
  expect(state.errors).toEqual([]);
});
