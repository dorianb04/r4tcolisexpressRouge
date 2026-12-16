import { expect, test } from "@playwright/test";

test("shared password login uses an opaque in-memory session and clears it on logout", async ({ page }) => {
  const session = "r4t_demo_browser_fixture_session";
  await page.route("**/api/config", async route => {
    const response = await route.fetch();
    await route.fulfill({ json: { ...await response.json(), auth_mode: "password" } });
  });
  await page.route("**/api/identity/login", async route => {
    expect(route.request().postDataJSON()).toEqual({
      username: "atelier", password: "browser-fixture-only-password",
    });
    await route.fulfill({ json: { access_token: session, token_type: "Bearer", expires_in: 900 } });
  });
  await page.route("**/api/catalog", async route => {
    expect(route.request().headers().authorization).toBe(`Bearer ${session}`);
    await route.fulfill({ response: await route.fetch() });
  });
  await page.route("**/api/identity/logout", async route => {
    expect(route.request().headers().authorization).toBe(`Bearer ${session}`);
    await route.fulfill({ json: { status: "signed_out" } });
  });
  await page.goto("/");
  await expect(page.getByRole("button", { name: "Se connecter avec Microsoft" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Simuler la connexion", exact: true })).toHaveCount(0);
  await page.getByLabel("Identifiant", { exact: true }).fill("atelier");
  await page.getByLabel("Mot de passe", { exact: true }).fill("browser-fixture-only-password");
  await page.getByRole("button", { name: "Se connecter", exact: true }).click();
  await expect(page.getByRole("button", { name: "Simuler la connexion", exact: true })).toBeVisible();
  expect(await page.evaluate(token =>
    [...Object.values(localStorage), ...Object.values(sessionStorage)].includes(token), session)).toBe(false);
  expect(page.url()).not.toContain(session);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.getByRole("button", { name: "Se déconnecter", exact: true }).click();
  await expect(page.getByLabel("Mot de passe", { exact: true })).toHaveValue("");
  await expect(page.getByRole("button", { name: "Simuler la connexion", exact: true })).toHaveCount(0);
  await page.reload();
  await expect(page.getByLabel("Identifiant", { exact: true })).toBeVisible();
});
