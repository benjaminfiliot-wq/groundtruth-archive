import Link from "next/link";
import { demoModeEnabled } from "@/lib/api";
import { demoExportedAt } from "@/lib/demo";
import { Card, DecisionBadge, EmptyState, formatDate, Gate, PageHeader, Stat, StatusPill } from "@/components/ui";
import { orchestrationPoll, type OrchestrationData } from "@/lib/orchestration";
import type { RunSummary, RunTrigger } from "@/lib/types";
import type { DataState } from "@/lib/use-api-data";

const TRIGGER_LABELS: Record<RunTrigger, string> = {
  manuel: "Manuel",
  "n8n-nuit": "n8n · Campagne nocturne",
  "n8n-relance": "n8n · Relance",
  ci: "Intégration continue",
};

const LINK = "font-medium text-blue-700 underline underline-offset-2 hover:text-blue-900";
const CELL = "px-4 py-3 align-top";
const COLUMNS = ["Campagne", "Déclencheur", "Statut", "Décision", "Durée totale", "Motif d’échec"];

function runHref(id: string) {
  return `/runs/${encodeURIComponent(id)}`;
}

function duration(run: RunSummary) {
  if (run.finished_at === null) return "—";
  const seconds = Math.round((Date.parse(run.finished_at) - Date.parse(run.created_at)) / 1000);
  if (!Number.isFinite(seconds) || seconds < 0) return "—";
  return seconds < 60 ? `${seconds} s` : `${Math.floor(seconds / 60)} min ${seconds % 60} s`;
}

export function OrchestrationView({
  state,
  onRefresh,
}: {
  state: DataState<OrchestrationData>;
  onRefresh?: () => void;
}) {
  const frozen = demoModeEnabled();
  return (
    <div className="space-y-6">
      <PageHeader
        title="Orchestration"
        subtitle={frozen ? `État enregistré le ${formatDate(demoExportedAt)}.` : undefined}
        actions={!frozen &&
          <div className="flex items-center gap-4 text-sm">
            <a href="http://localhost:5678" className={LINK}>Ouvrir n8n</a>
            <button type="button" onClick={onRefresh} disabled={state.phase === "loading"}
              className="rounded-md bg-slate-900 px-4 py-1.5 font-medium text-white hover:bg-slate-700 disabled:opacity-50">
              Rafraîchir
            </button>
          </div>
        }
      />
      <Gate state={state}>
        {({ status, runs }, demo) => (
          <>
            <dl className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
              <Stat label="API" value={status.api === "ok" ? "Disponible" : "Inconnue"} />
              <Stat label="Ollama" value={status.ollama ? "Disponible" : "Indisponible"} />
              <Stat label="En file" value={status.queue.queued} />
              <Stat label="En cours" value={status.queue.running} />
              <Stat label="Revues en attente" value={<Link href="/reviews" className={LINK}>{status.reviews_pending}</Link>} />
            </dl>
            {orchestrationPoll.while({ status, runs }) ? (
              !demo && <p className="text-sm text-slate-600">Actualisation automatique toutes les 10 s.</p>
            ) : <p className="text-sm text-slate-600">Aucune campagne en file ou en cours.</p>}
            <Card className="space-y-2 p-4">
              <h2 className="font-semibold">Dernière campagne terminée</h2>
              {status.last_run ? (
                <p className="flex flex-wrap items-center gap-x-4 gap-y-2 text-sm">
                  <Link href={runHref(status.last_run.id)} className={LINK}>{status.last_run.id}</Link>
                  <DecisionBadge decision={status.last_run.decision} />
                  <time dateTime={status.last_run.finished_at}>{formatDate(status.last_run.finished_at)}</time>
                </p>
              ) : <p className="text-sm text-slate-600">Aucune campagne terminée.</p>}
            </Card>
            <section aria-labelledby="recent-runs">
              <h2 id="recent-runs" className="mb-3 font-semibold">Campagnes récentes</h2>
              {runs.length === 0 ? <EmptyState>Aucune campagne récente.</EmptyState> : (
                <Card className="overflow-x-auto">
                  <table aria-labelledby="recent-runs" className="w-full text-left text-sm">
                    <thead className="border-b border-slate-200 text-xs uppercase text-slate-600">
                      <tr>{COLUMNS.map((column) => <th key={column} scope="col" className={CELL}>{column}</th>)}</tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {runs.map((run) => (
                        <tr key={run.id}>
                          <th scope="row" className={`${CELL} font-normal`}>
                            <Link href={runHref(run.id)} className={LINK}>{run.id}</Link>
                            <span className="block text-xs text-slate-600">{run.pack}</span>
                          </th>
                          <td className={CELL}>{TRIGGER_LABELS[run.trigger]}</td>
                          <td className={CELL}><StatusPill status={run.status} /></td>
                          <td className={CELL}><DecisionBadge decision={run.decision} /></td>
                          <td className={`${CELL} whitespace-nowrap tabular-nums`}>{duration(run)}</td>
                          <td className={CELL}>{run.failure_reason ?? (run.status === "error" ? "Motif indisponible" : "—")}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </Card>
              )}
            </section>
          </>
        )}
      </Gate>
    </div>
  );
}
