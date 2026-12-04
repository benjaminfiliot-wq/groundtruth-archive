import { expect, test, type Page } from "@playwright/test";

function postJson(page: Page, path: string, data: object) {
  return page.evaluate(async ({ path, data }) => {
    const response = await fetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data),
    });
    return { status: response.status, data: await response.json() };
  }, { path, data });
}

test("Caddy : le navigateur écrit via Next et FastAPI refuse un POST direct sans jeton", async ({ page, context }, testInfo) => {
  const apiUrl = process.env.GROUNDTRUTH_PROD_API_URL;
  if (!apiUrl) throw new Error("Indiquez GROUNDTRUTH_PROD_API_URL pour l’API protégée derrière Caddy.");
  const campaign = {
    pack: "artisans-btp",
    baseline: "targets/stub-v1.yaml",
    candidate: "targets/stub-v1.yaml",
    repeats: 1,
  };
  const apiRuns = new URL("/runs", apiUrl).href;
  const apiPage = await context.newPage();
  await apiPage.goto(new URL("/health", apiUrl).href);
  expect((await postJson(apiPage, "/runs", campaign)).status).toBe(401);

  const [document, reads] = await Promise.all([
    page.goto("/"),
    page.waitForResponse(apiRuns),
  ]);
  expect(document?.headers()["via"]).toContain("Caddy");
  expect(reads.status()).toBe(200);
  const create = await postJson(page, "/api/write/runs", campaign);
  expect(create).toMatchObject({ status: 200, data: { id: expect.any(String) } });
  const runId = String(create.data.id);
  await expect.poll(() => apiPage.evaluate(async (id) => {
    const response = await fetch(`/runs/${id}`);
    return (await response.json()).status;
  }, runId)).toBe("done");

  const review = { run_id: runId, case_id: "urg-vitre-effraction", label: "ok", note: `Revue fictive ${runId}` };
  expect((await postJson(apiPage, "/reviews", review)).status).toBe(401);
  expect((await postJson(page, "/api/write/reviews", review)).status).toBe(200);
  await page.getByRole("link", { name: "Revue humaine" }).click();
  await expect(page.getByText(review.note, { exact: true })).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("revue-enregistree.png") });

  await page.getByRole("link", { name: "Banc du détecteur" }).click();
  await page.getByRole("combobox", { name: "Pack", exact: true }).selectOption(campaign.pack);
  const benchmarkTarget = page.getByRole("combobox", { name: "Cible testée" });
  await benchmarkTarget.selectOption(campaign.baseline);
  await expect(benchmarkTarget).toHaveValue(campaign.baseline);
  const [benchmark] = await Promise.all([
    page.waitForResponse((response) =>
      new URL(response.url()).pathname === "/api/write/benchmarks" && response.request().method() === "POST"),
    page.getByRole("button", { name: "Lancer le banc" }).click(),
  ]);
  expect(benchmark.status()).toBe(200);
  expect(benchmark.request().headers().authorization).toBeUndefined();

  const relayUrl = new URL("/api/write/runs", page.url()).href;
  const [rejected] = await Promise.all([
    apiPage.waitForResponse(relayUrl),
    apiPage.evaluate((url) => fetch(url, { method: "POST", mode: "no-cors", body: "{}" }).then(() => null), relayUrl),
  ]);
  expect(rejected.status()).toBe(403);
});
