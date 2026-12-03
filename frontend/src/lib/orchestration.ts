import { api, ApiError } from "./api";
import { demoReviewQueue, demoRuns } from "./demo";
import type { OrchestrationStatus, RunSummary } from "./types";
import type { PollOptions } from "./use-api-data";

type RecentRun = RunSummary & { failure_reason: string | null };

export interface OrchestrationData {
  status: OrchestrationStatus;
  runs: RecentRun[];
}

export const orchestrationPoll: PollOptions<OrchestrationData> = {
  everyMs: 10_000,
  while: ({ status }) => status.queue.queued > 0 || status.queue.running > 0,
};

async function failureReason(run: RunSummary): Promise<string | null> {
  if (run.status !== "error") return null;
  try {
    return (await api.run(run.id)).failure_reason ?? null;
  } catch {
    // Le détail est facultatif. La liste et l'état de la file restent exploitables.
    return null;
  }
}

export async function fetchOrchestration(): Promise<OrchestrationData> {
  const [status, recent] = await Promise.all([api.orchestrationStatus(), api.runs({ limit: 20 })]);
  // GET /runs omet le motif. Seul le détail d'une campagne en erreur est nécessaire.
  const runs = await Promise.all(recent.map(async (run) => ({
    ...run,
    failure_reason: await failureReason(run),
  })));
  return { status, runs };
}

export function orchestrationFallback(error: unknown): OrchestrationData {
  if (!(error instanceof ApiError) || error.status !== 0) throw error;

  const runs = demoRuns().map((run) => ({ ...run, failure_reason: null }));
  const last = runs.find((run) => run.finished_at !== null);
  return {
    status: {
      api: "ok",
      ollama: false,
      queue: {
        queued: runs.filter((run) => run.status === "queued").length,
        running: runs.filter((run) => run.status === "running").length,
      },
      last_run: last?.finished_at ? { id: last.id, decision: last.decision, finished_at: last.finished_at } : null,
      reviews_pending: demoReviewQueue().length,
    },
    runs,
  };
}
