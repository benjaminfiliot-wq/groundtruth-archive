import { readFile } from "node:fs/promises";
import { expect, test } from "@playwright/test";
import { apiURL as api, frontendURL } from "./endpoints";

test("parcourt la démo artisans-btp avec l’API réelle", async ({ page, request }, testInfo) => {
  const nav = page.getByRole("navigation", { name: "Navigation principale" });
  const runId = await test.step("Ouvrir l’accueil et lancer la campagne via l’API", async () => {
    await page.goto("/");
    await expect(page.getByRole("heading", { name: "Dernières campagnes" })).toBeVisible();
    await expect(page.getByText(/^Aucune campagne pour l'instant/)).toBeVisible();

    const targets = await request.get(`${api}/targets`);
    await expect(targets).toBeOK();
    expect(await targets.json()).toMatchObject([{ file: "targets/stub-v1.yaml", provider: "stub" }]);
    const created = await request.post(`${frontendURL}/api/write/runs`, {
      headers: { Origin: frontendURL },
      data: {
        pack: "artisans-btp",
        baseline: "targets/stub-v1.yaml",
        candidate: "targets/stub-v1.yaml",
        repeats: 3,
      },
    });
    await expect(created).toBeOK();
    const run = await created.json();
    expect(run).toMatchObject({ id: expect.any(String), status: "queued", duplicate: false });
    return String(run.id);
  });

  await test.step("Ouvrir le détail et vérifier le verdict PASS", async () => {
    await page.reload();
    await page.getByRole("link", { name: /stub-v1.*→.*stub-v1/ }).click();
    await expect(page).toHaveURL(new RegExp(`/runs/${runId}$`));
    await expect(page.getByRole("heading", { name: `Campagne ${runId}` })).toBeVisible();

    await expect.poll(async () => {
      const response = await request.get(`${api}/runs/${runId}`);
      await expect(response).toBeOK();
      const run = await response.json();
      expect(run.status, run.failure_reason ?? "État de la campagne").not.toBe("error");
      return run.status;
    }, { message: "La campagne doit atteindre l’état done", timeout: 15_000 }).toBe("done");

    // Le détail lit l’état à l’ouverture. Une recharge capte la fin si la campagne était encore en cours.
    await page.reload();
    await expect(page.getByText("PASS", { exact: true })).toBeVisible();
    await expect(page.getByText("urg-vitre-effraction", { exact: true })).toBeVisible();
  });

  await test.step("Télécharger et lire le rapport Markdown", async () => {
    const report = page.getByRole("link", { name: "Rapport Markdown" });
    const url = `${api}/runs/${runId}/report.md`;
    await expect(report).toHaveAttribute("href", url);
    const [download] = await Promise.all([
      page.waitForEvent("download", { timeout: 10_000 }),
      report.click(),
    ]);
    expect(download.url()).toBe(url);
    expect(download.suggestedFilename()).toBe("report.md");
    const path = testInfo.outputPath("report.md");
    await download.saveAs(path);
    const markdown = await readFile(path, "utf8");
    expect(markdown).toContain("# Verdict Groundtruth — PASS");
    expect(markdown).toContain("urg-vitre-effraction");
  });

  await test.step("Vérifier la file de revue et l’historique vides après PASS", async () => {
    const [queue, history] = await Promise.all([
      page.waitForResponse(`${api}/reviews/queue`),
      page.waitForResponse(`${api}/reviews`),
      nav.getByRole("link", { name: "Revue humaine" }).click(),
    ]);
    expect(queue.status()).toBe(200);
    expect(history.status()).toBe(200);
    await expect(page.getByRole("heading", { name: "Revue humaine" })).toBeVisible();
    await expect(page.getByText(/^Aucun cas à revoir/)).toBeVisible();
    await expect(page.getByText(/^Aucune revue enregistrée/)).toBeVisible();
  });

  await test.step("Retrouver un cas du pack avec un score de recherche", async () => {
    await nav.getByRole("link", { name: "Recherche" }).click();
    await page.getByRole("searchbox", { name: "Requête" }).fill("effraction");
    await page.getByLabel("Collection").fill("gt_cases");
    await page.getByRole("button", { name: "Chercher" }).click();
    await expect(page.getByRole("heading", { name: /résultats? pour « effraction »/ })).toBeVisible();
    const hit = page.getByRole("listitem").filter({ hasText: "urg-vitre-effraction" });
    await expect(hit.getByText(/score \d+[,.]\d+/)).toBeVisible();
  });

  await test.step("Afficher l’état partiel de K2 Horizon quand Ollama est indisponible", async () => {
    const [response] = await Promise.all([
      page.waitForResponse(`${api}/k2`),
      nav.getByRole("link", { name: "K2 Horizon" }).click(),
    ]);
    expect(response.status()).toBe(200);
    await expect(page.getByRole("heading", { name: "K2 Horizon" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "État d'Ollama" })).toBeVisible();
    await expect(page.getByText("indisponible", { exact: true })).toHaveCount(2);
    await expect(page.getByRole("status").filter({ hasText: "État partiel" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Variantes" })).toBeVisible();
  });
});
