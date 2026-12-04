import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api, apiBaseUrl, ApiError, DEFAULT_API_URL, loadOrDemo } from "./api";
import { demoBenchmark, demoBenchmarks, demoReviewQueue, demoReviews, demoRun, demoRuns } from "./demo.fixtures";
import { demoReport, demoRun as capturedRun, demoRuns as capturedRuns, featuredRunId } from "./demo";
import type { RunSummary, Verdict } from "./types";

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

const fetchMock = vi.fn<typeof fetch>();

beforeEach(() => {
  vi.stubGlobal("fetch", fetchMock);
  vi.stubEnv("NEXT_PUBLIC_GROUNDTRUTH_API", "");
});

afterEach(() => {
  fetchMock.mockReset();
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

describe("URL de l'API", () => {
  it("utilise http://127.0.0.1:8100 par défaut", () => {
    expect(apiBaseUrl()).toBe(DEFAULT_API_URL);
    expect(DEFAULT_API_URL).toBe("http://127.0.0.1:8100");
  });

  it("lit NEXT_PUBLIC_GROUNDTRUTH_API et retire la barre finale", () => {
    vi.stubEnv("NEXT_PUBLIC_GROUNDTRUTH_API", "http://api.test:9000/");
    expect(apiBaseUrl()).toBe("http://api.test:9000");
  });
});

describe("client typé", () => {
  it("GET /runs renvoie la liste du contrat", async () => {
    const runs: RunSummary[] = demoRuns();
    fetchMock.mockResolvedValueOnce(jsonResponse(runs));
    await expect(api.runs()).resolves.toEqual(runs);
    expect(fetchMock.mock.calls[0]?.[0]).toBe("http://127.0.0.1:8100/runs");
  });

  it("GET /runs/{id} encode l'identifiant et renvoie le verdict §4.1", async () => {
    const run = demoRun("demo-run-003")!;
    fetchMock.mockResolvedValueOnce(jsonResponse(run));
    const result = await api.run("demo run/3");
    expect(fetchMock.mock.calls[0]?.[0]).toBe("http://127.0.0.1:8100/runs/demo%20run%2F3");
    const v: Verdict = result.verdict!;
    expect(v.decision).toBe("BLOCK");
    expect(v.cases[0]).toHaveProperty("sample_output");
  });

  it("POST /reviews envoie exactement {run_id, case_id, label, note}", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse({ ok: true }));
    await api.postReview({ run_id: "r1", case_id: "c1", label: "ko", note: "sortie fausse" });
    const [url, init] = fetchMock.mock.calls[0]!;
    expect(url).toBe("/api/write/reviews");
    expect(init?.method).toBe("POST");
    expect(JSON.parse(String(init?.body))).toEqual({ run_id: "r1", case_id: "c1", label: "ko", note: "sortie fausse" });
    expect(new Headers(init?.headers).get("Content-Type")).toBe("application/json");
  });

  it("POST /runs envoie le corps du contrat", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse({ id: "r9", status: "queued" }));
    const created = await api.createRun({ pack: "artisans-btp", baseline: "a", candidate: "b", repeats: 3 });
    expect(created).toEqual({ id: "r9", status: "queued" });
    expect(fetchMock.mock.calls[0]?.[0]).toBe("/api/write/runs");
    expect(new Headers(fetchMock.mock.calls[0]?.[1]?.headers).has("Authorization")).toBe(false);
    expect(JSON.parse(String(fetchMock.mock.calls[0]?.[1]?.body))).toEqual({
      pack: "artisans-btp",
      baseline: "a",
      candidate: "b",
      repeats: 3,
    });
  });

  it("GET /reviews/queue et GET /reviews", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse(demoReviewQueue()));
    const queue = await api.reviewQueue();
    expect(fetchMock.mock.calls[0]?.[0]).toBe("http://127.0.0.1:8100/reviews/queue");
    expect(queue[0]).toHaveProperty("candidate_output");
    fetchMock.mockResolvedValueOnce(jsonResponse(demoReviews()));
    await api.reviews();
    expect(fetchMock.mock.calls[1]?.[0]).toBe("http://127.0.0.1:8100/reviews");
  });

  it("GET /benchmarks et GET /benchmarks/{id}", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse(demoBenchmarks()));
    await api.benchmarks();
    expect(fetchMock.mock.calls[0]?.[0]).toBe("http://127.0.0.1:8100/benchmarks");
    fetchMock.mockResolvedValueOnce(jsonResponse(demoBenchmark("demo-bench-001")));
    const detail = await api.benchmark("demo-bench-001");
    expect(fetchMock.mock.calls[1]?.[0]).toBe("http://127.0.0.1:8100/benchmarks/demo-bench-001");
    expect(detail.result?.block).toHaveProperty("precision");
    expect(detail.result?.block_or_warn).toHaveProperty("recall");
  });

  it("POST /benchmarks envoie {pack, target, repeats}", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse({ id: "b1", status: "queued" }));
    const created = await api.createBenchmark({ pack: "artisans-btp", target: "targets/k2-v1-09b.yaml", repeats: 1 });
    expect(created).toEqual({ id: "b1", status: "queued" });
    const [url, init] = fetchMock.mock.calls[0]!;
    expect(url).toBe("/api/write/benchmarks");
    expect(init?.method).toBe("POST");
    expect(JSON.parse(String(init?.body))).toEqual({ pack: "artisans-btp", target: "targets/k2-v1-09b.yaml", repeats: 1 });
  });

  it("construit l'URL du rapport Markdown", () => {
    expect(api.reportUrl("abc")).toBe("http://127.0.0.1:8100/runs/abc/report.md");
  });

  it("lève ApiError(status) sur une réponse HTTP en erreur", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse({ detail: "nope" }, 404));
    await expect(api.pack("inconnu")).rejects.toMatchObject({ name: "ApiError", status: 404 });
  });

  it("lève ApiError(0) quand l'API ne répond pas", async () => {
    fetchMock.mockRejectedValueOnce(new TypeError("fetch failed"));
    await expect(api.health()).rejects.toBeInstanceOf(ApiError);
    fetchMock.mockRejectedValueOnce(new TypeError("fetch failed"));
    await expect(api.health()).rejects.toMatchObject({ status: 0 });
  });
});

