import { Card, EmptyState, formatDate } from "@/components/ui";
import { batchDate, describeCheck } from "@/lib/proposals";
import type { PackCase, ProposalBatch } from "@/lib/types";

/** Lecture seule : aucune action n'ajoute ces cas au pack (§9). Leur contenu vient d'un modèle. */
export function ProposalList({ packId, batches }: { packId: string; batches: ProposalBatch[] }) {
  const total = batches.reduce((n, batch) => n + batch.cases.length, 0);
  return (
    <div className="space-y-6">
      <div role="note" className="rounded-lg border-2 border-amber-300 bg-amber-50 p-4 text-sm text-amber-950">
        <p className="font-semibold">Revue humaine requise</p>
        <p className="mt-1">
          Ces cas ne font pas partie du pack et ne sont jamais ajoutés automatiquement. Une personne doit les relire,
          corriger les contrôles attendus, puis les copier dans{" "}
          <code className="break-all font-mono text-xs">packs/{packId}/cases/</code>.
        </p>
      </div>

      {batches.length === 0 ? (
        <EmptyState>
          Aucune proposition en attente. Pour en générer :{" "}
          <code className="break-all font-mono text-xs">
            uv run --project backend groundtruth agents design --pack packs/{packId} --n 5
          </code>
        </EmptyState>
      ) : (
        <>
          <p className="text-sm text-slate-600">
            {total} cas proposé{total > 1 ? "s" : ""} dans {batches.length} lot{batches.length > 1 ? "s" : ""}, du plus récent au plus ancien.
          </p>
          {[...batches].reverse().map((batch) => (
            <Batch key={batch.id} batch={batch} />
          ))}
        </>
      )}
    </div>
  );
}

function Batch({ batch }: { batch: ProposalBatch }) {
  const date = batchDate(batch.id);
  const cases = batch.cases ?? [];
  return (
    <Card>
      <h2 className="border-b border-slate-200 p-4 text-base font-semibold">
        {date ? `Lot du ${formatDate(date)}` : "Lot"}{" "}
        <span className="break-all font-mono text-xs font-normal text-slate-500">{batch.id}</span>
      </h2>
      {cases.length === 0 ? (
        <p className="p-4 text-sm text-slate-600">Lot vide : aucun cas retenu (propositions écartées comme doublons).</p>
      ) : (
        <ul className="divide-y divide-slate-100">
          {cases.map((c) => (
            <ProposedCase key={c.id} c={c} />
          ))}
        </ul>
      )}
    </Card>
  );
}

function ProposedCase({ c }: { c: PackCase }) {
  return (
    <li className="space-y-1.5 p-4 text-sm">
      <div className="flex flex-wrap items-baseline gap-2">
        <span className="break-all font-mono text-xs font-semibold">{c.id}</span>
        <span className="font-mono text-[11px] text-slate-500">{c.task}</span>
        {c.critical ? <span className="rounded bg-red-100 px-1.5 text-[11px] font-semibold text-red-800">critique</span> : null}
        {(c.tags ?? []).map((tag) => (
          <span key={tag} className="rounded bg-slate-100 px-1.5 text-[11px] text-slate-600">{tag}</span>
        ))}
      </div>
      <p className="whitespace-pre-wrap break-words">{c.input}</p>
      {c.reference ? (
        <p className="break-words text-xs text-slate-600">
          Référence : <span className="font-mono">{c.reference}</span>
        </p>
      ) : null}
      <p className="break-words font-mono text-[11px] text-slate-500">
        {c.checks && c.checks.length > 0
          ? c.checks.map(describeCheck).join(" ; ")
          : "aucun contrôle propre au cas (seuls ceux de la tâche s'appliqueraient)"}
      </p>
    </li>
  );
}
