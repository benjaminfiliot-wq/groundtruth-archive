"use client";

import Link from "next/link";
import { use, useCallback } from "react";
import { api, ApiError } from "@/lib/api";
import { demoPack } from "@/lib/demo";
import { useApiData } from "@/lib/use-api-data";
import { Card, EmptyState, Gate, PageHeader } from "@/components/ui";
import { formatRate } from "@/lib/verdict";
import type { PackDetail } from "@/lib/types";

export default function PackPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const call = useCallback(() => api.pack(id), [id]);
  const fallback = useCallback(() => {
    const pack = demoPack(id);
    if (!pack) throw new ApiError(`Pack ${id} introuvable dans les données de démo`, 404);
    return pack;
  }, [id]);
  const { state } = useApiData(call, fallback);

  return <Gate state={state}>{(pack) => <PackView pack={pack} />}</Gate>;
}

function PackView({ pack }: { pack: PackDetail }) {
  const cases = pack.cases ?? [];
  const t = pack.thresholds;
  return (
    <div className="space-y-6">
      <div>
        <p className="mb-2 text-sm">
          <Link href="/packs" className="text-blue-800 hover:underline">← Packs</Link>
        </p>
        <PageHeader
          title={pack.name}
          subtitle={pack.description}
          actions={
            <Link
              href={`/packs/${encodeURIComponent(pack.id)}/proposals`}
              className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm hover:bg-slate-50"
            >
              Cas proposés (revue humaine)
            </Link>
          }
        />
      </div>

      {t ? (
        <Card className="p-5">
          <h2 className="text-base font-semibold">Seuils</h2>
          <dl className="mt-3 grid gap-x-8 gap-y-2 text-sm sm:grid-cols-2 lg:grid-cols-3">
            <Threshold label="Réussite minimale d'un cas" value={formatRate(t.min_case_pass_rate, 0)} />
            <Threshold label="Baisse globale tolérée" value={formatRate(t.max_pass_rate_drop, 0)} />
            <Threshold label="Seuil McNemar (α)" value={String(t.alpha).replace(".", ",")} />
            <Threshold label="Blocage si cas critique régressé" value={t.block_on_critical ? "oui" : "non"} />
            <Threshold label="Note minimale du juge (1-5)" value={String(t.judge_min_score).replace(".", ",")} />
          </dl>
        </Card>
      ) : null}

      <Card>
        <h2 className="border-b border-slate-200 p-4 text-base font-semibold">Tâches ({pack.tasks.length})</h2>
        <ul className="divide-y divide-slate-100">
          {pack.tasks.map((task) => (
            <li key={task.id} className="p-4 text-sm">
              <div className="flex flex-wrap items-baseline gap-2">
                <span className="font-mono text-xs font-semibold">{task.id}</span>
                {task.system ? <span className="rounded bg-slate-100 px-1.5 text-[11px] text-slate-600">{task.system}</span> : null}
                {task.output ? <span className="text-[11px] text-slate-500">sortie {task.output}</span> : null}
              </div>
              {task.description ? <p className="mt-1 text-slate-600">{task.description}</p> : null}
              {task.checks && task.checks.length > 0 ? (
                <p className="mt-1 font-mono text-[11px] text-slate-500">
                  contrôles : {task.checks.map((c) => c.type).join(", ")}
                </p>
              ) : null}
            </li>
          ))}
        </ul>
      </Card>

      <Card>
        <h2 className="border-b border-slate-200 p-4 text-base font-semibold">Cas ({cases.length})</h2>
        {cases.length === 0 ? (
          <div className="p-4">
            <EmptyState>L&apos;API n&apos;a renvoyé aucun cas pour ce pack.</EmptyState>
          </div>
        ) : (
          <div tabIndex={0} role="region" aria-label="Tableau des cas" className="overflow-x-auto">
            <table className="w-full min-w-[44rem] text-left text-sm">
              <caption className="sr-only">Cas du pack {pack.id}</caption>
              <thead className="border-b border-slate-200 bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
                <tr>
                  <th scope="col" className="px-4 py-3 font-medium">Cas</th>
                  <th scope="col" className="px-4 py-3 font-medium">Tâche</th>
                  <th scope="col" className="px-4 py-3 font-medium">Entrée</th>
                  <th scope="col" className="px-4 py-3 font-medium">Contrôles</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {cases.map((c) => (
                  <tr key={c.id} className="align-top">
                    <td className="px-4 py-3">
                      <div className="font-mono text-xs font-medium">{c.id}</div>
                      {c.critical ? <span className="mt-1 inline-block rounded bg-red-100 px-1.5 text-[11px] font-semibold text-red-800">critique</span> : null}
                    </td>
                    <td className="px-4 py-3 font-mono text-xs text-slate-600">{c.task}</td>
                    <td className="max-w-md px-4 py-3 text-slate-700">{c.input}</td>
                    <td className="px-4 py-3 font-mono text-xs text-slate-600">
                      {(c.checks ?? []).map((k) => k.type).join(", ") || "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}

function Threshold({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="text-xs text-slate-500">{label}</dt>
      <dd className="font-medium tabular-nums">{value}</dd>
    </div>
  );
}
