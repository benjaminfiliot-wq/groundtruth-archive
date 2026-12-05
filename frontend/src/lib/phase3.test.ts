import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cacheSummary, caseOutputs, diffLineKind, expectsAnalysis, prettyOutput } from "./analysis";
import { api, SEARCH_TIMEOUT_MS } from "./api";
import { demoPack, demoPackSummaries, demoProposals, demoRun, demoRuns } from "./demo.fixtures";
import { DEFAULT_GRAFANA_URL, grafanaUrl } from "./links";
import { batchDate, describeCheck } from "./proposals";
import { formatRagas, ragasLabel, ragasScores } from "./ragas";
import { clampK, DEFAULT_K, describeSearchError, MAX_K, normalizeSearchResults } from "./search";
import type { CaseResult } from "./types";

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
  vi.restoreAllMocks();
});

const base: CaseResult = {
  case_id: "doc-reponse-absente",
  task: "support",
  critical: false,
  baseline_rate: 1,
  candidate_rate: 0,
  status: "regressed",
  flaky: false,
  failed_checks: [],
  sample_output: "b",
};

describe("nouvelles routes", () => {
  it("GET /runs/{id}/analysis renvoie les groupes", async () => {
    const analysis = { clusters: [{ cases: ["a"], diff_lines: ["-x"], explanation: "e", suggested_fix: "f" }] };
    fetchMock.mockResolvedValueOnce(jsonResponse(analysis));
    await expect(api.runAnalysis("r 1")).resolves.toEqual(analysis);
    expect(fetchMock.mock.calls[0]?.[0]).toBe("http://127.0.0.1:8100/runs/r%201/analysis");
  });

  it("une analyse en 404 vaut null, une autre erreur remonte", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse({ detail: "Analyse indisponible" }, 404));
    await expect(api.runAnalysis("r1")).resolves.toBeNull();
    fetchMock.mockResolvedValueOnce(jsonResponse({}, 500));
    await expect(api.runAnalysis("r1")).rejects.toMatchObject({ status: 500 });
  });

  it("GET /packs/{id}/proposals est une simple lecture", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse(demoProposals("artisans-btp")));
    const batches = await api.proposals("artisans-btp");
    const [url, init] = fetchMock.mock.calls[0]!;
    expect(url).toBe("http://127.0.0.1:8100/packs/artisans-btp/proposals");
    expect(init?.method).toBeUndefined();
    expect(batches[0]?.cases.length).toBeGreaterThan(0);
  });

  it("GET /search encode q, collection et k, avec un délai long", async () => {
    const timeout = vi.spyOn(AbortSignal, "timeout");
    fetchMock.mockResolvedValueOnce(jsonResponse([{ id: "c1", score: 0.5, text: "vitre" }]));
    const hits = await api.search("vitre cassée & porte", "gt_cases", 5);
    const url = new URL(String(fetchMock.mock.calls[0]?.[0]));
    expect(url.pathname).toBe("/search");
    expect(Object.fromEntries(url.searchParams)).toEqual({ q: "vitre cassée & porte", collection: "gt_cases", k: "5" });
    expect(timeout).toHaveBeenCalledWith(SEARCH_TIMEOUT_MS);
    expect(hits).toEqual([{ id: "c1", score: 0.5, text: "vitre", details: {} }]);
  });

  it("GET /search peut être annulé", async () => {
    fetchMock.mockImplementationOnce(async (_url, init) => {
      if (init?.signal?.aborted) throw new DOMException("annulé", "AbortError");
      return jsonResponse([]);
    });
    const controller = new AbortController();
    controller.abort();
    await expect(api.search("q", "gt_cases", 5, controller.signal)).rejects.toMatchObject({ status: 0 });
  });

  it("construit l'URL des métriques", () => {
    expect(api.metricsUrl()).toBe("http://127.0.0.1:8100/metrics");
  });
});

