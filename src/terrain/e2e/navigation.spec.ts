import { readFile } from "node:fs/promises";
import { expect, test, type Page } from "@playwright/test";

async function openFromPortal(page: Page) {
  await page.route("**/portal", async route => route.fulfill({
    contentType: "text/html",
    body: await readFile(new URL("../../portal/static/index.html", import.meta.url), "utf8"),
  }));
  await page.route("**/static/app.js", async route => route.fulfill({
    contentType: "text/javascript",
    body: await readFile(new URL("../../portal/static/app.js", import.meta.url), "utf8"),
  }));
  await page.route("**/static/style.css", route => route.fulfill({ body: "" }));
  await page.route("**/config", route => {
    if (new URL(route.request().url()).pathname !== "/config") return route.fallback();
    return route.fulfill({ json: {
      space: "terrain", auth_mode: "password", local: false,
      loading_workshop_url: `${test.info().project.use.baseURL}/`, network_demo: false,
    } });
  });
  await page.route("**/identity/login", route => route.fulfill({
    json: { access_token: "synthetic-browser-session-not-a-real-credential" },
  }));
  await page.route("**/tracking/whoami", route => route.fulfill({
    json: { subject: "synthetic-driver", roles: ["Driver"] },
  }));
  await page.route("**/tracking/parcels", route => route.fulfill({ json: [] }));
  await page.goto("/portal");
  await expect(page).toHaveTitle("Box Radar · La prochaine remise, maîtrisée");
  await expect(page.locator(".brand")).toHaveText("Box RADAR");
  await page.getByLabel("Identifiant", { exact: true }).fill("synthetic-driver");
  await page.getByLabel("Mot de passe", { exact: true }).fill("synthetic-not-a-password");
  await page.getByRole("button", { name: "Se connecter au démonstrateur" }).click();
  return page.getByRole("link", { name: "Ouvrir l'Atelier", exact: true });
}

test.beforeEach(async ({ page }) => {
  await page.route("**/api/**", route => {
    const path = new URL(route.request().url()).pathname;
    if (path === "/api/config") return route.fulfill({ json: {
      auth_mode: "local", policy_version: "synthetic-browser-policy", orders_source: "fabric",
    } });
    if (path === "/api/catalog") return route.fulfill({ json: {
      robots: [{ id: "atlas", name: "Robot simulé", max_kg: 100, max_side_cm: 200, fragile: true }],
      vehicles: [{ id: "van-demo", name: "Véhicule simulé", length_cm: 500,
        width_cm: 200, height_cm: 200, payload_kg: 1000, reference_cost_cents: 5000 }],
      can_approve: false,
    } });
    if (path === "/api/orders/demo") return route.fulfill({ json: {
      parcels: [{ id: "SYNTHETIC-001", length_cm: 20, width_cm: 20, height_cm: 20,
        weight_kg: 1, revenue_cents: 1000, due: "2026-12-17", occasion: null,
        reports: 0, available: true, damage_hold: false, fragile: false,
        can_rotate: true, stackable: true, stop: 1 }],
      service_date: "2026-12-17", next_presentation_date: "2026-12-18",
      planning_source: "fictitious-calendar", route_stops: null,
    } });
    if (path.startsWith("/api/budgets/")) return route.fulfill({ json: { budget: null } });
    return route.fulfill({ status: 501, json: { detail: `Unexpected test request: ${path}` } });
  });
});

test("portal opens the workshop in the same tab without transmitting its session", async ({ page, context }) => {
  const link = await openFromPortal(page);
  await expect(link).toBeVisible();
  await expect(link).not.toHaveAttribute("target");
  const destination = new URL((await link.getAttribute("href"))!);
  expect([...destination.searchParams.keys()]).toEqual(["from"]);
  expect(destination.searchParams.get("from")).toBe("portal");
  await link.click();
  await expect(page).toHaveTitle("Box Radar • Atelier de chargement");
  await expect(page.locator(".topbar strong")).toHaveText("Box Radar");
  await expect(page.getByRole("heading", { name: "Atelier de chargement" })).toBeVisible();
  expect(context.pages()).toHaveLength(1);
  await page.getByRole("button", { name: "Retour au portail" }).click();
  await expect(page).toHaveURL(/\/portal$/);
});

test("preparation explains each prerequisite and protects an uncalculated draft on return", async ({ page }) => {
  const link = await openFromPortal(page);
  await link.click();
  await page.locator("details.preparation > summary").click();
  const calculate = page.getByRole("button", { name: "Calculer le chargement" });
  await expect(calculate).toBeDisabled();
  await expect(page.locator("#calculation-hint")).toContainText("simulez la connexion");
  await page.getByRole("button", { name: "Simuler la connexion", exact: true }).click();
  await expect(calculate).toBeDisabled();
  await expect(page.locator("#calculation-hint")).toContainText("récupérez les commandes");
  await page.getByRole("button", { name: "Récupérer les commandes", exact: true }).click();
  await expect(calculate).toBeEnabled();
  await expect(page.locator("#calculation-hint")).toContainText("Prêt à calculer");
  await expect(page.getByText("Lot de simulation conservé dans Fabric", { exact: false })).toBeVisible();
  expect(new URL(page.url()).searchParams.get("from")).toBe("portal");
  page.once("dialog", dialog => dialog.dismiss());
  await page.getByRole("button", { name: "Retour au portail" }).click();
  await expect(page.getByText("1 commandes dans votre atelier")).toBeVisible();
  page.once("dialog", dialog => dialog.accept());
  await page.getByRole("button", { name: "Retour au portail" }).click();
  await expect(page).toHaveURL(/\/portal$/);
});
