import { caseOutputs, prettyOutput } from "@/lib/analysis";
import { formatRagas, ragasLabel, ragasScores } from "@/lib/ragas";
import { formatRate } from "@/lib/verdict";
import type { CaseResult } from "@/lib/types";

/** Détail d'un cas : sorties baseline et candidate côte à côte, puis scores Ragas s'il y en a. */
export function CaseDetail({ c }: { c: CaseResult }) {
  const outputs = caseOutputs(c);
  return (
    <div className="space-y-3">
      <div className="grid gap-4 md:grid-cols-2">
        <Output title="Avant (baseline)" rate={c.baseline_rate} text={outputs.baseline} />
        <Output title="Après (candidate)" rate={c.candidate_rate} text={outputs.candidate} />
      </div>
      <p className="text-[11px] text-slate-500">
        Une sortie représentative par version.
        {outputs.identical ? " Les deux sorties affichées sont identiques." : null}
      </p>
      {c.errors && (
        <ul className="text-sm text-red-800">
          {Object.entries(c.errors).flatMap(([side, errors]) =>
            errors.map(({ repeat, reason }) => (
              <li key={`${side}-${repeat}`}>{side === "baseline" ? "Référence" : "Candidate"} · répétition {repeat} · {reason}</li>
            )),
          )}
        </ul>
      )}
      <Ragas c={c} />
    </div>
  );
}

function Output({ title, rate, text }: { title: string; rate: number; text: string | null }) {
  return (
    <figure className="min-w-0">
      <figcaption className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-500">
        {title} — réussite {formatRate(rate, 0)}
      </figcaption>
      {text === null ? (
        <p className="rounded border border-dashed border-slate-300 bg-white p-3 text-xs text-slate-600">
          Sortie non enregistrée (campagne antérieure à la phase 2).
        </p>
      ) : text === "" ? (
        <p className="rounded border border-slate-200 bg-white p-3 text-xs italic text-slate-500">Sortie vide.</p>
      ) : (
        <pre tabIndex={0} aria-label={title} className="max-h-80 overflow-auto whitespace-pre-wrap break-words rounded border border-slate-200 bg-white p-3 font-mono text-xs focus-visible:outline-2 focus-visible:outline-blue-800">
          {prettyOutput(text)}
        </pre>
      )}
    </figure>
  );
}

function Ragas({ c }: { c: CaseResult }) {
  const scores = ragasScores(c);
  if (scores.length === 0) return null;
  return (
    <table className="w-full max-w-2xl rounded border border-slate-200 bg-white text-left text-xs">
      <caption className="mb-1 text-left text-xs font-semibold uppercase tracking-wide text-slate-500">
        Scores Ragas (0 à 1)
      </caption>
      <thead className="text-slate-500">
        <tr>
          <th scope="col" className="px-3 py-1.5 font-medium">Métrique</th>
          <th scope="col" className="px-3 py-1.5 text-right font-medium">Baseline</th>
          <th scope="col" className="px-3 py-1.5 text-right font-medium">Candidate</th>
          <th scope="col" className="px-3 py-1.5 font-medium">Contrôle</th>
        </tr>
      </thead>
      <tbody className="divide-y divide-slate-100">
        {scores.map((s) => (
          <tr key={s.metric}>
            <th scope="row" className="px-3 py-1.5 font-normal">
              {ragasLabel(s.metric)} <span className="font-mono text-[11px] text-slate-500">{s.metric}</span>
            </th>
            <td className="px-3 py-1.5 text-right tabular-nums">{formatRagas(s.baseline)}</td>
            <td className="px-3 py-1.5 text-right tabular-nums">{formatRagas(s.candidate)}</td>
            <td className={`px-3 py-1.5 ${s.failed ? "font-semibold text-red-800" : "text-slate-600"}`}>
              {s.failed ? "en échec" : "pas d'échec signalé"}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
