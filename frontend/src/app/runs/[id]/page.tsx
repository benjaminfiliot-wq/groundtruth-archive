"use client";

import Link from "next/link";
import { use, useCallback, useMemo, useState } from "react";
import { api, ApiError } from "@/lib/api";
import { demoRun } from "@/lib/demo";
import { useApiData } from "@/lib/use-api-data";
import { Card, DecisionBadge, Delta, EmptyState, formatDate, Gate, PageHeader, Stat, StatusPill } from "@/components/ui";
import {
  CASE_STATUS_LABELS,
  decisionStyle,
  filterCases,
  formatLatency,
  formatPValue,
  formatRate,
  NO_FILTERS,
  sortCases,
  summarizeCounts,
  type CaseFilters,
} from "@/lib/verdict";
import type { CaseResult, RunDetail } from "@/lib/types";

export default function RunPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const call = useCallback(() => api.run(id), [id]);
  const fallback = useCallback(() => {
    const run = demoRun(id);
    if (!run) throw new ApiError(`Campagne ${id} introuvable dans les données de démo`, 404);
    return run;
  }, [id]);
  const { state } = useApiData(call, fallback);

  return <Gate state={state}>{(run) => <RunView run={run} />}</Gate>;
}

function RunView({ run }: { run: RunDetail }) {
  const v = run.verdict;
  return (
    <>
      <p className="mb-2 text-sm">
        <Link href="/" className="text-blue-800 hover:underline">← Campagnes</Link>
      </p>
      <PageHeader
        title={`Campagne ${run.id}`}
        subtitle={
          <>
            Pack <strong>{run.pack}</strong> · <span className="font-mono text-xs">{run.baseline} → {run.candidate}</span> ·{" "}
            {formatDate(run.created_at)}
          </>
        }
        actions={
          <a href={api.reportUrl(run.id)} className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm hover:bg-slate-50">
            Rapport Markdown
          </a>
        }
      />
      {v === null ? (
        <EmptyState>
          {run.status === "error" ? "La campagne a échoué : aucun verdict disponible." : <>Campagne <StatusPill status={run.status} /> — le verdict apparaîtra à la fin.</>}
        </EmptyState>
      ) : (
        <VerdictView runId={run.id} verdict={v} />
      )}
    </>
  );
}

function VerdictView({ runId, verdict: v }: { runId: string; verdict: NonNullable<RunDetail["verdict"]> }) {
  const style = decisionStyle(v.decision);
  return (
    <div className="space-y-6">
      <Card className={`border-2 p-5 ${style.panel}`}>
        <div className="flex flex-wrap items-center gap-3">
          <DecisionBadge decision={v.decision} />
          <p className="text-sm font-medium">{style.description}</p>
        </div>
        <h2 className="mt-4 text-sm font-semibold uppercase tracking-wide text-slate-600">Raisons du verdict</h2>
        <ul className="mt-2 list-disc space-y-1 pl-5 text-sm">
          {v.reasons.map((reason) => (
            <li key={reason}>{reason}</li>
          ))}
        </ul>
        <p className="mt-3 text-xs text-slate-600">{summarizeCounts(v)}</p>
      </Card>

      <dl className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Stat label="Réussite baseline" value={formatRate(v.baseline_pass_rate)} />
        <Stat label="Réussite candidate" value={formatRate(v.candidate_pass_rate)} />
        <Stat label="Δ taux de réussite" value={<Delta delta={v.delta} />} hint={`p = ${formatPValue(v.p_value)} (McNemar exact)`} />
        <Stat
          label="Latence moyenne"
          value={formatLatency(v.candidate_latency_s)}
          hint={`baseline : ${formatLatency(v.baseline_latency_s)}`}
        />
      </dl>

      <CasesTable runId={runId} cases={v.cases} />
    </div>
  );
}

const FILTER_LABELS: { key: keyof CaseFilters; label: string }[] = [
  { key: "regressed", label: "Régressés" },
  { key: "flaky", label: "Instables (flaky)" },
  { key: "critical", label: "Critiques" },
];

