/**
 * Moteur de verdict de Groundtruth, porté depuis `backend/src/groundtruth/engine.py`
 * (fonctions `mcnemar_exact` et `compare`). Le portage est exact : les seuils sont
 * convertis en fractions et les comparaisons se font en entiers BigInt, comme
 * `fractions.Fraction` côté Python. La parité est vérifiée par `verdict-engine.test.ts`
 * sur 48 campagnes générées par le vrai moteur Python (`verdict-engine.parity.json`).
 */

export type RepeatOutcome = "pass" | "fail" | "error";
export type EngineDecision = "PASS" | "WARN" | "BLOCK";
export type EngineCaseStatus = "stable_pass" | "stable_fail" | "regressed" | "fixed" | "error";

export interface EngineThresholds {
  min_case_pass_rate: number;
  max_pass_rate_drop: number;
  alpha: number;
  block_on_critical: boolean;
}

export const DEFAULT_THRESHOLDS: EngineThresholds = {
  min_case_pass_rate: 0.5,
  max_pass_rate_drop: 0.05,
  alpha: 0.05,
  block_on_critical: true,
};

export interface EngineCaseInput {
  case_id: string;
  critical: boolean;
  /** Résultat de chaque répétition côté référence (baseline). */
  baseline: RepeatOutcome[];
  /** Résultat de chaque répétition côté candidate. */
  candidate: RepeatOutcome[];
}

export interface EngineCaseResult {
  case_id: string;
  critical: boolean;
  status: EngineCaseStatus;
  flaky: boolean;
  baseline_rate: number;
  candidate_rate: number;
}

export interface EngineVerdict {
  decision: EngineDecision;
  reasons: string[];
  error_cases: number;
  compared_cases: number;
  baseline_pass_rate: number;
  candidate_pass_rate: number;
  delta: number;
  p_value: number;
  regressed: number;
  fixed: number;
  critical_regressed: number;
  flaky: number;
  cases: EngineCaseResult[];
}

/* ---------- Fractions exactes (équivalent de fractions.Fraction) ---------- */

interface Frac {
  n: bigint;
  d: bigint;
}

/** Fraction(str(x)) : convertit la représentation décimale exacte du nombre. */
function fromDecimal(x: number): Frac {
  const text = String(x);
  if (/e/i.test(text)) throw new Error(`Seuil non pris en charge : ${text}`);
  const [intPart, fracPart = ""] = text.replace("-", "").split(".");
  const sign = text.startsWith("-") ? -1n : 1n;
  return { n: sign * BigInt(intPart + fracPart), d: 10n ** BigInt(fracPart.length) };
}

/** a < b pour deux fractions à dénominateur positif. */
function lt(a: Frac, b: Frac): boolean {
  return a.n * b.d < b.n * a.d;
}

function gte(a: Frac, b: Frac): boolean {
  return !lt(a, b);
}

function toNumber(f: Frac): number {
  return Number(f.n) / Number(f.d);
}

function comb(n: number, k: number): bigint {
  if (k < 0 || k > n) return 0n;
  let result = 1n;
  const kk = Math.min(k, n - k);
  for (let i = 1; i <= kk; i += 1) {
    result = (result * BigInt(n - kk + i)) / BigInt(i);
  }
  return result;
}

/** Test exact de McNemar unilatéral, identique à `mcnemar_exact` du backend. */
export function mcnemarExactFrac(regressed: number, fixed: number): Frac {
  const total = regressed + fixed;
  let sum = 0n;
  for (let k = regressed; k <= total; k += 1) sum += comb(total, k);
  return { n: sum, d: 2n ** BigInt(total) };
}

export function mcnemarExact(regressed: number, fixed: number): number {
  return toNumber(mcnemarExactFrac(regressed, fixed));
}

/* ---------- Comparaison référence contre candidate ---------- */

function rate(outcomes: RepeatOutcome[]): Frac {
  return { n: BigInt(outcomes.filter((o) => o === "pass").length), d: BigInt(outcomes.length) };
}

export function computeVerdict(
  cases: EngineCaseInput[],
  thresholds: EngineThresholds = DEFAULT_THRESHOLDS,
): EngineVerdict {
  const cutoff = fromDecimal(thresholds.min_case_pass_rate);
  let baselinePassed = 0;
  let candidatePassed = 0;
  const results: EngineCaseResult[] = cases.map((c) => {
    const baseRate = rate(c.baseline);
    const candRate = rate(c.candidate);
    const basePass = gte(baseRate, cutoff);
    const candPass = gte(candRate, cutoff);
    const pairError = c.baseline.includes("error") || c.candidate.includes("error");
    if (!pairError) {
      baselinePassed += basePass ? 1 : 0;
      candidatePassed += candPass ? 1 : 0;
    }
    const status: EngineCaseStatus = pairError
      ? "error"
      : basePass && candPass
        ? "stable_pass"
        : !basePass && !candPass
          ? "stable_fail"
          : basePass
            ? "regressed"
            : "fixed";
    const partial = (f: Frac) => f.n > 0n && f.n < f.d;
    return {
      case_id: c.case_id,
      critical: c.critical,
      status,
      flaky: !pairError && (partial(baseRate) || partial(candRate)),
      baseline_rate: toNumber(baseRate),
      candidate_rate: toNumber(candRate),
    };
  });

  const regressions = results.filter((c) => c.status === "regressed");
  const critical = regressions.filter((c) => c.critical);
  const fixed = results.filter((c) => c.status === "fixed").length;
  const p = mcnemarExactFrac(regressions.length, fixed);
  const errorCases = results.filter((c) => c.status === "error").length;
  const compared = results.length - errorCases;
  const denominator = compared || 1;
  const delta: Frac = { n: BigInt(candidatePassed - baselinePassed), d: BigInt(denominator) };

  const reasons: string[] = [];
  if (critical.length && thresholds.block_on_critical) {
    reasons.push(...critical.map((c) => `cas critique régressé : ${c.case_id}`));
  }
  const maxDrop = fromDecimal(thresholds.max_pass_rate_drop);
  if (lt(delta, { n: -maxDrop.n, d: maxDrop.d }) && lt(p, fromDecimal(thresholds.alpha))) {
    reasons.push("baisse significative du taux de réussite");
  }
  let decision: EngineDecision = "PASS";
  if (reasons.length) {
    decision = "BLOCK";
  } else if (regressions.length) {
    decision = "WARN";
    reasons.push(`${regressions.length} cas en régression`);
  }
  if (errorCases) {
    reasons.push(`Campagne incomplète : ${errorCases}/${results.length} cas en erreur`);
    if (!compared) {
      decision = "BLOCK";
      reasons.push("Aucun cas comparable : campagne entièrement en erreur");
    } else if (decision === "PASS") {
      decision = "WARN";
    }
  }

  return {
    decision,
    reasons,
    error_cases: errorCases,
    compared_cases: compared,
    baseline_pass_rate: baselinePassed / denominator,
    candidate_pass_rate: candidatePassed / denominator,
    delta: toNumber(delta),
    p_value: toNumber(p),
    regressed: regressions.length,
    fixed,
    critical_regressed: critical.length,
    flaky: results.filter((c) => c.flaky).length,
    cases: results,
  };
}
