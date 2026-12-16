import { randomUUID } from "node:crypto";
import { expect, test, type Page } from "@playwright/test";

async function fictitiousLot(page: Page) {
  const demo = await (await page.request.get("/api/orders/demo")).json();
  const batch = randomUUID().slice(0, 8);
  demo.parcels.forEach((p: { id: string }) => { p.id = `${p.id}-${batch}`; });
  return demo;
}

test.beforeEach(async ({ page }) => {
  await page.route("**/api/orders/demo", async route =>
    route.fulfill({ json: await fictitiousLot(page) }));
});

async function openPreparation(page: Page) {
  const preparation = page.locator("details.preparation");
  await expect(preparation).toBeVisible();
  if (await preparation.getAttribute("open") === null) await preparation.locator(":scope > summary").click();
}

async function settings(page: Page) {
  await openPreparation(page);
  const budget = page.locator("details.daily-budget");
  if (await budget.getAttribute("open") === null) await budget.locator(":scope > summary").click();
}

async function openDay(page: Page) {
  await settings(page);
  await page.getByRole("button", { name: "Ouvrir l’enveloppe simulée de la journée" }).click();
  await expect(page.locator("details.daily-budget")).toContainText("Enveloppe ouverte");
}

async function calculate(page: Page) {
  const response = page.waitForResponse(r => r.url().endsWith("/api/plans") && r.request().method() === "POST");
  await page.getByRole("button", { name: "Calculer le chargement" }).click();
  const saved = await response;
  expect(saved.status()).toBe(201);
  return saved.json();
}

async function visibleParcel(page: Page) {
  const hit = await page.locator(".volume-scene").evaluate(svg => {
    const box = svg.getBoundingClientRect();
    for (let y = Math.max(0, box.top) + 10; y < Math.min(innerHeight, box.bottom) - 10; y += 10) {
      for (let x = box.left + 10; x < box.right - 10; x += 10) {
        const element = document.elementFromPoint(x, y);
        const id = element?.closest(".cargo-face")?.getAttribute("data-parcel");
        if (id && svg.contains(element)) return { x, y, id };
      }
    }
    return null;
  });
  if (!hit) throw new Error("No visible parcel face is hit-testable.");
  return hit;
}

test("prepare, approve, load and reload a persistent simulation", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", error => errors.push(error.message));
  await page.goto("/?from=portal");
  await openPreparation(page);
  await page.getByRole("button", { name: "Simuler la connexion", exact: true }).click();
  await page.getByRole("button", { name: "Récupérer les commandes" }).click();
  await expect(page.getByText("56 commandes dans votre atelier")).toBeVisible();
  await settings(page);
  await page.getByLabel("Dépôt simulé").fill(`E2E-${randomUUID().slice(0, 8)}`);
  await openDay(page);
  const plan = await calculate(page);
  expect(new URL(page.url()).searchParams.get("from")).toBe("portal");
  expect(plan.request).not.toHaveProperty("deferral_days");
  expect(plan.request).not.toHaveProperty("extra_budget_cents");
  expect(plan.request.planning_source).toBe("fictitious-calendar");
  expect(plan.result.sla.scenario_ceiling_cents).toBe(1500);
  const slaMetric = page.locator(".metric").filter({ hasText: "Perte potentielle SLA" });
  await expect(slaMetric).toContainText("Non chiffrable");
  await expect(slaMetric).toContainText("Plafond prudent");
  expect(plan.result.metrics.stacked).toBeGreaterThan(0);
  expect(plan.result.metrics.selected).toBeGreaterThan(plan.result.metrics.floor_only_selected);
  await expect(page.locator(".preparation")).not.toHaveAttribute("open");
  await expect(page.getByRole("heading", { name: "Vue 3D • volume et empilage" })).toBeVisible();
  expect([...plan.result.rule_checks, ...plan.execution.rule_checks]
    .every((rule: { status: string }) => rule.status === "passed")).toBe(true);
  await expect(page.getByText("Les quatre contrôles avant départ")).toHaveCount(0);
  await expect(page.getByText("Le même lot, deux objectifs")).toHaveCount(0);
  const unload = page.getByRole("region", { name: "Déchargement dans l’ordre des clients" });
  await expect(unload.getByRole("heading", { name: "Déchargement dans l’ordre des clients" })).toBeVisible();
  await expect(unload.getByRole("button")).toHaveCount(plan.result.metrics.selected);
  const stops = await unload.locator("h4").allTextContents();
  expect(stops).toEqual([...stops].sort((a, b) => Number(a.match(/\d+/)?.[0]) - Number(b.match(/\d+/)?.[0])));
  await unload.getByRole("button").first().click();
  await expect(page.getByTestId("parcel-detail")).toBeVisible();
  await expect(page.getByRole("button", { name: "Approuver la simulation" })).toBeEnabled();
  await page.getByRole("button", { name: "Approuver la simulation" }).click();
  await page.getByRole("button", { name: "Simuler le chargement", exact: true }).click();
  await expect(page.getByText(/1 \/ \d+ chargements confirmés/)).toBeVisible();
  await expect(page.getByRole("button", { name: "Courante", exact: true })).toBeDisabled();
  await expect(page.getByRole("button", { name: "Sensible", exact: true })).toBeDisabled();
  const url = page.url();
  await page.reload();
  await expect(page.getByText(/1 \/ \d+ chargements confirmés/)).toBeVisible();
  expect(page.url()).toBe(url);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  expect(errors).toEqual([]);
});

