import { api } from "./api";
import { demoOrchestrationStatus, demoRun, demoRuns } from "./demo";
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

export function orchestrationSnapshot(): OrchestrationData {
  return {
    status: demoOrchestrationStatus(),
    runs: demoRuns().slice(0, 20).map((run) => ({
      ...run,
      failure_reason: demoRun(run.id)?.failure_reason ?? null,
    })),
  };
}
