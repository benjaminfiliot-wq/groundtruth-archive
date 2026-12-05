import assert from "node:assert/strict";
import { execFile, spawn } from "node:child_process";
import { mkdir, readFile } from "node:fs/promises";
import { createServer } from "node:net";
import { setTimeout as delay } from "node:timers/promises";
import { fileURLToPath } from "node:url";
import { promisify } from "node:util";
import { chromium } from "@playwright/test";

const root = new URL("../", import.meta.url);
const snapshot = JSON.parse(await readFile(new URL("src/lib/demo-snapshot.json", root), "utf8"));
const output = new URL("test-results/demo/", root);
await mkdir(output, { recursive: true });

const hosted = process.env.GROUNDTRUTH_DEMO_URL;
const origin = hosted ? new URL(hosted).origin : await startLocal();
let server;

async function startLocal() {
  const probe = createServer();
  const port = await new Promise((resolve, reject) => {
    probe.once("error", reject);
    probe.listen(0, "127.0.0.1", () => {
      const { port } = probe.address();
      probe.close((error) => error ? reject(error) : resolve(port));
    });
  });
  return `http://127.0.0.1:${port}`;
}

let browser;
try {
  if (!hosted) {
    server = spawn(process.execPath, ["node_modules/next/dist/bin/next", "start", "-H", "127.0.0.1", "-p", new URL(origin).port], {
      cwd: root,
      stdio: "inherit",
      env: { ...process.env, NEXT_PUBLIC_GROUNDTRUTH_DEMO: "true", NEXT_TELEMETRY_DISABLED: "1" },
    });
  }
  for (let attempt = 0; ; attempt++) {
    if (server && server.exitCode !== null) throw new Error("Next.js s’est arrêté avant le test.");
    const response = await fetch(origin, { signal: AbortSignal.timeout(hosted ? 10000 : 1000) }).catch(() => null);
    if (response?.ok) break;
    if (hosted) throw new Error(`La démo hébergée ne répond pas avec succès : ${response?.status ?? "réseau"}.`);
    if (attempt === 39) throw new Error("Next.js ne répond pas.");
    await delay(250);
  }
  browser = await chromium.launch({ headless: true });
  const page = await browser.newPage({ viewport: { width: 1440, height: 980 } });
  page.setDefaultTimeout(8000);
  const external = [];
  const errors = [];
  await page.route("**/*", (route) => {
    if (new URL(route.request().url()).origin === origin) return route.continue();
    external.push(route.request().url());
    return route.abort();
  });
  page.on("pageerror", (error) => errors.push(error.message));
  page.on("console", (message) => {
    if (message.type() === "error") errors.push(`${message.text()} (${message.location().url})`);
  });

  async function capture(name, ready, fullPage = false) {
    await page.locator("main").getByText(ready).first().waitFor();
    await page.getByText("Démo en lecture seule", { exact: true }).waitFor();
    assert.equal(await page.locator("main [role=alert]").count(), 0, name);
    await page.screenshot({ path: fileURLToPath(new URL(`${name}.jpg`, output)), quality: 76, fullPage });
    console.log(`Vérifié : ${name}`);
  }

  await page.goto(origin);
  await capture("accueil", "Ouvrir le verdict BLOCK de support-rag");
  await page.getByRole("link", { name: "Tester la démo guidée" }).click();
  await page.waitForURL(`${origin}/demo`);
  for (const id of ["archive", "hors-ligne"]) {
    const row = page.locator("details").filter({ has: page.getByText(id, { exact: true }) });
    await row.locator("summary").click();
    await row.getByText("Question du pack", { exact: true }).waitFor();
    await row.getByText(/Après \(candidate\)/).waitFor();
  }
  await capture("demo-guidee", "2. Vérifiez le verdict de la campagne");
  await page.goto(origin);
  await page.getByRole("main").getByRole("link", { name: "Architecture et preuves" }).click();
  await page.waitForURL(`${origin}/architecture`);
  const layers = page.locator("section[aria-labelledby=briques] h3");
  await layers.first().waitFor();
  assert.equal(await layers.count(), 13);
  for (const name of ["Juge · K2 Horizon 0.9B", "CI et Terraform"]) {
    await page.getByRole("heading", { name, exact: true }).waitFor();
  }
  await capture("architecture", "État et preuves par brique", true);
  await page.setViewportSize({ width: 390, height: 844 });
  assert(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth),
    "L’architecture tient dans la largeur de l’écran mobile");
  await page.setViewportSize({ width: 1440, height: 980 });
  await page.goto(origin);
  await page.getByRole("link", { name: "Ouvrir le verdict BLOCK de support-rag" }).click();
  await page.waitForURL(`${origin}/runs/${snapshot.featured_run_id}`);
  await capture("campagne-block", "Analyse des causes");
  await page.getByRole("button", { name: "Masquer (archive)" }).click();
  await page.getByRole("button", { name: "Avant / après (archive)" }).click();
  await page.locator("#sortie-archive").scrollIntoViewIfNeeded();
  await capture("comparaison-des-sorties", /Avant \(baseline\).*réussite/);

  for (const run of snapshot.run_details.filter(({ id }) => id !== snapshot.featured_run_id)) {
    await page.goto(`${origin}/runs/${run.id}`);
    await capture(`campagne-${run.verdict.decision.toLowerCase()}`, "Raisons du verdict");
  }
  for (const [path, name, ready] of [
    ["/packs", "packs", snapshot.pack_summaries.find(({ id }) => id === "support-rag").name],
    ["/reviews", "revue", "Les revues se valident sur la machine locale."],
    ["/benchmark", "banc", "Le banc se lance sur la machine locale."],
    ["/search", "recherche", /La recherche hybride utilise l’index/],
    ["/k2", "k2", "État enregistré lors de l’export."],
    ["/orchestration", "orchestration", "Dernière campagne terminée"],
  ]) {
    await page.goto(origin + path);
    await capture(name, ready);
    if (path === "/reviews") assert(await page.getByRole("button", { name: /sortie acceptable/ }).first().isDisabled());
    if (path === "/benchmark") assert(await page.getByRole("button", { name: /Lancer/ }).isDisabled());
  }
  for (const pack of snapshot.pack_summaries) {
    await page.goto(`${origin}/packs/${pack.id}`);
    await capture(`pack-${pack.id}`, pack.name);
    await page.goto(`${origin}/packs/${pack.id}/proposals`);
    await capture(`propositions-${pack.id}`, /Aucune proposition/);
  }
  const report = await page.request.get(`${origin}/demo/runs/${snapshot.featured_run_id}/report.md`);
  assert((await report.text()) === snapshot.reports[snapshot.featured_run_id], "Le rapport BLOCK diffère du texte attendu");
  for (const proof of ["BENCHMARKS.txt", "AUDIT.txt", "N8N.txt"]) {
    const evidence = await page.request.get(`${origin}/demo/${proof}`);
    assert(evidence.ok(), proof);
    assert.match(evidence.headers()["content-type"], /^text\/plain/);
  }
  const write = await page.request.post(`${origin}/api/write/runs`, { data: {} });
  assert.equal(write.status(), 405);
  assert.deepEqual(external, [], "Aucune requête hors du frontend");
  assert.deepEqual(errors, [], "Aucune erreur navigateur");
  if (process.argv.includes("--jury-proof")) {
    const { stdout } = await promisify(execFile)(process.execPath, [fileURLToPath(new URL("e2e/jury-proof.mjs", root))], {
      env: { ...process.env, GROUNDTRUTH_DEMO_URL: origin },
    });
    console.log(stdout);
  }
} finally {
  await browser?.close();
  if (server?.exitCode === null) server.kill();
}
