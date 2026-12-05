import { describe, expect, it } from "vitest";
import {
  demoBenchmark,
  demoPackSummaries,
  demoReviewQueue,
  demoRun,
  demoTargets,
  LOCAL_MODEL,
} from "./demo.fixtures";
import type { CaseResult } from "./types";
import {
  decisionStyle,
  deltaTone,
  filterCases,
  formatDelta,
  formatLatency,
  formatPValue,
  formatRate,
  formatOptionalLatency,
  formatOptionalRate,
  isDetected,
  mutationOutcome,
  NO_FILTERS,
  REVIEW_REASON_LABELS,
  sortCases,
  summarizeCounts,
} from "./verdict";

const NBSP = "\u00a0";

const make = (over: Partial<CaseResult>): CaseResult => ({
  case_id: "x",
  task: "t",
  critical: false,
  baseline_rate: 1,
  candidate_rate: 1,
  status: "stable_pass",
  flaky: false,
  failed_checks: [],
  sample_output: "",
  ...over,
});

describe("formatRate / formatDelta", () => {
  it("formate un taux avec virgule française", () => {
    expect(formatRate(0.923)).toBe(`92,3${NBSP}%`);
    expect(formatRate(1, 0)).toBe(`100${NBSP}%`);
  });

  it("signe et unité du delta (contrat : -0.17 = −17 pts)", () => {
    expect(formatDelta(-0.17)).toBe(`−17,0${NBSP}pts`);
    expect(formatDelta(0.05)).toBe(`+5,0${NBSP}pts`);
    expect(formatDelta(0)).toBe(`0,0${NBSP}pts`);
  });

  it("n'affiche pas « −0,0 » pour une variation négligeable", () => {
    expect(formatDelta(-0.0001)).toBe(`0,0${NBSP}pts`);
  });

  it("p-value et latence", () => {
    expect(formatPValue(0.031)).toBe("0,031");
    expect(formatPValue(0.0002)).toBe("< 0,001");
    expect(formatLatency(41.2)).toBe(`41,2${NBSP}s`);
    expect(formatLatency(158)).toBe(`2${NBSP}min 38${NBSP}s`);
  });
});

describe("décision", () => {
  it("associe une couleur et un libellé distincts à PASS / WARN / BLOCK", () => {
    expect(decisionStyle("PASS").badge).toContain("emerald");
    expect(decisionStyle("WARN").badge).toContain("amber");
    expect(decisionStyle("BLOCK").badge).toContain("red");
    expect(decisionStyle("BLOCK").label).toBe("BLOCK");
  });

  it("tonalité du delta", () => {
    expect(deltaTone(-0.17)).toBe("bad");
    expect(deltaTone(0.03)).toBe("good");
    expect(deltaTone(0)).toBe("neutral");
    expect(deltaTone(null)).toBe("neutral");
  });

  it("résume les compteurs du verdict", () => {
    expect(summarizeCounts({ regressed: 4, fixed: 1, critical_regressed: 1, flaky: 0 })).toBe(
      "4 régressés · 1 corrigé · 1 critique régressé · 0 instable",
    );
  });
});

describe("filtres des cas", () => {
  const cases = demoRun("demo-run-003")!.verdict!.cases;

  it("sans filtre, renvoie tous les cas", () => {
    expect(filterCases(cases, NO_FILTERS)).toHaveLength(cases.length);
  });

  it("filtre régressés, flaky, critiques", () => {
    expect(filterCases(cases, { ...NO_FILTERS, regressed: true }).every((c) => c.status === "regressed")).toBe(true);
    expect(filterCases(cases, { ...NO_FILTERS, flaky: true }).every((c) => c.flaky)).toBe(true);
    expect(filterCases(cases, { ...NO_FILTERS, critical: true }).every((c) => c.critical)).toBe(true);
  });

  it("cumule les filtres (ET)", () => {
    const rows = filterCases(cases, { regressed: true, flaky: false, critical: true });
    expect(rows.map((c) => c.case_id).sort()).toEqual(["urg-fuite-plafond", "urg-vitre-effraction"]);
    const unstable = filterCases(cases, { regressed: true, flaky: true, critical: true });
    expect(unstable.map((c) => c.case_id)).toEqual(["urg-fuite-plafond"]);
  });

  it("trie régressés et critiques en premier", () => {
    const sorted = sortCases([
      make({ case_id: "b" }),
      make({ case_id: "a", status: "regressed" }),
      make({ case_id: "c", status: "regressed", critical: true }),
    ]);
    expect(sorted.map((c) => c.case_id)).toEqual(["c", "a", "b"]);
  });
});

