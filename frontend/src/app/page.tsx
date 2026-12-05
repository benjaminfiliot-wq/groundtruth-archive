"use client";

import Link from "next/link";
import { JuryLaunch } from "@/components/JuryLaunch";
import { api, demoModeEnabled } from "@/lib/api";
import { demoRuns, featuredRunId } from "@/lib/demo";
import { useApiData } from "@/lib/use-api-data";
import { juryModeEnabled } from "@/lib/jury";
import { Card, DecisionBadge, Delta, EmptyState, formatDate, Gate, PageHeader, Stat, StatusPill } from "@/components/ui";
import type { RunSummary } from "@/lib/types";

export default function HomePage() {
  const { state } = useApiData(api.runs, demoRuns);

  return (
    <>
      {juryModeEnabled() && <JuryLaunch />}
      {demoModeEnabled() && (
        <Card className="mb-8 space-y-4 p-6">
          <h1 className="text-2xl font-semibold">Détecter les régressions d’une IA locale</h1>
          <p className="max-w-3xl text-sm text-slate-700">
            Un changement de modèle, de prompt ou de contexte peut casser une réponse qui fonctionnait.
            Groundtruth rejoue les mêmes tests sur les deux versions et indique les cas qui régressent.
          </p>
          <div className="flex flex-wrap items-center gap-4 text-sm">
            <Link href="/demo" className="rounded-md bg-slate-900 px-4 py-2 font-medium text-white hover:bg-slate-700">
              Tester la démo guidée
            </Link>
            <Link href={`/runs/${featuredRunId}`} className="text-blue-800 underline">
              Ouvrir le verdict BLOCK de support-rag
            </Link>
            <a href="/demo/BENCHMARKS.txt" className="text-blue-800 underline">Mesures et protocole (texte)</a>
            <Link href="/architecture" className="text-blue-800 underline">Architecture et preuves</Link>
          </div>
        </Card>
      )}
      <PageHeader
        title="Dernières campagnes"
        heading={demoModeEnabled() ? "h2" : "h1"}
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
