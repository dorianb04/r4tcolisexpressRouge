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
    excluded: [{ id: "ECARTE-SECRET", reason: "Exclu de ce scénario", priority: 2, arbitration: false }],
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
} = {}) {
  let routeCalls = 0;
  let automaticCalls = 0;
  let explanationCalls = 0;
  const declared: DeclaredReturn[] = [];
  let savedPlan = plan;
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
    if (path === `/api/plans/${plan.id}`) return intercepted.fulfill({ json: {
      ...savedPlan, request: { ...savedPlan.request, ...(options.missingStops ? { route_stops: null } : {}) },
    } });
    if (path === "/api/orders/demo") return intercepted.fulfill({ json: {
      ...plan.request, lot_id: "AUTO-TEST",
    } });
    if (path === "/api/returns") {
      if (intercepted.request().method() === "POST") {
        expect(intercepted.request().postDataJSON()).toEqual({
          lot_id: "AUTO-TEST", reference: "RET-UI-EXPLICIT", stop: 1,
          length_cm: 20, width_cm: 20, height_cm: 20, weight_kg: 2,
          ready_date: plan.request.service_date, latest_date: plan.request.service_date,
          fragile: false, can_rotate: false, transport_authorized: true,
        });
        declared.push({ id: "return-browser-fixture", declaration: intercepted.request().postDataJSON() });
        return intercepted.fulfill({ status: 201, json: declared.at(-1) });
      }
      return intercepted.fulfill({ json: { lot_id: "AUTO-TEST", returns: declared } });
    }
    if (path === "/api/plans/automatic") {
      automaticCalls++;
      expect(intercepted.request().postDataJSON()).toEqual({
        depot_id: "DEPOT-SIM", mode: "sensitive",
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
    if (path === `/api/plans/${plan.id}/route`) {
      expect(intercepted.request().method()).toBe("POST");
      routeCalls++;
      return options.failRoute
        ? intercepted.fulfill({ status: 503, json: { detail: "Routage indisponible pour ce test" } })
        : intercepted.fulfill({ json: { geometry, duration_seconds: 601, source: "Azure Maps · test",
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
  await page.getByRole("button", { name: "Trajet", exact: true }).click();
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

test("map stop cards show retained parcels in unloading order and trace only provider geometry", async ({ page }) => {
  const state = await openRoute(page);
  const panel = page.getByRole("region", { name: "Simulation du trajet" });
  await expect(panel.locator(".route-pin")).toHaveCount(3);
  await expect(panel.locator(".route-pin").filter({ hasText: "Client exclu" })).toHaveCount(0);
  expect(await panel.locator("[data-position]").evaluateAll(elements =>
    elements.map(element => JSON.parse(element.getAttribute("data-position")!))))
    .toEqual(plan.request.route_stops?.slice(0, 3).map(stop => [stop.longitude, stop.latitude]));
  expect(state.calls()).toBe(0);
  const marker = panel.getByRole("button", { name: "Arrêt 1 · Client Paris 1 · voir les colis" });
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
  const secondMarker = panel.getByRole("button", { name: "Arrêt 2 · Client Paris 2 · voir les colis" });
  if (test.info().project.use.hasTouch) await secondMarker.tap();
  else await secondMarker.click();
  const secondDetail = page.getByRole("region", { name: "Détail arrêt 2" });
  await expect(secondDetail).toContainText("1 colis retenu · 4 kg");
  await expect(secondDetail.locator(".route-parcels li")).toHaveCount(1);
  await secondDetail.getByRole("button", { name: "Fermer la fiche de l’arrêt" }).click();
  await panel.getByRole("button", { name: "Tracer le parcours" }).click();
  await expect(panel.getByRole("status")).toContainText("11 min de conduite estimées");
  await expect(panel.locator(".route-canvas")).toHaveAttribute("data-route-geometry", JSON.stringify(geometry));
  expect(state.calls()).toBe(1);
  await panel.locator(".route-stops > li").last().getByRole("button").click();
  await expect(page.getByRole("region", { name: "Détail arrêt 0" })).toContainText("3 colis · 14 kg");
  await panel.getByRole("button", { name: "Voir toute la tournée" }).click();
  await expect(page.getByRole("region", { name: "Détail arrêt 0" })).toHaveCount(0);
  expect(state.calls()).toBe(1);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.getByRole("button", { name: "Chargement", exact: true }).click();
  await page.getByRole("button", { name: "Trajet", exact: true }).click();
  await expect(panel.locator(".route-pin")).toHaveCount(3);
  expect(state.errors).toEqual([]);
});

test("a routing failure never draws a replacement line", async ({ page }) => {
  const state = await openRoute(page, { failRoute: true });
  const panel = page.getByRole("region", { name: "Simulation du trajet" });
  await expect(panel.locator(".route-pin")).toHaveCount(3);
  await panel.getByRole("button", { name: "Tracer le parcours" }).click();
  await expect(panel.getByRole("alert")).toContainText("Aucun trajet routier n’est inventé");
  await expect(panel.locator(".route-canvas")).toHaveAttribute("data-route-geometry", "");
  await expect(panel.locator(".route-summary")).toHaveCount(0);
  expect(state.calls()).toBe(1);
  expect(state.errors).toEqual([]);
});

test("without Maps the same retained manifest stays available and routing is disabled", async ({ page }) => {
  const state = await openRoute(page, { maps: false });
  const panel = page.getByRole("region", { name: "Simulation du trajet" });
  await expect(panel.getByRole("button", { name: "Tracer le parcours" })).toBeDisabled();
  await expect(panel.locator(".route-canvas")).toHaveCount(0);
  await expect(panel.locator(".route-manifest")).toHaveAttribute("open");
  await expect(panel.locator(".route-manifest")).toContainText("RETENU-FRAGILE");
  await expect(panel.locator(".route-manifest")).not.toContainText("ECARTE-SECRET");
  await expect(panel.locator(".route-stops > li")).toHaveCount(4);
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
  expect(state.calls()).toBe(0);
  expect(state.errors).toEqual([]);
});

test("a basemap error keeps the selected-parcel cards readable without claiming a replacement map", async ({ page }) => {
  const state = await openRoute(page, { failMap: true });
  const panel = page.getByRole("region", { name: "Simulation du trajet" });
  await expect(panel.getByRole("alert")).toContainText("Fond Azure Maps indisponible");
  await expect(panel.locator(".route-manifest")).toHaveAttribute("open");
  await expect(panel.locator(".route-manifest")).toContainText("RETENU-CLIENT2");
  await expect(panel.locator(".route-manifest")).not.toContainText("ECARTE-SECRET");
  expect(state.calls()).toBe(0);
  expect(state.errors).toEqual([]);
});