describe("recherche hybride", () => {
  it("accepte {results: [...]} et un payload imbriqué", () => {
    const hits = normalizeSearchResults({
      results: [{ key: "k1", score: 1.25, payload: { input: "fuite sous l'évier", pack: "artisans-btp" } }],
    });
    expect(hits).toEqual([{ id: "k1", score: 1.25, text: "fuite sous l'évier", details: { pack: "artisans-btp" } }]);
  });

  it("lit la forme réelle de GET /search : note K2, sinon RRF", () => {
    const [reclasse, fusion] = normalizeSearchResults([
      { id: "artisans-btp:urg-fuite-plafond", text: "L'eau coule du plafond", payload: { pack: "artisans-btp" }, rrf_score: 0.0328, rerank_score: 9 },
      { id: "artisans-btp:devis-robinet", text: "Remplacement d'un mitigeur", payload: {}, rrf_score: 0.0161, rerank_score: null },
    ]);
    expect(reclasse).toMatchObject({ id: "artisans-btp:urg-fuite-plafond", score: 9, details: { pack: "artisans-btp", rrf_score: 0.0328 } });
    expect(fusion).toMatchObject({ id: "artisans-btp:devis-robinet", score: 0.0161, text: "Remplacement d'un mitigeur" });
  });

  it("tolère l'absence d'identifiant, de score ou de texte", () => {
    expect(normalizeSearchResults(["passage"])).toEqual([{ id: "résultat 1", score: null, text: "passage", details: {} }]);
    expect(normalizeSearchResults([{ extra: 1 }])).toEqual([{ id: "résultat 1", score: null, text: "", details: { extra: 1 } }]);
    expect(normalizeSearchResults([])).toEqual([]);
  });

  it("refuse une forme inconnue au lieu d'annoncer zéro résultat", () => {
    expect(() => normalizeSearchResults({ hits: [] })).toThrow("non reconnue");
    expect(() => normalizeSearchResults([42])).toThrow("non reconnue");
  });

  it("404 = indisponible, 0 = API injoignable, le reste = erreur", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse({ detail: "Not Found" }, 404));
    const missing = await api.search("q", "gt_cases", 5).catch(describeSearchError);
    expect(missing).toMatchObject({ kind: "unavailable" });
    fetchMock.mockRejectedValueOnce(new TypeError("fetch failed"));
    expect(await api.search("q", "gt_cases", 5).catch(describeSearchError)).toMatchObject({ kind: "unreachable" });
    fetchMock.mockResolvedValueOnce(jsonResponse({}, 503));
    expect(await api.search("q", "gt_cases", 5).catch(describeSearchError)).toMatchObject({ kind: "error" });
  });

  it("borne k", () => {
    expect(clampK(0)).toBe(1);
    expect(clampK(999)).toBe(MAX_K);
    expect(clampK(Number.NaN)).toBe(DEFAULT_K);
  });
});

describe("page campagne", () => {
  it("résume le cache", () => {
    expect(cacheSummary({ hits: 12, misses: 58 })).toMatchObject({ label: "Cache : 12 hits · 58 misses", used: true });
    expect(cacheSummary({ hits: 12, misses: 58 }).title).toContain("17 %");
    expect(cacheSummary({ hits: 0, misses: 0 })).toMatchObject({ label: "Cache non consulté", used: false });
    expect(cacheSummary(undefined).used).toBe(false);
  });

  it("indente le JSON et laisse le texte intact", () => {
    expect(prettyOutput('{"a":1}')).toBe('{\n  "a": 1\n}');
    expect(prettyOutput("{pas du json")).toBe("{pas du json");
    expect(prettyOutput("Bonjour")).toBe("Bonjour");
  });

  it("lit les sorties, avec repli sur sample_output pour les anciennes campagnes", () => {
    expect(caseOutputs(base)).toEqual({ baseline: null, candidate: "b", identical: false });
    expect(caseOutputs({ ...base, baseline_output: "a", candidate_output: "c" })).toEqual({
      baseline: "a",
      candidate: "c",
      identical: false,
    });
    expect(caseOutputs({ ...base, baseline_output: "b", candidate_output: "b" }).identical).toBe(true);
  });

  it("n'attend une analyse que sur WARN ou BLOCK sans analyse", () => {
    expect(expectsAnalysis({ decision: "PASS", analysis: null })).toBe(false);
    expect(expectsAnalysis({ decision: "WARN", analysis: null })).toBe(true);
    expect(expectsAnalysis({ decision: "BLOCK", analysis: { clusters: [] } })).toBe(false);
  });

  it("colore les lignes du diff", () => {
    expect(["+a", "-b", " c"].map(diffLineKind)).toEqual(["added", "removed", "context"]);
  });

  it("les analyses de démo ne citent que des cas régressés de la campagne", () => {
    for (const run of demoRuns()) {
      const verdict = demoRun(run.id)?.verdict;
      if (!verdict) continue;
      const ids = verdict.cases.map((c) => c.case_id);
      expect(new Set(ids).size).toBe(ids.length);
      const regressed = verdict.cases.filter((c) => c.status === "regressed").map((c) => c.case_id);
      for (const cluster of verdict.analysis?.clusters ?? []) {
        for (const id of cluster.cases) expect(regressed).toContain(id);
      }
    }
  });
});