test("mouse drag, bounded keyboard orbit, level filter and parcel click coexist", async ({ page }) => {
  await page.goto("/");
  await openPreparation(page);
  await page.getByRole("button", { name: "Simuler la connexion", exact: true }).click();
  await page.getByRole("button", { name: "Récupérer les commandes" }).click();
  await calculate(page);
  const scene = page.getByRole("img", { name: /Chargement 3D/ });
  await scene.scrollIntoViewIfNeeded();
  const hit = await visibleParcel(page);
  const initialView = await scene.getAttribute("viewBox");
  await page.mouse.move(hit.x, hit.y);
  await page.mouse.down();
  await page.mouse.move(hit.x + 55, hit.y - 20, { steps: 8 });
  await page.mouse.up();
  await expect(scene).not.toHaveAttribute("viewBox", initialView!);
  await expect(page.getByTestId("parcel-detail")).toHaveCount(0);
  const draggedView = await scene.getAttribute("viewBox");
  await scene.focus();
  await page.keyboard.press("ArrowRight");
  await expect(scene).not.toHaveAttribute("viewBox", draggedView!);
  for (let i = 0; i < 20; i++) await page.keyboard.press("ArrowUp");
  await expect(scene).toHaveAttribute("data-elevation", "65");
  await page.keyboard.press("Escape");
  await expect(scene).toHaveAttribute("viewBox", initialView!);
  await page.getByLabel("Niveau affiché").selectOption("0");
  await expect(scene.locator(".cargo-face:not([data-z='0'])")).toHaveCount(0);
  await page.getByRole("button", { name: "Vue initiale" }).click();
  expect(await scene.locator(".cargo-face:not([data-z='0'])").count()).toBeGreaterThan(0);
  await scene.scrollIntoViewIfNeeded();
  const parcel = await visibleParcel(page);
  await page.mouse.click(parcel.x, parcel.y);
  await expect(page.getByTestId("parcel-detail")).toContainText(parcel.id);
  await expect(page.getByRole("slider")).toHaveCount(0);
  await expect(page.getByText("Et si on utilisait de l’IA ?")).toHaveCount(0);
});

test("touch orbit and cancellation leave page scrolling usable", async ({ page, context }) => {
  test.skip(!test.info().project.use.hasTouch, "Native touch coverage on the mobile project.");
  await page.goto("/");
  await openPreparation(page);
  await page.getByRole("button", { name: "Simuler la connexion", exact: true }).click();
  await page.getByRole("button", { name: "Récupérer les commandes" }).click();
  await calculate(page);
  const scene = page.locator(".volume-scene");
  await scene.scrollIntoViewIfNeeded();
  const hit = await visibleParcel(page);
  const cdp = await context.newCDPSession(page);
  const initialView = await scene.getAttribute("viewBox");
  await cdp.send("Input.dispatchTouchEvent", { type: "touchStart", touchPoints: [{ x: hit.x, y: hit.y }] });
  await cdp.send("Input.dispatchTouchEvent", { type: "touchMove", touchPoints: [{ x: hit.x + 45, y: hit.y + 20 }] });
  await expect(scene).not.toHaveAttribute("viewBox", initialView!);
  await cdp.send("Input.dispatchTouchEvent", { type: "touchCancel", touchPoints: [] });
  await expect(scene).not.toHaveClass(/dragging/);
  await expect(page.getByTestId("parcel-detail")).toHaveCount(0);
  await scene.scrollIntoViewIfNeeded();
  const parcel = await visibleParcel(page);
  await page.touchscreen.tap(parcel.x, parcel.y);
  await expect(page.getByTestId("parcel-detail")).toContainText(parcel.id);
  await page.evaluate(() => scrollTo(0, 0));
  await cdp.send("Input.dispatchTouchEvent", { type: "touchStart", touchPoints: [{ x: 4, y: 450 }] });
  for (let y = 410; y >= 210; y -= 40) {
    await cdp.send("Input.dispatchTouchEvent", { type: "touchMove", touchPoints: [{ x: 4, y }] });
  }
  await cdp.send("Input.dispatchTouchEvent", { type: "touchEnd", touchPoints: [] });
  await expect.poll(() => page.evaluate(() => scrollY)).toBeGreaterThan(0);
  await cdp.detach();
});