describe("chargement des données de démonstration", () => {
  it("renvoie les données de l'API quand elle répond", async () => {
    const result = await loadOrDemo(async () => [1], () => [2]);
    expect(result).toEqual({ data: [1], demo: false });
  });

  it("charge les campagnes enregistrées sans appel réseau", async () => {
    vi.stubEnv("NEXT_PUBLIC_GROUNDTRUTH_DEMO", "true");
    const result = await loadOrDemo(api.runs, capturedRuns);
    expect(result.demo).toBe(true);
    expect(result.data.map((run) => run.decision)).toEqual(expect.arrayContaining(["BLOCK", "PASS"]));
    expect(capturedRun(featuredRunId)).toMatchObject({ pack: "support-rag", verdict: { decision: "BLOCK" } });
    expect(demoReport(featuredRunId)).toContain("Verdict Groundtruth");
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it.each([undefined, "false"])("propage les erreurs avec le mode démo à %s", async (mode) => {
    vi.stubEnv("NEXT_PUBLIC_GROUNDTRUTH_DEMO", mode);
    const fallback = vi.fn(demoRuns);
    fetchMock.mockResolvedValueOnce(jsonResponse({}, 500));
    await expect(loadOrDemo(api.runs, fallback)).rejects.toMatchObject({ status: 500 });
    fetchMock.mockRejectedValueOnce(new TypeError("fetch failed"));
    await expect(loadOrDemo(api.runs, fallback)).rejects.toMatchObject({ status: 0 });
    expect(fallback).not.toHaveBeenCalled();
  });

  it("les données de démo respectent le contrat (decision/delta cohérents)", () => {
    for (const run of demoRuns()) {
      if (run.status === "done") {
        expect(["PASS", "WARN", "BLOCK"]).toContain(run.decision);
        expect(run.delta).not.toBeNull();
      } else {
        expect(run.decision).toBeNull();
      }
    }
  });
});
