/**
 * Formes JSON du contrat (docs/ARCHITECTURE.md, §2, §4.1, §6, §9, §10 et §13).
 * Ne pas modifier sans mettre à jour le contrat dans le même commit.
 */

export type Decision = "PASS" | "WARN" | "BLOCK";
export type RunStatus = "queued" | "running" | "done" | "error";
export type RunTrigger = "manuel" | "n8n-nuit" | "n8n-relance" | "ci";
export type CaseStatus = "stable_pass" | "stable_fail" | "regressed" | "fixed" | "error";
export type ReviewLabel = "ok" | "ko";

/** GET /health */
export interface Health {
  status: string;
  ollama: boolean;
  /** Modèle K2 des agents, si l'API le donne (sinon LOCAL_MODEL). */
  agent_model?: string;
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
  no_cache?: boolean;
  request_id?: string;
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
  finished_at: string | null;
  trigger: RunTrigger;
  pack: string;
  baseline: string;
  candidate: string;
  status: RunStatus;
  decision: Decision | null;
  delta: number | null;
}

/** GET /orchestration/status */
export interface OrchestrationStatus {
  api: "ok";
  ollama: boolean;
  queue: { queued: number; running: number };
  last_run: { id: string; decision: Decision | null; finished_at: string } | null;
  reviews_pending: number;
}

/** §4.1 : un cas du verdict */
export interface CaseResult {
  case_id: string;
  task: string;
  critical: boolean;
  errors?: Record<"baseline" | "candidate", { repeat: number; reason: string }[]>;
  baseline_rate: number;
  candidate_rate: number;
  status: CaseStatus;
  flaky: boolean;
  failed_checks: string[];
  /** = `candidate_output` (compatibilité). */
  sample_output: string;
  /** null ou absent sur les campagnes antérieures à la phase 2. */
  baseline_output?: string | null;
  candidate_output?: string | null;
  /** §13.5 : scores des contrôles ragas_* quand le backend les expose (voir lib/ragas.ts). */
  scores?: Record<string, unknown> | null;
  baseline_scores?: Record<string, unknown> | null;
  candidate_scores?: Record<string, unknown> | null;
}

/** §10 : cache de campagne (Warmstart). Les deux à zéro = cache non consulté. */
export interface CacheStats {
  hits: number;
  misses: number;
}

/** §9 : un groupe de cas régressés expliqué par l'analyste de causes. */
export interface AnalysisCluster {
  cases: string[];
  diff_lines: string[];
  explanation: string;
  suggested_fix: string;
}

/** GET /runs/{id}/analysis (§9). */
export interface Analysis {
  clusters: AnalysisCluster[];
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
  cache?: CacheStats | null;
  /** null tant que l'analyste de causes n'a pas tourné. */
  analysis?: Analysis | null;
  analysis_summary?: string | null;
}

/** GET /runs/{id} */
export interface RunDetail {
  id: string;
  status: RunStatus;
  created_at: string;
  finished_at: string | null;
  trigger: RunTrigger;
  pack: string;
  baseline: string;
  candidate: string;
  failure_reason?: string | null;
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
export type ReviewReason = "flaky" | "judge_failed" | "similarity_failed" | "regressed" | "judge_review_required";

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

/** GET /packs/{id}/proposals (§9) : un élément par fichier de propositions, en attente de revue humaine. */
export interface ProposalBatch {
  id: string;
  cases: PackCase[];
}

/** Un résultat de GET /search (§13.2), après normalisation (voir lib/search.ts). */
export interface SearchHit {
  id: string;
  score: number | null;
  text: string;
  /** Champs restants renvoyés par l'API, affichés tels quels. */
  details: Record<string, unknown>;
}

/** GET /k2 (§15.3) : inventaire Ollama, débits observés et réglages par rôle. */
export type K2VariantId = "0.9b";
export type K2RoleId = "guardrail" | "judge" | "analyst" | "designer" | "reranker" | "ragas";
export type K2SourceStatus = "ok" | "unavailable";
export type K2Transport = "ollama_chat" | "openai_chat";
export type K2RoleStatus = "provisional" | "validated" | "disabled";

/** Moyenne cumulée depuis le démarrage de l'API ; `mean_tps` vaut null sans échantillon. */
export interface K2PhaseThroughput {
  samples: number;
  mean_tps: number | null;
}

export interface K2Variant {
  id: K2VariantId;
  model: string;
  /** null = inconnu (source Ollama en erreur). */
  installed: boolean | null;
  loaded: boolean | null;
  digest: string | null;
  loaded_num_ctx: number | null;
  reference_write_tps: number;
  throughput: { read: K2PhaseThroughput; write: K2PhaseThroughput };
}

export interface K2RoleSettings {
  variant: K2VariantId;
  transport: K2Transport;
  /** Booléen ou niveau de réflexion (§15.1). */
  think: boolean | "low" | "medium" | "high" | null;
  reasoning_effort: string | null;
  num_ctx: number;
  max_output_tokens: number;
  timeout_s: number;
  status: K2RoleStatus;
  /** Seuil du profil de juge seul. */
  threshold: number | null;
}

export interface K2Status {
  schema_version: 1;
  observed_at: string;
  ollama: { tags: K2SourceStatus; ps: K2SourceStatus };
  variants: K2Variant[];
  /** La réponse réelle expose les six rôles d'assistance ; un rôle manquant est signalé à l'écran. */
  roles: Partial<Record<K2RoleId, K2RoleSettings>>;
}
