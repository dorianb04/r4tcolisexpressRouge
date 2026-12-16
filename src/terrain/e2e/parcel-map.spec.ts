import { readFile } from "node:fs/promises";
import { expect, test } from "@playwright/test";

test("delivery map keeps GPS facts readable and removes stale truck positions", async ({ page }) => {
  let fresh = true;
  const parcel = () => ({
    id: "SYNTHETIC-MAP", stage: "Acheminement", condition: "Conforme",
    blocked: false, exceptions: [], constraints: [], events: [],
    next_action: "Vérifier la situation du colis et les faits disponibles avant la prochaine remise ; consulter le dossier pour le détail complet des actions autorisées.",
    version: fresh ? 1 : 2, delay_minutes: 12, eta: "2026-12-17T14:30:00Z",
    eta_status: "Estimation actualisée", reference_eta: null, contract_due: null,
    progress: { status: "Acheminement", steps: [] },
    delay_claim: { available: false, request: null },
    transport: {
      fresh, simulated: true, position: fresh ? [2.35, 48.86] : null,
      position_at: "2026-12-17T14:00:00Z", trace: [[2.34, 48.85], [2.35, 48.86]],
    },
  });
  await page.route("**/portal", async route => route.fulfill({
    contentType: "text/html",
    body: await readFile(new URL("../../portal/static/index.html", import.meta.url), "utf8"),
  }));
  for (const [file, contentType] of [["app.js", "text/javascript"], ["style.css", "text/css"]]) {
    await page.route(`**/static/${file}`, async route => route.fulfill({
      contentType, body: await readFile(new URL(`../../portal/static/${file}`, import.meta.url), "utf8"),
    }));
  }
  await page.route("https://atlas.microsoft.com/**", route => route.fulfill({
    contentType: "text/javascript",
    body: route.request().url().endsWith(".js") ? `
      window.atlas = {
        Map: class {
          constructor(element) {
            this.element = element;
            const handlers = {};
            this.events = {
              add: (name, callback) => {
                handlers[name] = callback;
                if (name === "ready") queueMicrotask(callback);
              },
              fire: name => handlers[name]?.()
            };
            this.sources = { add() {} }; this.layers = { add() {} };
            this.markers = { add: marker => element.append(marker.content), remove: marker => marker.content.remove() };
          }
          setCamera() { this.element.dataset.frames = String(Number(this.element.dataset.frames || 0) + 1); }
          dispose() {}
        },
        HtmlMarker: class {
          constructor(options) { this.content = options.htmlContent; }
          setOptions() {}
        },
        source: { DataSource: class { setShapes() {} } },
        layer: { LineLayer: class {} },
        data: {
          Feature: class {}, LineString: class {},
          BoundingBox: { fromPositions: points => points }
        }
      };` : "",
  }));
  await page.route("**/config", route => route.fulfill({ json: {
    space: "suivi", auth_mode: "password", local: false, maps_enabled: true, network_demo: false,
  } }));
  await page.route("**/identity/login", route => route.fulfill({
    json: { access_token: "synthetic-browser-session-not-a-real-credential" },
  }));
  await page.route("**/tracking/whoami", route => route.fulfill({
    json: { subject: "synthetic-client", roles: ["Client"] },
  }));
  await page.route("**/tracking/parcels", route => route.fulfill({ json: [parcel()] }));
  await page.route("**/tracking/parcels/SYNTHETIC-MAP", route => route.fulfill({ json: parcel() }));
  await page.route("**/mobility/parcels/SYNTHETIC-MAP/maps-token", route => route.fulfill({
    json: { token: "synthetic-not-a-maps-token", client_id: "synthetic-account" },
  }));
  await page.goto("/portal");
  await page.getByLabel("Identifiant", { exact: true }).fill("synthetic-client");
  await page.getByLabel("Mot de passe", { exact: true }).fill("synthetic-not-a-password");
  await page.getByRole("button", { name: "Se connecter au démonstrateur" }).click();
  const parcelCard = page.locator('[data-parcel="SYNTHETIC-MAP"]');
  const size = await parcelCard.boundingBox();
  expect(size?.height).toBeGreaterThanOrEqual(44);
  expect(size?.height).toBeLessThanOrEqual(105);
  await expect(parcelCard).toContainText("Acheminement");
  await expect(parcelCard).toContainText("Conforme");
  await parcelCard.click();
  const panel = page.locator(".delivery-map");
  await expect(panel.getByText("GPS simulé", { exact: true })).toBeVisible();
  await expect(panel.getByText("+12 min", { exact: true })).toBeVisible();
  await expect(panel.getByRole("img", { name: "Camion de votre livraison" })).toHaveCount(1);
  const canvas = panel.locator(".map-canvas");
  await expect(canvas).toHaveAttribute("data-frames", "1");
  await panel.getByRole("button", { name: "Recentrer" }).click();
  await expect(canvas).toHaveAttribute("data-frames", "2");
  expect(await panel.evaluate(element => element.scrollWidth <= element.clientWidth)).toBe(true);

  const segments = await page.evaluate(`routeSegments({
    geometry: [[0, 0], [1, 0], [3, 0]], progress_percent: 50
  })`);
  expect(segments).toEqual({ covered: [[0, 0], [1, 0], [1.5, 0]], remaining: [[1.5, 0], [3, 0]] });
  expect(await page.evaluate("routeSegments({ geometry: [[0,0],[1,0]], progress_percent: 0 }).covered")).toEqual([]);
  expect(await page.evaluate("routeSegments({ geometry: [[0,0],[1,0]], progress_percent: 100 }).remaining")).toEqual([]);

  fresh = false;
  await page.getByRole("button", { name: "Actualiser", exact: true }).click();
  await expect(panel.getByRole("img", { name: "Camion de votre livraison" })).toHaveCount(0);
  await expect(panel.getByText("GPS non actualisé", { exact: true })).toBeVisible();
  await expect(panel.getByText("En attente du GPS", { exact: true })).toBeVisible();
  await expect(panel.getByText("Non calculable", { exact: true })).toBeVisible();
  await expect(canvas).toHaveAttribute("data-frames", "2");
  await page.evaluate('clientMap.map.events.fire("error")');
  await expect(panel.locator(".map-status")).toContainText("Fond Azure Maps indisponible");
  await expect(panel.getByText("Dernière position", { exact: true })).toBeVisible();
});
