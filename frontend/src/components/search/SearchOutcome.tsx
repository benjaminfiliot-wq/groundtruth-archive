import { Card, EmptyState } from "@/components/ui";
import { formatScore, type SearchFailure } from "@/lib/search";
import type { SearchHit } from "@/lib/types";

export type SearchState =
  | { phase: "idle" }
  | { phase: "searching" }
  | { phase: "failed"; failure: SearchFailure }
  | { phase: "done"; query: string; collection: string; hits: SearchHit[] };

export function SearchOutcome({ state, onCancel }: { state: SearchState; onCancel?: () => void }) {
  if (state.phase === "idle") {
    return <EmptyState>Saisissez une requête pour chercher parmi les cas de test ou les échecs passés.</EmptyState>;
  }
  if (state.phase === "searching") {
    return (
      <div role="status" className="rounded-lg border border-slate-200 bg-white p-6 text-center text-sm text-slate-600">
        <p>Recherche en cours… Avec le reclassement par K2 en local, la réponse peut prendre plusieurs minutes.</p>
        {onCancel ? (
          <button type="button" onClick={onCancel} className="mt-3 rounded border border-slate-300 px-3 py-1 text-xs hover:bg-slate-100">
            Annuler
          </button>
        ) : null}
      </div>
    );
  }
  if (state.phase === "failed") {
    const unavailable = state.failure.kind === "unavailable";
    return (
      <p
        role="alert"
        className={`rounded-lg border p-6 text-sm ${unavailable ? "border-amber-300 bg-amber-50 text-amber-950" : "border-red-300 bg-red-50 text-red-900"}`}
      >
        {state.failure.message}
      </p>
    );
  }
  if (state.hits.length === 0) {
    return <EmptyState>Aucun résultat pour « {state.query} » dans {state.collection}.</EmptyState>;
  }
  return (
    <Card>
      <h2 className="border-b border-slate-200 p-4 text-base font-semibold">
        {state.hits.length} résultat{state.hits.length > 1 ? "s" : ""} pour « {state.query} »{" "}
        <span className="font-mono text-xs font-normal text-slate-500">{state.collection}</span>
      </h2>
      <ol className="divide-y divide-slate-100">
        {state.hits.map((hit, index) => (
          <li key={`${index}-${hit.id}`} className="space-y-1.5 p-4 text-sm">
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <span className="break-all font-mono text-xs font-semibold">{index + 1}. {hit.id}</span>
              <span className="text-xs tabular-nums text-slate-500">score {formatScore(hit.score)}</span>
            </div>
            {hit.text ? <p className="whitespace-pre-wrap break-words">{hit.text}</p> : null}
            {Object.keys(hit.details).length > 0 ? (
              <details className="text-xs text-slate-600">
                <summary className="cursor-pointer">Détails</summary>
                <pre className="mt-1 overflow-x-auto whitespace-pre-wrap break-words rounded bg-slate-50 p-2 font-mono">
                  {JSON.stringify(hit.details, null, 2)}
                </pre>
              </details>
            ) : null}
          </li>
        ))}
      </ol>
    </Card>
  );
}