describe("revue humaine", () => {
  it("chaque motif du contrat a un libellé", () => {
    for (const reason of ["flaky", "judge_failed", "similarity_failed", "regressed", "judge_review_required"] as const) {
      expect(REVIEW_REASON_LABELS[reason]).toBeTruthy();
    }
  });

  it("la file de démo n'utilise que des motifs du contrat et deux sorties", () => {
    const queue = demoReviewQueue();
    expect(queue.length).toBeGreaterThan(0);
    for (const item of queue) {
      expect(Object.keys(REVIEW_REASON_LABELS)).toContain(item.reason);
      expect(item.baseline_output).not.toBe("");
      expect(item.candidate_output).not.toBe("");
    }
  });
});

describe("banc du détecteur", () => {
  const stub = demoBenchmark("demo-bench-001")!.result!;
  const k2 = demoBenchmark("demo-bench-002")!.result!;

  it("classe l'issue de chaque mutation selon la variante", () => {
    const warnOnRegression = k2.mutations.find((m) => m.id === "oubli-chauffage")!;
    expect(mutationOutcome(warnOnRegression, "block")).toBe("missed");
    expect(mutationOutcome(warnOnRegression, "block_or_warn")).toBe("detected");

    const warnOnNeutral = k2.mutations.find((m) => m.id === "reformulation-neutre")!;
    expect(mutationOutcome(warnOnNeutral, "block")).toBe("correct");
    expect(mutationOutcome(warnOnNeutral, "block_or_warn")).toBe("false_positive");
  });

  it("marque les mutations ignorées sans les compter", () => {
    const skipped = stub.mutations.filter((m) => m.skipped);
    expect(skipped.map((m) => m.id)).toEqual(["k2-sans-json", "k2-contexte-court"]);
    for (const m of skipped) {
      expect(mutationOutcome(m, "block")).toBe("skipped");
      expect(m.decision).toBeNull();
    }
    const counted = stub.block.true_positives + stub.block.false_negatives + stub.block.false_positives + stub.block.true_negatives;
    expect(counted).toBe(stub.mutations.length - skipped.length);
  });

  it("les métriques de démo sont cohérentes avec les mutations (variante large : rappel ≥ strict)", () => {
    expect(k2.block.recall!).toBeLessThan(k2.block_or_warn.recall!);
    expect(k2.block_or_warn.false_positives).toBe(1);
    expect(k2.block.false_positives).toBe(0);
    const detected = k2.mutations.filter((m) => m.label === "regression" && isDetected(m, "block")).length;
    expect(k2.block.true_positives).toBe(detected);
  });

  it("formate les valeurs absentes", () => {
    expect(formatOptionalRate(null)).toBe("n/a");
    expect(formatOptionalRate(1)).toBe(`100,0${NBSP}%`);
    expect(formatOptionalLatency(null)).toBe("n/a");
  });
});

describe("données de démo : packs réels", () => {
  it("reprennent les trois packs du dépôt (35 cas)", () => {
    const summaries = demoPackSummaries();
    expect(summaries.map((p) => p.id)).toEqual(["artisans-btp", "clinique-esthetique", "industrie-logistique"]);
    expect(summaries.reduce((n, p) => n + p.cases, 0)).toBe(35);
  });

  it("proposent les cibles stub-v1 et les deux configurations K2 Horizon locales", () => {
    const targets = demoTargets();
    expect(targets.map((t) => t.name).sort()).toEqual(["k2-v1-09b", "k2-v2-09b", "stub-v1"]);
    expect(targets.find((t) => t.name === "k2-v1-09b")).toMatchObject({ provider: "ollama", model: LOCAL_MODEL });
    expect(LOCAL_MODEL).toBe("ifm/k2-horizon:0.9b");
  });
});
