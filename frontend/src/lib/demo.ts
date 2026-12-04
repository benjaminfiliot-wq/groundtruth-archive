import snapshot from "./demo-snapshot.json";
import type {
  BenchmarkDetail, BenchmarkSummary, K2Status, OrchestrationStatus, PackDetail,
  PackSummary, ProposalBatch, ReviewQueueItem, ReviewRecord, RunDetail, RunSummary, Target,
} from "./types";

export const LOCAL_MODEL = "ifm/k2-horizon:0.9b";
export const featuredRunId = snapshot.featured_run_id;
export const demoExportedAt = snapshot.exported_at;

const runs = snapshot.run_details as RunDetail[];
const packs: Record<string, PackDetail> = snapshot.pack_details as Record<string, PackDetail>;
const proposals: Record<string, ProposalBatch[]> = snapshot.proposals;
const reports: Record<string, string> = snapshot.reports;
const benchmarks: BenchmarkDetail[] = snapshot.benchmark_details;

export const demoRuns = (): RunSummary[] => runs.map(({ verdict, ...run }) => ({
  ...run,
  decision: verdict?.decision ?? null,
  delta: verdict?.delta ?? null,
}));
export const demoRun = (id: string): RunDetail | null => runs.find((run) => run.id === id) ?? null;
export const demoReport = (id: string): string | undefined => Object.hasOwn(reports, id) ? reports[id] : undefined;
export const demoPackSummaries = (): PackSummary[] => snapshot.pack_summaries;
export const demoPack = (id: string): PackDetail | null => Object.hasOwn(packs, id) ? packs[id] ?? null : null;
export const demoProposals = (id: string): ProposalBatch[] | null => Object.hasOwn(proposals, id) ? proposals[id] ?? null : null;
export const demoTargets = (): Target[] => snapshot.targets;
export const demoReviewQueue = (): ReviewQueueItem[] => snapshot.review_queue as ReviewQueueItem[];
export const demoReviews = (): ReviewRecord[] => snapshot.reviews;
export const demoBenchmarks = (): BenchmarkSummary[] => snapshot.benchmarks;
export const demoBenchmark = (id: string): BenchmarkDetail | null => benchmarks.find((row) => row.id === id) ?? null;
export const demoK2Status = (): K2Status => snapshot.k2 as K2Status;
export const demoOrchestrationStatus = (): OrchestrationStatus => snapshot.orchestration as OrchestrationStatus;
