import { defineConfig, devices } from "@playwright/test";
import { join } from "node:path";
import { apiURL, frontendURL } from "./endpoints";

const workspace = process.env.GROUNDTRUTH_E2E_WORKSPACE;
if (!workspace) throw new Error("Lancer les tests avec npm run e2e.");

const backend = join(__dirname, "..", "..", "backend");

export default defineConfig({
  testDir: ".",
  testIgnore: ["production.spec.ts", "protected-writes.spec.ts"],
  outputDir: "../test-results",
  workers: 1,
  timeout: 60_000,
  reporter: "list",
  use: {
    ...devices["Desktop Chrome"],
    baseURL: frontendURL,
    screenshot: "only-on-failure",
    trace: "retain-on-failure",
  },
  webServer: [
    {
      command: `uv run --project "${backend}" --locked uvicorn groundtruth.api:app --host 127.0.0.1 --port ${new URL(apiURL).port}`,
      cwd: workspace,
      url: `${apiURL}/health`,
      reuseExistingServer: false,
      env: {
        GROUNDTRUTH_DB: join(workspace, "groundtruth.db"),
        GROUNDTRUTH_CORS_ORIGINS: frontendURL,
        GROUNDTRUTH_AGENTS: "off",
        GROUNDTRUTH_RERANKER: "none",
        OLLAMA_BASE_URL: "http://127.0.0.1:1",
        NO_PROXY: "127.0.0.1,localhost",
      },
    },
    {
      command: `npm run build && node node_modules/next/dist/bin/next start --hostname 127.0.0.1 --port ${new URL(frontendURL).port}`,
      cwd: join(__dirname, ".."),
      url: frontendURL,
      reuseExistingServer: false,
      timeout: 180_000,
      env: {
        NEXT_PUBLIC_GROUNDTRUTH_API: apiURL,
        GROUNDTRUTH_API_INTERNAL_URL: apiURL,
        NEXT_TELEMETRY_DISABLED: "1",
      },
    },
  ],
});
