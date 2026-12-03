import type { CacheStats, CaseResult, Verdict } from "./types";

/** Calculs d'affichage de la page d'une campagne (§4.1, §9, §10). Testés dans analysis.test.ts. */

export interface CacheSummary {
  label: string;
  title: string;
  /** false : cache non consulté (fournisseur stub, --no-cache ou ancienne campagne). */
  used: boolean;
}

export function cacheSummary(cache: CacheStats | null | undefined): CacheSummary {
  const hits = cache?.hits ?? 0;
  const misses = cache?.misses ?? 0;
  const total = hits + misses;
  if (total === 0) {
    return {
      label: "Cache non consulté",
      title: "Fournisseur stub, recalcul forcé ou campagne antérieure au cache Warmstart.",
      used: false,
    };
  }
  const share = Math.round((hits / total) * 100);
  return {
    label: `Cache : ${hits} hits · ${misses} misses`,
    title: `Cache Warmstart : ${hits} sorties réutilisées sur ${total} (${share} %), ${misses} générées.`,
    used: true,
  };
}

/** Indente une sortie JSON pour la comparer ; laisse tout autre texte intact. */
export function prettyOutput(output: string): string {
  const text = output.trim();
  if (!text.startsWith("{") && !text.startsWith("[")) return output;
  try {
    return JSON.stringify(JSON.parse(text), null, 2);
  } catch {
    return output;
  }
}

export interface CaseOutputs {
  /** null quand la campagne ne l'a pas enregistrée. */
  baseline: string | null;
  candidate: string;
  identical: boolean;
}

export function caseOutputs(c: CaseResult): CaseOutputs {
  const baseline = c.baseline_output ?? null;
  const candidate = c.candidate_output ?? c.sample_output;
  return { baseline, candidate, identical: baseline !== null && baseline === candidate };
}

export type DiffLineKind = "added" | "removed" | "context";

export function diffLineKind(line: string): DiffLineKind {
  if (line.startsWith("+")) return "added";
  if (line.startsWith("-")) return "removed";
  return "context";
}

/** L'analyste ne tourne qu'après un WARN ou un BLOCK (§9) : on ne l'attend pas sur un PASS. */
export function expectsAnalysis(v: Pick<Verdict, "decision" | "analysis">): boolean {
  return !v.analysis && v.decision !== "PASS";
}
