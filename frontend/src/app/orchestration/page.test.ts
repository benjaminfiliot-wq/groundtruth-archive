import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { OrchestrationView } from "@/components/OrchestrationView";
import { api, loadOrDemo } from "@/lib/api";
import { featuredRunId } from "@/lib/demo";
import { fetchOrchestration, orchestrationSnapshot, orchestrationPoll } from "@/lib/orchestration";
import type { OrchestrationStatus, RunSummary } from "@/lib/types";

const fetchMock = vi.fn<typeof fetch>();
const empty = {
  api: "ok",
  ollama: false,
  queue: { queued: 0, running: 0 },
  last_run: null,
  reviews_pending: 0,
} satisfies OrchestrationStatus;

const failedDetail = {
  id: "campagne-fictive",
  pack: "pack-fictif",
  baseline: "targets/stub-v1.yaml",
  candidate: "targets/stub-v2.yaml",
  created_at: "2026-12-03T02:00:00Z",
  finished_at: "2026-12-03T02:01:05Z",
  trigger: "n8n-nuit",
  status: "error",
} as const;
const failed = { ...failedDetail, decision: null, delta: null } satisfies RunSummary;

const reply = (body: unknown, status = 200) =>
  fetchMock.mockResolvedValueOnce(new Response(JSON.stringify(body), { status }));
const load = () => loadOrDemo(fetchOrchestration, orchestrationSnapshot);
const view = (state: Parameters<typeof OrchestrationView>[0]["state"]) =>
  renderToStaticMarkup(createElement(OrchestrationView, { state }));

beforeEach(() => {
  vi.stubGlobal("fetch", fetchMock);
  vi.stubEnv("NEXT_PUBLIC_GROUNDTRUTH_API", "");
  vi.stubEnv("NEXT_PUBLIC_GROUNDTRUTH_DEMO", undefined);
});

afterEach(() => {
  fetchMock.mockReset();
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

it("affiche l’attente avant le premier relevé", () => {
  const html = view({ phase: "loading" });
  expect(html).toContain('role="status"');
  expect(html).toContain("Chargement…");
  expect(html).toContain("http://localhost:5678");
});

it("affiche l’erreur HTTP en conservant le message de l’API", async () => {
  reply({ detail: "Erreur interne" }, 500);
  reply([]);
  const message = "GET /orchestration/status : HTTP 500";
  await expect(load()).rejects.toThrow(message);
  expect(view({ phase: "error", message })).toContain('role="alert"');
});

it("affiche les campagnes et l’état relevé sans appel à l’API", async () => {
  vi.stubEnv("NEXT_PUBLIC_GROUNDTRUTH_DEMO", "true");
  const result = await load();
  expect(result.demo).toBe(true);
  const html = view({ phase: "ready", ...result });
  expect(html).toContain("État enregistré");
  expect(html).toContain(`/runs/${featuredRunId}`);
  expect(fetchMock).not.toHaveBeenCalled();
  expect(html).not.toContain("Actualisation automatique");
});

it("affiche une file vide, sans rafraîchissement automatique", async () => {
  reply(empty);
  reply([]);
  const result = await load();
  const html = view({ phase: "ready", ...result });
  expect(result.demo).toBe(false);
  expect(html).toContain("Aucune campagne en file ou en cours.");
  expect(html).toContain("Aucune campagne terminée.");
  expect(html).toContain("Aucune campagne récente.");
  expect(orchestrationPoll.while(result.data)).toBe(false);
});

it.each(["queued", "running"] as const)("programme le rafraîchissement à 10 s avec le statut %s", (status) => {
  expect(orchestrationPoll.everyMs).toBe(10_000);
  expect(orchestrationPoll.while({ status: { ...empty, queue: { ...empty.queue, [status]: 1 } }, runs: [] })).toBe(true);
});

it("lit le motif d’échec dans le détail et calcule la durée entre création et fin", async () => {
  reply({ ...empty, last_run: { id: failed.id, decision: null, finished_at: failed.finished_at } });
  reply([failed, { ...failed, id: "campagne-terminee", status: "done", decision: "PASS" }]);
  // Le détail renvoie verdict et failure_reason tandis que la liste renvoie decision et delta.
  reply({ ...failedDetail, verdict: null, failure_reason: "Interruption de la campagne fictive" });
  const result = await load();
  const html = view({ phase: "ready", ...result });
  expect(html).toContain("Interruption de la campagne fictive");
  expect(html).toContain(">Erreur</span>");
  expect(html).toContain("n8n · Campagne nocturne");
  expect(html).toContain("1 min 5 s");
  expect(html).toContain(`href="/runs/${failed.id}"`);
  expect(fetchMock.mock.calls.map(([url]) => url)).toEqual([
    "http://127.0.0.1:8100/orchestration/status",
    "http://127.0.0.1:8100/runs?limit=20",
    `http://127.0.0.1:8100/runs/${failed.id}`,
  ]);
});

it.each(["HTTP 500", "délai dépassé"])("conserve la file active si un détail échoue (%s)", async (failure) => {
  const status = { ...empty, queue: { queued: 0, running: 1 } };
  const running = { ...failed, id: "campagne-en-cours", status: "running", finished_at: null };
  const other = { ...failedDetail, id: "autre-campagne-en-erreur" };
  reply(status);
  reply([running, failed, { ...failed, id: other.id }]);
  if (failure === "HTTP 500") reply({ detail: "Erreur interne" }, 500);
  else fetchMock.mockRejectedValueOnce(new DOMException("Délai dépassé", "TimeoutError"));
  reply({ ...other, verdict: null, failure_reason: "Motif de la seconde campagne" });

  const result = await load();
  expect(result.demo).toBe(false);
  expect(result.data.status).toEqual(status);
  expect(result.data.runs.map(({ id, failure_reason }) => [id, failure_reason])).toEqual([
    [running.id, null],
    [failed.id, null],
    [other.id, "Motif de la seconde campagne"],
  ]);
  expect(orchestrationPoll.while(result.data)).toBe(true);
  const html = view({ phase: "ready", ...result });
  expect(html).toContain("Motif indisponible");
  expect(html).toContain("Actualisation automatique toutes les 10 s.");
});

it("encode les filtres de campagnes et la limite de revue", async () => {
  reply([]);
  reply([]);
  const since = "2026-12-03T02:00:00+01:00";
  await api.runs({ status: ["queued", "running"], since, limit: 5 });
  await api.reviewQueue(3);
  const url = new URL(String(fetchMock.mock.calls[0]?.[0]));
  expect(Object.fromEntries(url.searchParams)).toEqual({ status: "queued,running", since, limit: "5" });
  expect(fetchMock.mock.calls[1]?.[0]).toBe("http://127.0.0.1:8100/reviews/queue?limit=3");
});
