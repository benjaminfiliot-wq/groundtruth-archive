import assert from "node:assert/strict";
import { execFile, spawn } from "node:child_process";
import { mkdir, readFile } from "node:fs/promises";
import { createServer } from "node:net";
import { setTimeout as delay } from "node:timers/promises";
import { fileURLToPath } from "node:url";
import { promisify } from "node:util";
import { chromium } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";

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
  const context = await browser.newContext({ viewport: { width: 1600, height: 1000 }, serviceWorkers: "block" });
  const page = await context.newPage();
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
    await page.getByText("Démo interactive", { exact: true }).waitFor();
    assert.equal(await page.locator("main [role=alert]").count(), 0, name);
    await page.screenshot({ path: fileURLToPath(new URL(`${name}.jpg`, output)), quality: 76, fullPage });
    console.log(`Vérifié : ${name}`);
  }

  await page.goto(origin);
  await capture("accueil", "Ouvrir le verdict BLOCK de support-rag");
  await page.getByRole("link", { name: "Tester la démo guidée" }).click();
  await page.waitForURL(`${origin}/demo`);
  const main = page.getByRole("main");
  const launch = main.getByRole("button", { name: "Lancer la campagne" });
  const result = main.getByRole("region", { name: /Comprenez le résultat/ });
  async function checkAxe(state) {
    const { violations } = await new AxeBuilder({ page }).analyze();
    assert.deepEqual(violations.map(({ id, nodes }) => ({ id, targets: nodes.map(({ target }) => target) })), [], state);
  }
  async function captureStep(name, anchor) {
    await anchor.evaluate((element) => {
      element.scrollIntoView({ block: "start" });
      window.scrollBy(0, -32);
    });
    await page.screenshot({ path: fileURLToPath(new URL(name + ".png", output)), animations: "disabled" });
    console.log("Vérifié : " + name);
  }
  await main.getByRole("heading", { name: /Testez un changement/ }).waitFor();
  await checkAxe("Playground avant lancement");
  await captureStep("01-assistant-rag", main.getByRole("heading", { level: 1 }));
  await main.getByRole("button", { name: "Question sans réponse dans la documentation" }).click();
  await main.getByText("Abstention", { exact: true }).waitFor();
  await main.getByRole("radio", { name: "Raccourcir la consigne système" }).check();
  await captureStep("02-choix-scenario", main.getByRole("heading", { name: /Choisissez un changement/ }));
  await launch.click();
  await main.getByText("✓ Garde-fou", { exact: true }).waitFor();
  await main.getByRole("list", { name: "Légende des états" }).getByText("Échec stable", { exact: true }).waitFor();
  await captureStep("03-campagne-en-cours", main.getByRole("heading", { name: /Lancez Groundtruth/ }));
  await result.getByText("BLOCK", { exact: true }).waitFor();
  await result.getByRole("heading", { name: "Sans Groundtruth" }).waitFor();
  await result.getByRole("heading", { name: "Avec Groundtruth" }).waitFor();
  await result.getByText(/2 cas critiques en échec/).waitFor();
  await result.getByRole("heading", { name: "En clair" }).waitFor();
  await result.getByText("Cas concernés · archive, hors-ligne.").waitFor();
  await result.getByRole("heading", { name: /Analyse brute de l’agent analyste/ }).waitFor();
  await result.getByText("80 %", { exact: true }).waitFor();
  await result.getByText("70 %", { exact: true }).waitFor();
  await result.getByLabel("Cas à inspecter").selectOption("hors-ligne");
  await result.getByText(/réel enregistré/).first().waitFor();
  await checkAxe("Verdict BLOCK");
  await captureStep("04-verdict-block", result.getByRole("heading", { level: 2 }));
  await capture("demo-guidee", "Comparer les sorties par cas");
  const download = page.waitForEvent("download");
  await result.getByRole("button", { name: "Télécharger le rapport Markdown" }).click();
  const reportFile = await download;
  assert.equal(reportFile.suggestedFilename(), "groundtruth-consigne-raccourcie.md");
  assert.match(await readFile(await reportFile.path(), "utf8"), /Verdict Groundtruth — BLOCK/);
  for (const [name, title] of [
    ["07-trace", "Trace · exemple fictif"],
    ["08-alerte", "Alerte n8n · exemple fictif"],
    ["09-commentaire-pr", "Commentaire de PR · exemple fictif"],
  ]) {
    const summary = result.getByText(title, { exact: true });
    await summary.click();
    if (name === "07-trace") {
      const trace = summary.locator("..");
      await trace.getByText("POST /runs", { exact: true }).waitFor();
      assert.equal(await trace.getByText("chat ifm/k2-horizon:0.9b", { exact: true }).count(), 3);
      await trace.getByText("embeddings qwen3-embedding:0.6b", { exact: true }).waitFor();
      await trace.getByText(/Référence · cas archive/).click();
      await trace.getByText("gen_ai.usage.input_tokens", { exact: true }).first().waitFor();
      await checkAxe("Trace OpenTelemetry fictive");
    }
    await captureStep(name, summary.locator(".."));
    await summary.click();
  }
  await main.getByRole("radio", { name: /Changement neutre/ }).check();
  await launch.click();
  await result.getByText("PASS", { exact: true }).waitFor();
  await captureStep("05-verdict-pass", result.getByRole("heading", { level: 2 }));
  await main.getByText("Injecter une régression", { exact: true }).click();
  await main.getByRole("checkbox", { name: "export · critique", exact: true }).check();
  await launch.click();
  await result.getByText("BLOCK", { exact: true }).waitFor();
  await result.getByText(/exemple · injection/).waitFor();
  await main.getByRole("button", { name: "Banc du détecteur", exact: true }).click();
  await main.getByText("66,7 %", { exact: true }).waitFor();
  await checkAxe("Banc du détecteur");
  await captureStep("06-banc-detecteur", main.getByRole("heading", { name: "Banc du détecteur" }));
  await main.getByRole("slider", { name: /Régressions injectées/ }).focus();
  await page.keyboard.press("Home");
  await main.getByText("Régressions injectées · 0", { exact: true }).waitFor();
  await page.keyboard.press("End");
  await main.getByText("66,7 %", { exact: true }).waitFor();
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
