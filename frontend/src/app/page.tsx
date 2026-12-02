"use client";

import Link from "next/link";
import { api } from "@/lib/api";
import { demoRuns } from "@/lib/demo";
import { useApiData } from "@/lib/use-api-data";
import { Card, DecisionBadge, Delta, EmptyState, formatDate, Gate, PageHeader, Stat, StatusPill } from "@/components/ui";
import type { RunSummary } from "@/lib/types";

export default function HomePage() {
  const { state } = useApiData(api.runs, demoRuns);

  return (
    <>
      <PageHeader
        title="Dernières campagnes"
        subtitle="Chaque campagne compare une version de référence (baseline) à une version candidate sur un pack de tests. La décision résume le risque de régression."
      />
      <Gate state={state}>{(runs) => <RunsOverview runs={sortRuns(runs)} />}</Gate>
    </>
  );
}

function sortRuns(runs: RunSummary[]): RunSummary[] {
  return [...runs].sort((a, b) => b.created_at.localeCompare(a.created_at));
}

function RunsOverview({ runs }: { runs: RunSummary[] }) {
  if (runs.length === 0) {
    return <EmptyState>Aucune campagne pour l&apos;instant. Lancez-en une avec le CLI ou l&apos;API (POST /runs).</EmptyState>;
  }
  const count = (d: string) => runs.filter((r) => r.decision === d).length;
  return (
    <>
      <dl className="mb-6 grid grid-cols-2 gap-3 sm:grid-cols-4">
        <Stat label="Campagnes" value={runs.length} />
        <Stat label="PASS" value={count("PASS")} />
        <Stat label="WARN" value={count("WARN")} />
        <Stat label="BLOCK" value={count("BLOCK")} />
      </dl>
      <Card className="overflow-x-auto">
        <table className="w-full min-w-[44rem] text-left text-sm">
          <caption className="sr-only">Liste des campagnes récentes</caption>
          <thead className="border-b border-slate-200 bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
            <tr>
              <th scope="col" className="px-4 py-3 font-medium">Date</th>
              <th scope="col" className="px-4 py-3 font-medium">Pack</th>
              <th scope="col" className="px-4 py-3 font-medium">Baseline → candidate</th>
              <th scope="col" className="px-4 py-3 font-medium">Statut</th>
              <th scope="col" className="px-4 py-3 font-medium">Décision</th>
              <th scope="col" className="px-4 py-3 text-right font-medium">Δ taux de réussite</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {runs.map((run) => (
              <tr key={run.id} className="hover:bg-slate-50">
                <td className="whitespace-nowrap px-4 py-3 text-slate-600">{formatDate(run.created_at)}</td>
                <td className="px-4 py-3 font-medium">{run.pack}</td>
                <td className="px-4 py-3">
                  <Link href={`/runs/${encodeURIComponent(run.id)}`} className="font-mono text-xs text-blue-800 underline-offset-2 hover:underline">
                    {run.baseline} → {run.candidate}
                  </Link>
                </td>
                <td className="px-4 py-3"><StatusPill status={run.status} /></td>
                <td className="px-4 py-3"><DecisionBadge decision={run.decision} /></td>
                <td className="px-4 py-3 text-right"><Delta delta={run.delta} /></td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </>
  );
}
