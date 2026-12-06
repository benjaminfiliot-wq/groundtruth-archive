import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { mkdir, readFile, writeFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import AxeBuilder from "@axe-core/playwright";
import { chromium } from "@playwright/test";

const origin = new URL(process.env.GROUNDTRUTH_DEMO_URL).origin;
const root = new URL("../", import.meta.url);
const snapshot = JSON.parse(await readFile(new URL("src/lib/demo-snapshot.json", root), "utf8"));
const output = new URL(`test-results/jury-proof-${new URL(origin).hostname === "127.0.0.1" ? "local" : "public"}/`, root);
await mkdir(output, { recursive: true });
const findings = { origin, pages: {}, proofs: {}, writes: {}, external: [], errors: [] };
const browser = await chromium.launch();
const comparable = (text) => text.replace(/\r\n/g, "\n");
const snapshotSha256 = createHash("sha256").update(JSON.stringify(snapshot)).digest("hex");
try {
  const context = await browser.newContext({ viewport: { width: 390, height: 844 }, serviceWorkers: "block" });
  await context.route("**/*", (route) => {
    if (new URL(route.request().url()).origin === origin) return route.continue();
    findings.external.push(new URL(route.request().url()).origin);
    return route.abort();
  });
  const page = await context.newPage();
  page.on("pageerror", (error) => findings.errors.push(error.message));
  page.on("console", (message) => {
    if (message.type() === "error") findings.errors.push(message.text());
  });
  for (const [name, path, ready] of [
    ["accueil", "/", "Ouvrir le verdict BLOCK de support-rag"],
    ["demo", "/demo", /Testez un changement/],
    ["banc-demo", "/demo", /Testez un changement/],
    ["architecture", "/architecture", "État et preuves par brique"],
    ["block", `/runs/${snapshot.featured_run_id}`, "Analyse des causes"],
    ["revues", "/reviews", "Les revues se valident sur la machine locale."],
    ["k2", "/k2", "Réglages par rôle"],
    ...snapshot.pack_summaries.map(({ id }) => [`pack-${id}`, `/packs/${id}`, /^Cas \(\d+\)$/]),
  ]) {
    assert.equal((await page.goto(origin + path)).status(), 200);
    await page.locator("main").getByText(ready).first().waitFor();
    if (name === "demo") {
      const main = page.getByRole("main");
      await main.getByRole("radio", { name: "Raccourcir la consigne système" }).focus();
      await page.keyboard.press("ArrowRight");
      assert(await main.getByRole("radio", { name: /Changer de modèle/ }).isChecked());
      await page.keyboard.press("ArrowLeft");
      await main.getByRole("button", { name: "Lancer la campagne" }).focus();
      await page.keyboard.press("Enter");
      const result = main.getByRole("region", { name: /Comprenez le résultat/ });
      await result.getByText("BLOCK", { exact: true }).waitFor();
      await result.getByLabel("Cas à inspecter").focus();
      await page.keyboard.press("End");
      await result.getByText(/réel enregistré/).first().waitFor();
      await result.getByText("Trace · exemple fictif", { exact: true }).press("Enter");
      await result.locator("summary").filter({ hasText: /Référence · cas archive/ }).press("Enter");
      await result.getByText("gen_ai.usage.input_tokens", { exact: true }).first().waitFor();
    }
    if (name === "banc-demo") {
      await page.getByRole("main").getByRole("button", { name: "Banc du détecteur", exact: true }).press("Enter");
      await page.getByText("66,7 %", { exact: true }).waitFor();
    }
    await page.evaluate(() => document.fonts.ready);
    const axe = await new AxeBuilder({ page }).analyze();
    findings.pages[name] = {
      headings: await page.locator("main h1").allTextContents(),
      overflow: await page.evaluate(() => document.documentElement.scrollWidth > innerWidth),
      violations: axe.violations.map(({ id, impact, nodes }) => ({ id, impact, targets: nodes.map(({ target }) => target) })),
    };
    await page.screenshot({ path: fileURLToPath(new URL(`${name}.png`, output)) });
  }
  for (const [path, expected, mime] of [
    ...await Promise.all(["AUDIT.txt", "BENCHMARKS.txt", "N8N.txt"].map(async (name) =>
      [`/demo/${name}`, await readFile(new URL(`public/demo/${name}`, root), "utf8"), /^text\/plain/])),
    ...Object.entries(snapshot.reports).map(([id, text]) => [`/demo/runs/${id}/report.md`, text, /^text\/plain/]),
    ["/robots.txt", await readFile(new URL("public/robots.txt", root), "utf8"), /^text\/plain/],
  ]) {
    const response = await context.request.get(origin + path, { maxRedirects: 0 });
    assert.equal(response.status(), 200, path);
    assert.match(response.headers()["content-type"], mime, path);
    const text = comparable(await response.text());
    findings.proofs[path] = {
      matches: text === comparable(expected),
      sha256: createHash("sha256").update(text).digest("hex"),
      ...(path.endsWith("/report.md") && { snapshotSha256: response.headers()["x-groundtruth-snapshot-sha256"] ?? null }),
      telephoneLike: [...text.matchAll(/(?<!\w)(?:0[1-9]|\+33[ .-]?[1-9])(?:[ .-]?\d{2}){4}\b/g)].length,
    };
  }
  for (const resource of ["runs", "reviews", "benchmarks"]) {
    const response = await context.request.post(`${origin}/api/write/${resource}`, { data: {}, maxRedirects: 0 });
    findings.writes[resource] = response.status();
  }
} finally {
  await browser.close();
  const evidence = JSON.stringify(findings, null, 2);
  await writeFile(new URL("resultats.json", output), evidence + "\n");
  console.log(evidence);
}
assert.deepEqual(findings.external, []);
assert.deepEqual(findings.errors, []);
assert.deepEqual(Object.values(findings.writes), [405, 405, 405]);
assert(Object.values(findings.proofs).every(({ telephoneLike }) => telephoneLike === 0), "Une preuve contient une chaîne au format de numéro de téléphone");
assert(Object.values(findings.proofs).every(({ matches }) => matches), "Une preuve diffère de la version locale");
assert(Object.entries(findings.proofs).filter(([path]) => path.endsWith("/report.md"))
  .every(([, proof]) => proof.snapshotSha256 === snapshotSha256), "L’empreinte de l’instantané servi diffère de la version attendue");
assert(Object.values(findings.pages).every(({ headings, overflow, violations }) => headings.length === 1 && !overflow && violations.length === 0), "Écarts d’accessibilité ou de largeur");
