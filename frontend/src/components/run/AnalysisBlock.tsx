"use client";

import { useEffect, useState } from "react";
import { Card } from "@/components/ui";
import { api } from "@/lib/api";
import { expectsAnalysis } from "@/lib/analysis";
import type { Analysis, Verdict } from "@/lib/types";
import { AnalysisView } from "./AnalysisView";

type Fetched =
  | { phase: "loading" }
  | { phase: "pending" }
  | { phase: "error"; message: string }
  | { phase: "ready"; analysis: Analysis };

export function AnalysisBlock({ runId, verdict, demo }: { runId: string; verdict: Verdict; demo: boolean }) {
  return (
    <Card className="p-5">
      <h2 className="mb-3 text-base font-semibold">Analyse des causes</h2>
      {verdict.analysis ? (
        <AnalysisView analysis={verdict.analysis} summary={verdict.analysis_summary} />
      ) : !expectsAnalysis(verdict) ? (
        <p className="text-sm text-slate-600">Pas d&apos;analyse : l&apos;analyste de causes ne tourne qu&apos;après un WARN ou un BLOCK.</p>
      ) : demo ? (
        <p className="text-sm text-slate-600">Pas d&apos;analyse dans les données de démonstration de cette campagne.</p>
      ) : (
        <LateAnalysis runId={runId} />
      )}
    </Card>
  );
}

/** Le verdict n'a pas encore d'analyse : on la demande à GET /runs/{id}/analysis. */
function LateAnalysis({ runId }: { runId: string }) {
  const [attempt, setAttempt] = useState(0);
  const [state, setState] = useState<Fetched>({ phase: "loading" });

  useEffect(() => {
    let active = true;
    api.runAnalysis(runId).then(
      (analysis) => {
        if (active) setState(analysis ? { phase: "ready", analysis } : { phase: "pending" });
      },
      (error: unknown) => {
        if (active) setState({ phase: "error", message: error instanceof Error ? error.message : "Erreur inconnue" });
      },
    );
    return () => {
      active = false;
    };
  }, [runId, attempt]);

  if (state.phase === "ready") return <AnalysisView analysis={state.analysis} />;
  if (state.phase === "loading") {
    return <p role="status" className="text-sm text-slate-500">Lecture de l&apos;analyse…</p>;
  }
  return (
    <div className="space-y-2 text-sm text-slate-600">
      {state.phase === "pending" ? (
        <p>
          Analyse pas encore disponible. En ligne de commande :{" "}
          <code className="break-all rounded bg-slate-100 px-1 font-mono text-xs">
            uv run --project backend groundtruth agents analyze --run {runId}
          </code>
        </p>
      ) : (
        <p role="alert" className="text-red-800">{state.message}</p>
      )}
      <button
        type="button"
        onClick={() => {
          setState({ phase: "loading" });
          setAttempt((n) => n + 1);
        }}
        className="rounded border border-slate-300 bg-white px-2 py-1 text-xs hover:bg-slate-100"
      >
        Relire l&apos;analyse
      </button>
    </div>
  );
}
