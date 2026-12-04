import { defineConfig, devices } from "@playwright/test";

const baseURL = process.env.GROUNDTRUTH_PROD_URL;
if (!baseURL) throw new Error("Indiquez GROUNDTRUTH_PROD_URL pour le Caddy de validation.");

export default defineConfig({
  testDir: ".",
  testMatch: process.env.GROUNDTRUTH_PROD_API_URL ? "protected-writes.spec.ts" : "production.spec.ts",
  outputDir: process.env.GROUNDTRUTH_PROD_OUTAGE === "true"
    ? "../test-results/production-outage"
    : process.env.GROUNDTRUTH_PROD_DEMO === "true"
      ? "../test-results/production-demo"
      : "../test-results/production",
  reporter: "list",
  workers: 1,
  use: {
    ...devices["Desktop Chrome"],
    baseURL,
    // L'autorité locale de validation est contrôlée séparément avec curl --cacert.
    ignoreHTTPSErrors: true,
    screenshot: "only-on-failure",
  },
});