describe("scores Ragas", () => {
  it("aucune entrée quand le cas n'a pas de contrôle ragas_*", () => {
    expect(ragasScores({ ...base, failed_checks: ["judge"] })).toEqual([]);
  });

  it("signale un échec même sans valeur chiffrée (failed_checks suffit)", () => {
    expect(ragasScores({ ...base, failed_checks: ["ragas_faithfulness"] })).toEqual([
      { metric: "ragas_faithfulness", baseline: null, candidate: null, failed: true },
    ]);
  });

  it("lit baseline_scores et candidate_scores, ignore les autres métriques", () => {
    const scores = ragasScores({
      ...base,
      failed_checks: ["ragas_faithfulness"],
      baseline_scores: { ragas_faithfulness: 0.91, judge: 4 },
      candidate_scores: { ragas_faithfulness: 0.2, ragas_context_precision: 0.8 },
    });
    expect(scores).toEqual([
      { metric: "ragas_context_precision", baseline: null, candidate: 0.8, failed: false },
      { metric: "ragas_faithfulness", baseline: 0.91, candidate: 0.2, failed: true },
    ]);
  });

  it("lit aussi `scores`, en nombre ou en {baseline, candidate}", () => {
    const scores = ragasScores({
      ...base,
      scores: { ragas_answer_relevancy: { baseline: 0.7, candidate: 0.6 }, ragas_faithfulness: 1, ragas_x: "n/a" },
    });
    expect(scores.map((s) => [s.metric, s.baseline, s.candidate])).toEqual([
      ["ragas_answer_relevancy", 0.7, 0.6],
      ["ragas_faithfulness", null, 1],
      ["ragas_x", null, null],
    ]);
  });

  it("formate en français", () => {
    expect(formatRagas(0.914)).toBe("0,91");
    expect(formatRagas(null)).toBe("n/a");
    expect(ragasLabel("ragas_faithfulness")).toBe("Fidélité au contexte");
  });
});

describe("propositions", () => {
  it("lit la date d'un lot", () => {
    expect(batchDate("20261203T091200123456Z-abcd1234")).toBe("2026-12-03T09:12:00Z");
    expect(batchDate("lot-manuel")).toBeNull();
    expect(batchDate("20269999T999999Z-x")).toBeNull();
  });

  it("décrit un contrôle avec ses paramètres", () => {
    expect(describeCheck({ type: "json_field_equals", path: "urgent", value: false })).toBe(
      "json_field_equals · path=urgent · value=false",
    );
    expect(describeCheck({ type: "json_valid" })).toBe("json_valid");
  });

  it("les propositions de démo visent des tâches existantes sans doublonner le pack", () => {
    for (const { id } of demoPackSummaries()) {
      const pack = demoPack(id)!;
      for (const batch of demoProposals(id) ?? []) {
        for (const proposed of batch.cases) {
          expect(pack.tasks.map((t) => t.id)).toContain(proposed.task);
          expect((pack.cases ?? []).map((c) => c.id)).not.toContain(proposed.id);
        }
      }
    }
    expect(demoProposals("inconnu")).toBeNull();
  });
});

describe("lien Grafana", () => {
  it("utilise http://localhost:3001 par défaut", () => {
    vi.stubEnv("NEXT_PUBLIC_GRAFANA_URL", "");
    expect(grafanaUrl()).toBe(DEFAULT_GRAFANA_URL);
    expect(DEFAULT_GRAFANA_URL).toBe("http://localhost:3001");
  });

  it("lit NEXT_PUBLIC_GRAFANA_URL et refuse un schéma non http", () => {
    vi.stubEnv("NEXT_PUBLIC_GRAFANA_URL", "http://localhost:3002");
    expect(grafanaUrl()).toBe("http://localhost:3002");
    vi.stubEnv("NEXT_PUBLIC_GRAFANA_URL", "javascript:alert(1)");
    expect(grafanaUrl()).toBe(DEFAULT_GRAFANA_URL);
  });
});
