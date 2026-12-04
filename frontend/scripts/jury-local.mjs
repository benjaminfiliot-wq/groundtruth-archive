import { spawn, spawnSync } from "node:child_process";
import { copyFileSync, cpSync, mkdirSync, mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL("../../", import.meta.url));
const frontend = join(root, "frontend");
const workspace = mkdtempSync(join(tmpdir(), "groundtruth-jury-"));
const api = "http://127.0.0.1:18100";
const origin = "http://127.0.0.1:13000";
const cleanEnv = Object.fromEntries(Object.entries(process.env).filter(([key]) =>
  !/^(?:GROUNDTRUTH_|NEXT_PUBLIC_GROUNDTRUTH_|OTEL_|LANGCHAIN_|LANGSMITH_|OLLAMA_)/i.test(key)));
const env = {
  ...cleanEnv,
  GROUNDTRUTH_DB: join(workspace, "groundtruth.db"),
  GROUNDTRUTH_CORS_ORIGINS: origin,
  GROUNDTRUTH_WRITE_ORIGIN: origin,
  GROUNDTRUTH_AGENTS: "off",
  GROUNDTRUTH_RERANKER: "none",
  OLLAMA_BASE_URL: "http://127.0.0.1:1",
  GROUNDTRUTH_API_INTERNAL_URL: api,
  NEXT_PUBLIC_GROUNDTRUTH_API: api,
  NEXT_PUBLIC_GROUNDTRUTH_JURY: "true",
  NEXT_PUBLIC_GROUNDTRUTH_DEMO: "false",
  NEXT_TELEMETRY_DISABLED: "1",
};

cpSync(join(root, "packs", "support-rag"), join(workspace, "packs", "support-rag"), { recursive: true });
mkdirSync(join(workspace, "targets"));
copyFileSync(join(root, "targets", "stub-v1.yaml"), join(workspace, "targets", "stub-v1.yaml"));

const next = join(frontend, "node_modules", "next", "dist", "bin", "next");
const build = spawnSync(process.execPath, [next, "build"], { cwd: frontend, env, stdio: "inherit" });
if (build.error) throw build.error;
if (build.status !== 0) process.exit(build.status ?? 1);

const processes = [
  spawn("uv", ["run", "--project", join(root, "backend"), "--locked", "uvicorn", "groundtruth.api:app",
    "--host", "127.0.0.1", "--port", "18100"], { cwd: workspace, env, stdio: "inherit" }),
  spawn(process.execPath, [next, "start", "--hostname", "127.0.0.1", "--port", "13000"], {
    cwd: frontend, env, stdio: "inherit",
  }),
];

function stop() {
  for (const child of processes) {
    if (child.exitCode === null) child.kill();
  }
}

for (const child of processes) {
  child.once("exit", (code) => {
    if (code) process.exitCode = code;
    stop();
  });
  child.once("error", (error) => {
    console.error(error.message);
    process.exitCode = 1;
    stop();
  });
}
process.on("SIGINT", stop);
process.on("SIGTERM", stop);
console.log(`Atelier jury : ${origin}\nDonnées de cette session : ${workspace}`);
