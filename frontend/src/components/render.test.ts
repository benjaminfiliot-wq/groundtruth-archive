import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { demoProposals, demoRun } from "@/lib/demo.fixtures";
import { describeSearchError } from "@/lib/search";
import { ProposalList } from "./ProposalList";
import { AnalysisBlock } from "./run/AnalysisBlock";
import { CacheBadge } from "./run/CacheBadge";
import { CaseDetail } from "./run/CaseDetail";
import { SearchOutcome } from "./search/SearchOutcome";

const verdict = demoRun("demo-run-003")!.verdict!;
const html = (element: Parameters<typeof renderToStaticMarkup>[0]) => renderToStaticMarkup(element);

describe("rendu de la page campagne", () => {
  it("affiche les sorties baseline et candidate côte à côte", () => {
    const out = html(createElement(CaseDetail, { c: verdict.cases[0]! }));
    expect(out).toContain("Avant (baseline)");
    expect(out).toContain("Après (candidate)");
    expect(out).toContain("&quot;urgent&quot;: true");
    expect(out).toContain("&quot;urgent&quot;: false");
    expect(out).not.toContain("Scores Ragas");
  });

  it("affiche les scores Ragas quand ils existent", () => {
    const c = { ...verdict.cases[0]!, failed_checks: ["ragas_faithfulness"], candidate_scores: { ragas_faithfulness: 0.42 } };
    const out = html(createElement(CaseDetail, { c }));
    expect(out).toContain("Scores Ragas");
    expect(out).toContain("0,42");
    expect(out).toContain("en échec");
  });

  it("échappe les sorties du système testé", () => {
    const c = { ...verdict.cases[0]!, candidate_output: "<img src=x onerror=alert(1)>" };
    expect(html(createElement(CaseDetail, { c }))).not.toContain("<img");
  });

  it("affiche le bloc analyse : cas, diff, explication, correctif", () => {
    const out = html(createElement(AnalysisBlock, { runId: "demo-run-003", verdict, demo: true }));
    const cluster = verdict.analysis!.clusters[0]!;
    expect(out).toContain('href="#cas-urg-vitre-effraction"');
    expect(out).toContain("Lignes du diff");
    expect(out).toContain("Correctif proposé");
    expect(out).toContain(cluster.suggested_fix.replace(/'/g, "&#x27;"));
  });

  it("badge du cache", () => {
    expect(html(createElement(CacheBadge, { cache: verdict.cache }))).toContain("Cache : 36 hits · 36 misses");
  });
});

describe("rendu des propositions", () => {
  it("mentionne « revue humaine requise » et n'offre aucune action", () => {
    for (const batches of [demoProposals("artisans-btp")!, []]) {
      const out = html(createElement(ProposalList, { packId: "artisans-btp", batches }));
      expect(out).toContain("Revue humaine requise");
      expect(out).not.toMatch(/<(button|form|input)/);
    }
  });
});

describe("rendu de la recherche", () => {
  it("état indisponible quand GET /search répond 404", () => {
    const failure = describeSearchError(Object.assign(new Error("HTTP 404"), { status: 404 }));
    const out = html(createElement(SearchOutcome, { state: { phase: "failed", failure } }));
    expect(out).toContain("Recherche hybride indisponible");
  });

  it("liste les résultats avec leur score", () => {
    const state = { phase: "done", query: "vitre", collection: "gt_cases", hits: [{ id: "c1", score: 0.5, text: "vitre cassée", details: {} }] } as const;
    const out = html(createElement(SearchOutcome, { state: { ...state, hits: [...state.hits] } }));
    expect(out).toContain("score 0,500");
    expect(out).toContain("vitre cassée");
  });
});
