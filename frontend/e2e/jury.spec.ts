import AxeBuilder from "@axe-core/playwright";
import { readFile } from "node:fs/promises";
import { expect, test } from "@playwright/test";
import { apiURL, frontendURL } from "./endpoints";

test.skip(process.env.NEXT_PUBLIC_GROUNDTRUTH_JURY !== "true", "Atelier jury isolé requis");

test("lance un calcul stub et conserve le replay K2", async ({ page }, testInfo) => {
  await page.goto("/");
  expect(await (await page.request.get(`${apiURL}/health`)).json()).toMatchObject({ status: "ok", ollama: false });
  const json = { origin: frontendURL, "content-type": "application/json" };
  expect((await page.request.post("/api/write/reviews", { headers: json, data: {} })).status()).toBe(405);
  expect((await page.request.post("/api/write/benchmarks", { headers: json, data: {} })).status()).toBe(405);
  expect((await page.request.post("/api/write/runs", { data: {} })).status()).toBe(403);
  expect((await page.request.post("/api/write/runs", { headers: json, data: {} })).status()).toBe(400);
  const submitted = page.waitForResponse((response) =>
    response.url().endsWith("/api/write/runs") && response.request().method() === "POST");
  await page.getByRole("button", { name: "Lancer support-rag avec stub" }).press("Enter");
  const response = await submitted;
  expect(response.ok()).toBe(true);
  const { id, status } = await response.json();
  expect(status).toBe("queued");
  await expect(page).toHaveURL(new RegExp(`/runs/${id}$`));
  await expect(page.getByRole("main").getByText(/^Fournisseur déterministe stub/)).toBeVisible();
  await expect(page.getByText("PASS", { exact: true })).toBeVisible();
  expect(await (await page.request.get(`${apiURL}/runs/${id}`)).json()).toMatchObject({
    status: "done", pack: "support-rag", baseline: "targets/stub-v1.yaml", candidate: "targets/stub-v1.yaml",
    verdict: { decision: "PASS", baseline_pass_rate: 1, candidate_pass_rate: 1 },
  });
  await page.getByRole("button", { name: "Avant / après (archive)" }).click();
  await expect(page.getByText(/Après \(candidate\)/).first()).toBeVisible();
  expect((await new AxeBuilder({ page }).analyze()).violations.map(({ id }) => id)).toEqual([]);
  await page.screenshot({ path: testInfo.outputPath("campagne-stub.png"), fullPage: true });
  const [download] = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("link", { name: "Rapport Markdown" }).click(),
  ]);
  const report = testInfo.outputPath("rapport-stub.md");
  await download.saveAs(report);
  expect(await readFile(report, "utf8")).toContain("Verdict Groundtruth — PASS");
  await page.goto("/demo");
  await expect(page.getByText(/K2 Horizon 0.9B a répondu/)).toBeVisible();
  await page.locator("summary").filter({ hasText: "archive" }).click();
  await expect(page.getByText(/Après \(candidate\)/).first()).toBeVisible();
});
