import { readFile } from "node:fs/promises";
import { expect, test } from "@playwright/test";

test.skip(process.env.NEXT_PUBLIC_GROUNDTRUTH_JURY !== "true", "Atelier jury isolé requis");

test("lance un calcul stub et conserve le replay K2", async ({ page }, testInfo) => {
  await page.goto("/");
  const submitted = page.waitForResponse((response) =>
    response.url().endsWith("/api/write/runs") && response.request().method() === "POST");
  await page.getByRole("button", { name: "Lancer support-rag avec stub" }).click();
  const response = await submitted;
  expect(response.ok()).toBe(true);
  const { id, status } = await response.json();
  expect(status).toBe("queued");
  await expect(page).toHaveURL(new RegExp(`/runs/${id}$`));
  await expect(page.getByRole("main").getByText(/^Fournisseur déterministe stub/)).toBeVisible();
  await expect(page.getByText("PASS", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Avant / après (archive)" }).click();
  await expect(page.getByText(/Après \(candidate\)/).first()).toBeVisible();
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
