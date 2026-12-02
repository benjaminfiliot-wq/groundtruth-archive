/**
 * Formes JSON du contrat (docs/ARCHITECTURE.md, §2, §4.1 et §6).
 * Ne pas modifier sans mettre à jour le contrat dans le même commit.
 */

export type Decision = "PASS" | "WARN" | "BLOCK";
export type RunStatus = "queued" | "running" | "done" | "error";
export type CaseStatus = "stable_pass" | "stable_fail" | "regressed" | "fixed";
export type ReviewLabel = "ok" | "ko";

/** GET /health */
export interface Health {
  status: string;
  ollama: boolean;
}

/** GET /packs */
export interface PackSummary {
  id: string;
  name: string;
  language: string;
  tasks: number;
  cases: number;
}

export interface Check {
  type: string;
  [param: string]: unknown;
}

export interface PackTask {
  id: string;
  system?: string;
  description?: string;
  output?: "json" | "text";
  checks?: Check[];
}

export interface PackThresholds {
  min_case_pass_rate: number;
  max_pass_rate_drop: number;
  alpha: number;
  block_on_critical: boolean;
  judge_min_score: number;
}

export interface PackCase {
  id: string;
  task: string;
  input: string;
  critical?: boolean;
  reference?: string;
  tags?: string[];
  checks?: Check[];
}

/**
 * GET /packs/{id} : « pack complet » = pack.yaml (§2) ; les cas sont attendus
 * dans `cases` (liste fusionnée de cases/*.yaml). Tout champ absent est toléré.
 */
export interface PackDetail {
  id: string;
  name: string;
  language: string;
  description?: string;
  tasks: PackTask[];
  thresholds?: PackThresholds;
  pii_patterns?: string[];
  cases?: PackCase[];
}

/** GET /targets */
export interface Target {
  file: string;
  name: string;
  provider: string;
  model: string;
}

/** POST /runs (corps) */
export interface RunRequest {
  pack: string;
  baseline: string;
  candidate: string;
  repeats: number;
}

/** POST /runs (réponse) */
export interface RunCreated {
  id: string;
  status: RunStatus;
}

/** GET /runs */
export interface RunSummary {
  id: string;
  created_at: string;
  pack: string;
  baseline: string;
  candidate: string;
  status: RunStatus;
  decision: Decision | null;
  delta: number | null;
}

/** §4.1 : un cas du verdict */
export interface CaseResult {
  case_id: string;
  task: string;
  critical: boolean;
  baseline_rate: number;
  candidate_rate: number;
  status: CaseStatus;
  flaky: boolean;
  failed_checks: string[];
  sample_output: string;
}

/** §4.1 : verdict (identique dans le CLI, l'API et le frontend) */
export interface Verdict {
  decision: Decision;
  reasons: string[];
  baseline_pass_rate: number;
  candidate_pass_rate: number;
  delta: number;
  p_value: number;
  regressed: number;
  fixed: number;
  critical_regressed: number;
  flaky: number;
  baseline_latency_s: number;
  candidate_latency_s: number;
  cases: CaseResult[];
}

/** GET /runs/{id} */
export interface RunDetail {
  id: string;
  status: RunStatus;
  created_at: string;
  finished_at: string | null;
  pack: string;
  baseline: string;
  candidate: string;
  verdict: Verdict | null;
}

/** POST /reviews (corps) */
export interface ReviewInput {
  run_id: string;
  case_id: string;
  label: ReviewLabel;
  note: string;
}

/** GET /reviews/queue : cas à revoir (sans ceux déjà notés). */
export type ReviewReason = "flaky" | "judge_failed" | "similarity_failed" | "regressed";

export interface ReviewQueueItem {
  run_id: string;
  case_id: string;
  task: string;
  reason: ReviewReason;
  baseline_output: string;
  candidate_output: string;
}

/** GET /reviews */
export interface ReviewRecord {
  run_id: string;
  case_id: string;
  label: ReviewLabel;
  note: string;
  created_at: string;
}

/** Banc du détecteur (§4.2 et §6). */
export interface BenchmarkMetrics {
  precision: number | null;
  recall: number | null;
  false_positives: number;
  true_positives: number;
  false_negatives: number;
  true_negatives: number;
}

export interface BenchmarkMutation {
  id: string;
  label: "regression" | "neutral";
  /** null quand la mutation est ignorée. */
  decision: Decision | null;
  detected: boolean;
  skipped: boolean;
  skip_reason: string | null;
  detection_time_s: number | null;
  regressed_cases: string[];
}

/** Sortie JSON du banc (§4.2). */
export interface BenchmarkResult {
  pack: string;
  target: string;
  created_at: string;
  block: BenchmarkMetrics;
  block_or_warn: BenchmarkMetrics;
  mean_detection_time_s: number | null;
  mutations: BenchmarkMutation[];
}

/** POST /benchmarks (corps) */
export interface BenchmarkRequest {
  pack: string;
  target: string;
  repeats: number;
}

/** GET /benchmarks */
export interface BenchmarkSummary {
  id: string;
  created_at: string;
  pack: string;
  target: string;
  status: RunStatus;
  block: Pick<BenchmarkMetrics, "precision" | "recall" | "false_positives"> | null;
}

/** GET /benchmarks/{id} */
export interface BenchmarkDetail {
  id: string;
  status: RunStatus;
  created_at: string;
  finished_at: string | null;
  pack: string;
  target: string;
  result: BenchmarkResult | null;
}
