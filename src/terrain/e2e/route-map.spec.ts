import { readFile } from "node:fs/promises";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { expect, test, type Page } from "@playwright/test";
import type { Parcel, SimulationPlan } from "../src/api";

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
} = {}) {
  let routeCalls = 0;
  const errors: string[] = [];
  page.on("pageerror", error => errors.push(error.message));
  await page.route("**/*", async intercepted => {
    const url = new URL(intercepted.request().url());
    if (url.origin !== origin) return intercepted.abort();
    const path = url.pathname;
    if (path === "/api/config") return intercepted.fulfill({ json: {
      auth_mode: "local", policy_version: "route-test", maps_client_id: options.maps === false ? "" : "test-maps",
      tenant_id: "", client_id: "", scope: "",
    } });
    if (path === "/api/catalog") return intercepted.fulfill({ json: { robots: [robot], vehicles: [vehicle], can_approve: false } });
    if (path.startsWith("/api/budgets/")) return intercepted.fulfill({ json: { budget: null } });
    if (path === `/api/plans/${plan.id}`) return intercepted.fulfill({ json: {
      ...plan, request: { ...plan.request, ...(options.missingStops ? { route_stops: null } : {}) },
    } });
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
  await page.goto(`${origin}/?plan=${plan.id}`);
  await page.getByRole("button", { name: "Trajet", exact: true }).click();
  return { calls: () => routeCalls, errors };
}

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
