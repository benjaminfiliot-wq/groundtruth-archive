import { spawnSync } from "node:child_process";
import { copyFileSync, cpSync, mkdirSync, mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL("../../", import.meta.url));
const workspace = mkdtempSync(join(tmpdir(), "groundtruth-e2e-"));

try {
  cpSync(join(root, "packs", "artisans-btp"), join(workspace, "packs", "artisans-btp"), { recursive: true });
  if (process.env.NEXT_PUBLIC_GROUNDTRUTH_JURY === "true") {
    cpSync(join(root, "packs", "support-rag"), join(workspace, "packs", "support-rag"), { recursive: true });
  }
  mkdirSync(join(workspace, "targets"));
  copyFileSync(join(root, "targets", "stub-v1.yaml"), join(workspace, "targets", "stub-v1.yaml"));

  const result = spawnSync(process.execPath, [
    "node_modules/@playwright/test/cli.js", "test", "--config=e2e/playwright.config.ts",
    ...process.argv.slice(2),
  ], {
    stdio: "inherit",
    env: {
      ...Object.fromEntries(Object.entries(process.env).filter(
        ([key]) => !/^(GROUNDTRUTH_|OTEL_|LANGCHAIN_|LANGSMITH_)/i.test(key),
      )),
      GROUNDTRUTH_E2E_WORKSPACE: workspace,
    },
  });
  if (result.error) throw result.error;
  process.exitCode = result.status ?? 1;
} finally {
  rmSync(workspace, { recursive: true, force: true, maxRetries: 5 });
}
