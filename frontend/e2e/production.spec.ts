import AxeBuilder from "@axe-core/playwright";
import { expect, test, type TestInfo } from "@playwright/test";
import { writeFile } from "node:fs/promises";

const runs = "**/gt-api/runs";
const cspNonce = /script-src 'nonce-([^']+)' 'strict-dynamic'/;
const outage = process.env.GROUNDTRUTH_PROD_OUTAGE === "true";
const demo = process.env.GROUNDTRUTH_PROD_DEMO === "true";

function capture(testInfo: TestInfo, name: string) {
  return testInfo.outputPath(`${name}.png`);
}

test.describe("production normale", () => {
  test.skip(outage || demo, "Requiert la configuration normale.");

  test("montre le chargement puis une liste vide, avec audit axe", async ({ page }, testInfo) => {
    let release!: () => void;
    const pending = new Promise<void>((resolve) => { release = resolve; });
    await page.route(runs, async (route) => {
      await pending;
      await route.fulfill({ json: [] });
    });

    try {
      await page.goto("/");
      await expect(page.getByText("Chargement…", { exact: true })).toBeVisible();
      await page.screenshot({ path: capture(testInfo, "chargement") });
    } finally {
      release();
    }

    await expect(page.getByText(/^Aucune campagne/)).toBeVisible();
    await expect(page.getByText(/Mode démo|Données de démonstration/)).toHaveCount(0);
    await page.screenshot({ path: capture(testInfo, "vide") });
    const axe = await new AxeBuilder({ page }).analyze();
    const report = testInfo.outputPath("axe-accueil.json");
    await writeFile(report, JSON.stringify(axe, null, 2));
    await testInfo.attach("axe-accueil", { path: report, contentType: "application/json" });
    expect(axe.violations).toEqual([]);
  });

  test("affiche une erreur HTTP sans données fictives", async ({ page }, testInfo) => {
    await page.route(runs, (route) => route.fulfill({ status: 500, json: { detail: "Erreur simulée" } }));
    await page.goto("/");
    await expect(page.getByRole("main").getByRole("alert")).toContainText("HTTP 500");
    await expect(page.getByText(/Mode démo|Données de démonstration/)).toHaveCount(0);
    await page.screenshot({ path: capture(testInfo, "erreur-http") });
  });

  test("sert la CSP avec un nonce unique et garde la navigation interactive", async ({ page, request }) => {
    const response = await page.goto("/");
    expect(response?.status()).toBe(200);
    const headers = response!.headers();
    expect(headers).toMatchObject({
      via: expect.stringContaining("Caddy"),
      "x-content-type-options": "nosniff",
      "x-frame-options": "DENY",
      "referrer-policy": "no-referrer",
      "permissions-policy": "camera=(), microphone=(), geolocation=()",
      "strict-transport-security": "max-age=31536000",
    });
    expect(headers["x-powered-by"]).toBeUndefined();
    const csp = headers["content-security-policy"] ?? "";
    expect(csp).toMatch(cspNonce);
    expect(csp).toContain("frame-ancestors 'none'");
    expect(csp).not.toMatch(/unsafe-inline|unsafe-eval/);
    expect(await page.locator("script:not([src])").first().evaluate((script) => (script as HTMLScriptElement).nonce))
      .toBe(csp.match(cspNonce)?.[1]);
    const secondResponse = await request.get("/");
    expect(secondResponse.headers()["content-security-policy"]).not.toBe(csp);
    await expect(await request.get("/gt-api/health")).toBeOK();
    await page.getByRole("link", { name: "Recherche" }).click();
    await expect(page.getByRole("search")).toBeVisible();
    await page.getByRole("searchbox").fill("dossier fictif");
    await expect(page.getByRole("button", { name: "Chercher" })).toBeEnabled();
  });

  test("affiche une erreur réseau quand la requête est interrompue", async ({ page }, testInfo) => {
    await page.route(runs, (route) => route.abort("connectionrefused"));
    await page.goto("/");
    await expect(page.getByRole("main").getByRole("alert")).toContainText("API injoignable");
    await expect(page.getByText(/Mode démo|Données de démonstration/)).toHaveCount(0);
    await page.screenshot({ path: capture(testInfo, "erreur-reseau") });
  });
});

test("affiche la panne réelle de l’amont Caddy", async ({ page, request }, testInfo) => {
  test.skip(!outage, "Arrêtez l’amont de validation, puis définissez GROUNDTRUTH_PROD_OUTAGE=true.");
  expect((await request.get("/gt-api/health")).status()).toBe(502);
  await page.goto("/");
  await expect(page.getByRole("main").getByRole("alert")).toContainText("HTTP 502");
  await expect(page.getByText(/Mode démo|Données de démonstration/)).toHaveCount(0);
  await page.screenshot({ path: capture(testInfo, "panne-api-reelle") });
});

test("signale le mode démo explicitement activé", async ({ page }, testInfo) => {
  test.skip(!demo, "Requiert un build avec NEXT_PUBLIC_GROUNDTRUTH_DEMO=true.");
  await page.route(runs, (route) => route.abort("connectionrefused"));
  await page.goto("/");
  await expect(page.getByText("Mode démo activé")).toBeVisible();
  await expect(page.getByText("Données de démonstration.")).toBeVisible();
  await expect(page.getByRole("table", { name: "Liste des campagnes récentes" })).toBeVisible();
  await page.screenshot({ path: capture(testInfo, "demo-explicite") });
});