function CasesTable({ runId, cases }: { runId: string; cases: CaseResult[] }) {
  const [filters, setFilters] = useState<CaseFilters>(NO_FILTERS);
  const [open, setOpen] = useState<string | null>(null);
  const rows = useMemo(() => sortCases(filterCases(cases, filters)), [cases, filters]);

  return (
    <Card>
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 p-4">
        <h2 className="text-base font-semibold">
          Cas testés <span className="font-normal text-slate-500">({rows.length} sur {cases.length})</span>
        </h2>
        <fieldset className="flex flex-wrap gap-4 text-sm">
          <legend className="sr-only">Filtres</legend>
          {FILTER_LABELS.map(({ key, label }) => (
            <label key={key} className="flex cursor-pointer items-center gap-2">
              <input
                type="checkbox"
                className="size-4 accent-slate-900"
                checked={filters[key]}
                onChange={(event) => setFilters((f) => ({ ...f, [key]: event.target.checked }))}
              />
              {label}
            </label>
          ))}
        </fieldset>
      </div>
      {rows.length === 0 ? (
        <p className="p-6 text-center text-sm text-slate-600">Aucun cas ne correspond aux filtres.</p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[48rem] text-left text-sm">
            <caption className="sr-only">Cas de la campagne {runId}</caption>
            <thead className="border-b border-slate-200 bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
              <tr>
                <th scope="col" className="px-4 py-3 font-medium">Cas</th>
                <th scope="col" className="px-4 py-3 font-medium">Statut</th>
                <th scope="col" className="px-4 py-3 text-right font-medium">Avant</th>
                <th scope="col" className="px-4 py-3 text-right font-medium">Après</th>
                <th scope="col" className="px-4 py-3 font-medium">Contrôles en échec</th>
                <th scope="col" className="px-4 py-3 font-medium"><span className="sr-only">Sortie</span></th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {rows.map((c) => (
                <CaseRow key={c.case_id} c={c} expanded={open === c.case_id} onToggle={() => setOpen(open === c.case_id ? null : c.case_id)} />
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  );
}

function CaseRow({ c, expanded, onToggle }: { c: CaseResult; expanded: boolean; onToggle: () => void }) {
  const panelId = `sortie-${c.case_id}`;
  return (
    <>
      <tr className={c.status === "regressed" ? "bg-red-50/40" : undefined}>
        <td className="px-4 py-3">
          <div className="font-mono text-xs font-medium">{c.case_id}</div>
          <div className="mt-1 flex flex-wrap gap-1 text-[11px]">
            <span className="text-slate-500">{c.task}</span>
            {c.critical ? <span className="rounded bg-red-100 px-1.5 font-semibold text-red-800">critique</span> : null}
            {c.flaky ? <span className="rounded bg-amber-100 px-1.5 font-semibold text-amber-900">flaky</span> : null}
          </div>
        </td>
        <td className="px-4 py-3">
          <span className={c.status === "regressed" ? "font-semibold text-red-800" : c.status === "fixed" ? "font-medium text-emerald-800" : "text-slate-700"}>
            {CASE_STATUS_LABELS[c.status]}
          </span>
        </td>
        <td className="px-4 py-3 text-right tabular-nums">{formatRate(c.baseline_rate, 0)}</td>
        <td className="px-4 py-3 text-right tabular-nums">{formatRate(c.candidate_rate, 0)}</td>
        <td className="px-4 py-3 font-mono text-xs text-slate-700">{c.failed_checks.length > 0 ? c.failed_checks.join(", ") : "—"}</td>
        <td className="px-4 py-3 text-right">
          <button
            type="button"
            onClick={onToggle}
            aria-expanded={expanded}
            aria-controls={panelId}
            className="rounded border border-slate-300 px-2 py-1 text-xs hover:bg-slate-100"
          >
            {expanded ? "Masquer" : "Avant / après"}
          </button>
        </td>
      </tr>
      {expanded ? (
        <tr id={panelId} className="bg-slate-50">
          <td colSpan={6} className="px-4 py-4">
            <div className="grid gap-4 md:grid-cols-2">
              <figure>
                <figcaption className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-500">
                  Avant (baseline) — réussite {formatRate(c.baseline_rate, 0)}
                </figcaption>
                <p className="rounded border border-slate-200 bg-white p-3 text-xs text-slate-600">
                  Le contrat n&apos;expose que la sortie de la version candidate ; seul le taux de réussite
                  de la baseline est disponible.
                </p>
              </figure>
              <figure>
                <figcaption className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-500">
                  Après (candidate) — réussite {formatRate(c.candidate_rate, 0)}
                </figcaption>
                <pre className="overflow-x-auto whitespace-pre-wrap break-words rounded border border-slate-200 bg-white p-3 font-mono text-xs">{c.sample_output}</pre>
              </figure>
            </div>
          </td>
        </tr>
      ) : null}
    </>
  );
}
