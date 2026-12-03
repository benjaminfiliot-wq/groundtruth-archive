import type { CaseResult } from "./types";

/**
 * Scores Ragas (docs/ARCHITECTURE.md §13.3 et §13.5). Le verdict §4.1 garantit seulement
 * `failed_checks` ; les valeurs chiffrées sont lues quand le backend les expose, sous
 * `baseline_scores` / `candidate_scores` ({métrique: nombre}) ou `scores`
 * ({métrique: nombre de la candidate, ou {baseline, candidate}}).
 */

const PREFIX = "ragas_";

const LABELS: Record<string, string> = {
  ragas_faithfulness: "Fidélité au contexte",
  ragas_answer_relevancy: "Pertinence de la réponse",
  ragas_context_precision: "Précision du contexte",
};

export function ragasLabel(metric: string): string {
  return LABELS[metric] ?? metric;
}

export interface RagasScore {
  metric: string;
  baseline: number | null;
  candidate: number | null;
  /** Contrôle en échec côté candidate (`failed_checks`). */
  failed: boolean;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

const num = (value: unknown): number | null => (typeof value === "number" && Number.isFinite(value) ? value : null);

/** Une entrée par métrique ragas_* connue pour ce cas ; liste vide si le cas n'en a pas. */
export function ragasScores(c: CaseResult): RagasScore[] {
  const found = new Map<string, RagasScore>();
  const entry = (metric: string): RagasScore => {
    let score = found.get(metric);
    if (!score) {
      score = { metric, baseline: null, candidate: null, failed: c.failed_checks.includes(metric) };
      found.set(metric, score);
    }
    return score;
  };
  const each = (source: unknown, apply: (score: RagasScore, value: unknown) => void) => {
    if (!isRecord(source)) return;
    for (const [metric, value] of Object.entries(source)) {
      if (metric.startsWith(PREFIX)) apply(entry(metric), value);
    }
  };

  each(c.scores, (score, value) => {
    if (isRecord(value)) {
      score.baseline = num(value.baseline);
      score.candidate = num(value.candidate);
    } else {
      score.candidate = num(value);
    }
  });
  each(c.baseline_scores, (score, value) => (score.baseline = num(value)));
  each(c.candidate_scores, (score, value) => (score.candidate = num(value)));
  for (const metric of c.failed_checks) {
    if (metric.startsWith(PREFIX)) entry(metric);
  }
  return [...found.values()].sort((a, b) => a.metric.localeCompare(b.metric));
}

export function formatRagas(value: number | null): string {
  return value === null ? "n/a" : value.toFixed(2).replace(".", ",");
}
