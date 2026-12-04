import { diffLineKind } from "@/lib/analysis";
import type { Analysis } from "@/lib/types";

const DIFF_CLASS = {
  added: "bg-emerald-50 text-emerald-900",
  removed: "bg-red-50 text-red-900",
  context: "text-slate-600",
} as const;

/** Groupes de l'analyste de causes (§9). Les lignes du diff sont affichées comme texte, jamais exécutées. */
export function AnalysisView({ analysis, summary }: { analysis: Analysis; summary?: string | null }) {
  return (
    <div className="space-y-4">
      {summary ? <p className="break-words text-sm">{summary}</p> : null}
      {analysis.clusters.length === 0 ? (
        <p className="text-sm text-slate-600">L&apos;analyse n&apos;a formé aucun groupe de cas régressés.</p>
      ) : (
        <ol className="space-y-4">
          {analysis.clusters.map((cluster, index) => (
            <li key={cluster.cases.join("|")} className="rounded-md border border-slate-200 p-4">
              <h3 className="text-sm font-semibold">
                Groupe {index + 1} <span className="font-normal text-slate-500">({cluster.cases.length} cas)</span>
              </h3>
              <ul className="mt-1 flex flex-wrap gap-1.5">
                {cluster.cases.map((id) => (
                  <li key={id}>
                    <a href={`#cas-${id}`} className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[11px] hover:bg-slate-200">
                      {id}
                    </a>
                  </li>
                ))}
              </ul>
              <dl className="mt-3 space-y-3 text-sm">
                <div>
                  <dt className="text-xs font-semibold uppercase tracking-wide text-slate-500">Explication</dt>
                  <dd className="mt-1 break-words">{cluster.explanation}</dd>
                </div>
                <div>
                  <dt className="text-xs font-semibold uppercase tracking-wide text-slate-500">Lignes du diff</dt>
                  <dd className="mt-1">
                    {cluster.diff_lines.length === 0 ? (
                      <span className="text-slate-600">Aucune ligne de configuration modifiée.</span>
                    ) : (
                      <pre tabIndex={0} aria-label={`Lignes du diff du groupe ${index + 1}`} className="max-h-72 overflow-auto rounded border border-slate-200 bg-slate-50 py-2 font-mono text-xs focus-visible:outline-2 focus-visible:outline-blue-800">
                        {cluster.diff_lines.map((line, i) => (
                          <span key={i} className={`block whitespace-pre-wrap break-words px-3 ${DIFF_CLASS[diffLineKind(line)]}`}>
                            {line}
                          </span>
                        ))}
                      </pre>
                    )}
                  </dd>
                </div>
                <div>
                  <dt className="text-xs font-semibold uppercase tracking-wide text-slate-500">Correctif proposé</dt>
                  <dd className="mt-1 break-words">{cluster.suggested_fix}</dd>
                </div>
              </dl>
            </li>
          ))}
        </ol>
      )}
      <p className="text-xs text-slate-500">Analyse produite par un agent : à vérifier avant d&apos;appliquer un correctif.</p>
    </div>
  );
}