test("a constrained robot cannot bypass exceptions", async ({ page }) => {
  await page.goto("/");
  await openPreparation(page);
  await page.getByLabel("Robot préparateur").selectOption("swift");
  await page.getByRole("button", { name: "Simuler la connexion", exact: true }).click();
  await page.getByRole("button", { name: "Récupérer les commandes" }).click();
  await calculate(page);
  await expect(page.getByRole("heading", { name: "Arbitrage nécessaire" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Approuver la simulation" })).toBeDisabled();
});

test("archived 2D results are not presented or executed as 3D", async ({ page }) => {
  const demo = await fictitiousLot(page);
  const proposed = await (await page.request.post("/api/plans", { data: {
    robot_id: "atlas", vehicle_id: "van-demo", mode: "sensitive",
    service_date: demo.service_date, parcels: demo.parcels,
    next_presentation_date: demo.next_presentation_date,
  } })).json();
  const archived = { ...proposed, status: "approved", version: 1 };
  delete archived.result.packing_version;
  delete archived.result.sla;
  delete archived.result.comparison;
  await page.route(`**/api/plans/${archived.id}`, route => route.fulfill({ json: archived }));
  await page.goto(`/?plan=${archived.id}`);
  await expect(page.getByRole("heading", { name: "Ancien plan 2D — recalcul nécessaire" })).toBeVisible();
  await expect(page.getByRole("img", { name: /Chargement 3D/ })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Simuler le chargement", exact: true })).toBeDisabled();
  await page.locator(".sla-panel > summary").click();
  await expect(page.locator(".sla-panel")).toContainText("SLA non calculé sur ce plan archivé");
  await page.getByRole("button", { name: "Récupérer un nouveau lot 3D" }).click();
  await expect(page.getByRole("button", { name: "Calculer le chargement" })).toBeEnabled();
  expect(new URL(page.url()).searchParams.has("plan")).toBe(false);
});

test("same lot seasonal summaries switch the actual saved 3D selection", async ({ page }) => {
  await page.goto("/");
  await openPreparation(page);
  await page.getByRole("button", { name: "Simuler la connexion", exact: true }).click();
  await page.getByRole("button", { name: "Récupérer les commandes" }).click();
  const sensitive = await calculate(page);
  const firstUrl = page.url();
  const toggle = page.getByRole("group", { name: "Période de simulation" });
  await expect(toggle.getByRole("button", { name: "Sensible", exact: true })).toHaveAttribute("aria-pressed", "true");
  const ids = async () => [...new Set(await page.locator(".cargo-face")
    .evaluateAll(elements => elements.map(el => el.getAttribute("data-parcel"))))].sort();
  expect(await ids()).toEqual(sensitive.result.placements.map((p: { id: string }) => p.id).sort());
  const response = page.waitForResponse(r => r.url().endsWith("/api/plans") && r.request().method() === "POST");
  await toggle.getByRole("button", { name: "Courante", exact: true }).click();
  const normal = await (await response).json();
  expect(normal.id).not.toBe(sensitive.id);
  expect(normal.request).toEqual({ ...sensitive.request, mode: "normal" });
  expect(normal.result.comparison).toEqual(sensitive.result.comparison);
  expect(await ids()).toEqual(normal.result.placements.map((p: { id: string }) => p.id).sort());
  expect(await ids()).not.toEqual(sensitive.result.placements.map((p: { id: string }) => p.id).sort());
  await page.reload();
  await expect(toggle.getByRole("button", { name: "Courante", exact: true })).toHaveAttribute("aria-pressed", "true");
  await page.goto(firstUrl);
  await expect(toggle.getByRole("button", { name: "Sensible", exact: true })).toHaveAttribute("aria-pressed", "true");
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
});

test("missing planning or rates never become an arbitrary delay or zero SLA", async ({ page }) => {
  const demo = await fictitiousLot(page);
  demo.parcels = demo.parcels.slice(0, 4);
  demo.parcels.forEach((p: { sla_refund_percent?: number }) => { delete p.sla_refund_percent; });
  demo.next_presentation_date = null;
  await page.route("**/api/orders/demo", route => route.fulfill({ json: demo }));
  await page.goto("/");
  await openPreparation(page);
  await page.getByRole("button", { name: "Simuler la connexion", exact: true }).click();
  await page.getByRole("button", { name: "Récupérer les commandes" }).click();
  await settings(page);
  await page.getByLabel("Dépôt simulé").fill(`E2E-${randomUUID().slice(0, 8)}`);
  const proposed = await calculate(page);
  expect(proposed.request.next_presentation_date).toBeNull();
  expect(proposed.result.sla.potential_loss_cents).toBeNull();
  expect(proposed.result.sla.scenario_ceiling_cents).toBe(2000);
  await expect(page.locator(".blockers")).toContainText("Prochaine presentation inconnue");
  await expect(page.getByRole("button", { name: "Approuver la simulation" })).toBeDisabled();
  await page.getByRole("button", { name: "Configurer l’enveloppe journalière" }).click();
  await expect(page.getByLabel("Plafond partagé de la journée")).toBeVisible();
  await page.locator(".sla-panel > summary").click();
  await expect(page.locator(".sla-panel")).not.toContainText("≤");
  await expect(page.locator(".sla-panel")).toContainText("Non chiffrable");
  await expect(page.locator(".sla-panel")).toContainText("1 taux manquant");
  await expect(page.locator(".sla-panel")).toContainText("réclamation recevable");
  await expect(page.locator(".sla-panel")).toContainText("plafond 100 %");
  await expect(page.getByLabel("Report supposé", { exact: false })).toHaveCount(0);
  await expect(page.locator("input[type=date]")).toHaveCount(0);
  await expect(page.locator("#budget")).toHaveCount(0);
  await page.reload();
  await expect(page.getByRole("button", { name: "Approuver la simulation" })).toBeDisabled();
  await expect(page.locator(".metric").filter({ hasText: "Perte potentielle SLA" }))
    .toContainText("Non chiffrable");
});

test("route tab preserves client order and makes missing Maps access explicit", async ({ page }) => {
  await page.goto("/");
  await openPreparation(page);
  await page.getByRole("button", { name: "Simuler la connexion", exact: true }).click();
  await page.getByRole("button", { name: "Récupérer les commandes" }).click();
  const plan = await calculate(page);
  const selectedStops = [...new Set(plan.result.placements.map((p: { stop: number }) => p.stop))];
  await page.getByRole("button", { name: "Trajet", exact: true }).click();
  const panel = page.getByRole("region", { name: "Simulation du trajet" });
  await expect(panel.getByRole("button", { name: "Tracer le parcours" })).toBeDisabled();
  await expect(panel).toContainText("accès authentifié");
  await expect(panel.locator(".route-stops li")).toHaveCount(selectedStops.length + 2);
  await expect(panel).toContainText("il n’est pas optimisé par ce bouton");
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.getByRole("button", { name: "Chargement", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Vue 3D • volume et empilage" })).toBeVisible();
});

test("live rules preserve double assignment and cumulative budget protection", async ({ page }) => {
  const demo = await fictitiousLot(page);
  const depot = `E2E-${randomUUID().slice(0, 8)}`;
  const payload = {
    depot_id: depot, robot_id: "atlas", vehicle_id: "van-demo", mode: "sensitive",
    service_date: demo.service_date, parcels: demo.parcels.slice(0, 1),
    additional_cost_cents: 4000, next_presentation_date: demo.next_presentation_date,
  };
  const propose = async (data: object) => {
    const response = await page.request.post("/api/plans", { data });
    expect(response.status()).toBe(201);
    return response.json();
  };
  expect((await page.request.post("/api/budgets", { data: {
    depot_id: depot, service_date: demo.service_date, mode: "sensitive",
    reference_cents: 20_000, cap_cents: 5000,
  } })).status()).toBe(201);
  const first = await propose(payload);
  const duplicate = await propose(payload);
  expect((await page.request.post(`/api/plans/${first.id}/approve`, { data: { version: 0 } })).status()).toBe(200);
  await page.goto(`/?plan=${duplicate.id}`);
  const blockers = page.locator(".blockers");
  await expect(blockers).toContainText("Colis deja affectes");
  await expect(blockers).toContainText("Cumul depot/journee depasse");
  await expect(blockers.locator(".budget-ledger")).toContainText("80,00");
  await expect(page.getByRole("button", { name: "Approuver la simulation" })).toBeDisabled();
  await page.getByRole("button", { name: "Nouveau scénario — conserver celui-ci dans son lien" }).click();
  await openPreparation(page);
  await page.getByRole("button", { name: "Nouveau lot distinct" }).click();
  const disjoint = await calculate(page);
  await expect(blockers).not.toContainText("Colis deja affectes");
  await expect(blockers).toContainText("Cumul depot/journee depasse");
  await page.goto(`/?plan=${first.id}`);
  await page.getByRole("button", { name: "Annuler ce plan et libérer ses réservations" }).click();
  await expect(page.getByText("Plan annulé : colis et supplément libérés.")).toBeVisible();
  await page.goto(`/?plan=${disjoint.id}`);
  await expect(blockers).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Approuver la simulation" })).toBeEnabled();
  await page.getByRole("button", { name: "Approuver la simulation" }).click();
  await expect(page.getByRole("button", { name: "Simuler le chargement", exact: true })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
});
