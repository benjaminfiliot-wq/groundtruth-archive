"use client";

import { useCallback, useMemo, useState, type FormEvent } from "react";
import { api } from "@/lib/api";
import { demoBenchmark, demoBenchmarks, demoPackSummaries, demoTargets, LOCAL_MODEL } from "@/lib/demo";
import { useApiData, type PollOptions } from "@/lib/use-api-data";
import { Card, DecisionBadge, EmptyState, formatDate, Gate, PageHeader, Stat, StatusPill } from "@/components/ui";
import {
  formatOptionalLatency,
  formatOptionalRate,
  isBadOutcome,
  mutationOutcome,
  OUTCOME_LABELS,
  VARIANT_LABELS,
  type BenchmarkVariant,
} from "@/lib/verdict";
import type {
  BenchmarkDetail,
  BenchmarkMetrics,
  BenchmarkResult,
  BenchmarkSummary,
  PackSummary,
  Target,
} from "@/lib/types";

const isActive = (status: string) => status === "queued" || status === "running";

export default function BenchmarkPage() {
  const list = useApiData(api.benchmarks, demoBenchmarks);
  const [selected, setSelected] = useState<string | null>(null);

  return (
    <>
      <Header />
      <Gate state={list.state}>
        {(data, offline) => {
          const benchmarks = [...data].sort((a, b) => b.created_at.localeCompare(a.created_at));
          const current = selected ?? benchmarks.find((b) => b.status === "done")?.id ?? benchmarks[0]?.id ?? null;
          return (
            <>
              <LaunchForm
                offline={offline}
                onLaunched={(id) => {
                  setSelected(id);
                  list.reload();
                }}
              />
              {benchmarks.length === 0 ? (
                <EmptyState>Aucun banc lancé. Choisissez un pack et une cible ci-dessus.</EmptyState>
              ) : (
                <div className="grid gap-6 lg:grid-cols-[18rem_1fr]">
                  <History benchmarks={benchmarks} current={current} onSelect={setSelected} />
                  {current ? <BenchmarkView key={current} id={current} /> : null}
                </div>
              )}
            </>
          );
        }}
      </Gate>
    </>
  );
}

function Header() {
  return (
    <PageHeader
      title="Banc du détecteur"
      subtitle="Groundtruth se mesure lui-même : il injecte des régressions connues et des changements neutres, puis compare sa décision à la réalité."
    />
  );
}

function LaunchForm({ offline, onLaunched }: { offline: boolean; onLaunched: (id: string) => void }) {
  const packs = useApiData(api.packs, demoPackSummaries);
  const targets = useApiData(api.targets, demoTargets);
  return (
    <Gate state={packs.state}>
      {(packList) => (
        <Gate state={targets.state}>
          {(targetList) => (
            <LaunchFields packList={packList} targetList={targetList} offline={offline} onLaunched={onLaunched} />
          )}
        </Gate>
      )}
    </Gate>
  );
}

function LaunchFields({
  packList,
  targetList,
  offline,
  onLaunched,
}: {
  packList: PackSummary[];
  targetList: Target[];
  offline: boolean;
  onLaunched: (id: string) => void;
}) {
  const [pack, setPack] = useState("");
  const [target, setTarget] = useState("");
  const [repeats, setRepeats] = useState(1);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const packValue = pack || packList[0]?.id || "";
  const defaultTarget = targetList.find((t) => t.name === "k2-v1-09b" && t.model === LOCAL_MODEL)
    ?? targetList.find((t) => t.model === LOCAL_MODEL)
    ?? targetList.find((t) => t.provider === "stub");
  const targetValue = target || defaultTarget?.file || "";
  const chosen = targetList.find((t) => t.file === targetValue);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setSending(true);
    try {
      const created = await api.createBenchmark({ pack: packValue, target: targetValue, repeats });
      onLaunched(created.id);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Échec du lancement");
    } finally {
      setSending(false);
    }
  }

  return (
    <Card className="mb-6 p-5">
      <form onSubmit={submit} className="flex flex-wrap items-end gap-4">
        <label className="text-sm">
          <span className="mb-1 block text-xs font-medium text-slate-600">Pack</span>
          <select value={packValue} onChange={(e) => setPack(e.target.value)} className="rounded-md border border-slate-300 bg-white px-3 py-2">
            {packList.map((p) => (
              <option key={p.id} value={p.id}>{p.name}</option>
            ))}
          </select>
        </label>
        <label className="text-sm">
          <span className="mb-1 block text-xs font-medium text-slate-600">Cible testée</span>
          <select value={targetValue} onChange={(e) => setTarget(e.target.value)} className="rounded-md border border-slate-300 bg-white px-3 py-2">
            {targetList.map((t) => (
              <option key={t.file} value={t.file}>
                {t.name} — {t.provider === "stub" ? "stub (CI)" : t.model || t.provider}
              </option>
            ))}
          </select>
        </label>
        <label className="text-sm">
          <span className="mb-1 block text-xs font-medium text-slate-600">Répétitions</span>
          <input
            type="number"
            min={1}
            max={10}
            value={repeats}
            onChange={(e) => setRepeats(Math.max(1, Math.min(10, Number(e.target.value) || 1)))}
            className="w-20 rounded-md border border-slate-300 px-3 py-2"
          />
        </label>
        <button
          type="submit"
          disabled={sending || offline || packValue === "" || targetValue === ""}
          className="rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-700 disabled:opacity-50"
        >
          {sending ? "Lancement…" : "Lancer le banc"}
        </button>
      </form>
      <p className="mt-3 text-xs text-slate-600">
        {offline
          ? "Mode démo : l'API est absente, le banc ne peut pas être lancé."
          : chosen?.provider === "stub"
            ? "Fournisseur stub : réservé à la CI et aux tests. Les mutations propres aux vrais modèles sont ignorées."
            : `Démonstration officielle : modèle local ${LOCAL_MODEL} via Ollama. Chaque mutation rejoue une campagne complète : prévoir du temps sur CPU.`}
      </p>
      {error ? <p role="alert" className="mt-2 text-sm text-red-700">{error}</p> : null}
    </Card>
  );
}

function History({
  benchmarks,
  current,
  onSelect,
}: {
  benchmarks: BenchmarkSummary[];
  current: string | null;
  onSelect: (id: string) => void;
}) {
  return (
    <nav aria-label="Bancs lancés">
      <h2 className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">Bancs lancés</h2>
      <ul className="space-y-2">
        {benchmarks.map((b) => (
          <li key={b.id}>
            <button
              type="button"
              onClick={() => onSelect(b.id)}
              aria-current={b.id === current ? "true" : undefined}
              className={`w-full rounded-lg border p-3 text-left text-sm ${
                b.id === current ? "border-slate-900 bg-white shadow-sm" : "border-slate-200 bg-white hover:bg-slate-50"
              }`}
            >
              <span className="flex items-center justify-between gap-2">
                <span className="font-medium">{b.pack}</span>
                <StatusPill status={b.status} />
              </span>
              <span className="mt-1 block font-mono text-xs text-slate-600">{b.target}</span>
              <span className="mt-1 block text-xs text-slate-500">
                {formatDate(b.created_at)}
                {b.block ? ` · précision ${formatOptionalRate(b.block.precision)} · rappel ${formatOptionalRate(b.block.recall)}` : ""}
              </span>
            </button>
          </li>
        ))}
      </ul>
    </nav>
  );
}

function BenchmarkView({ id }: { id: string }) {
  const call = useCallback(() => api.benchmark(id), [id]);
  const fallback = useCallback((): BenchmarkDetail => {
    const detail = demoBenchmark(id);
    if (!detail) throw new Error(`Banc ${id} introuvable dans les données de démo`);
    return detail;
  }, [id]);
  const poll = useMemo<PollOptions<BenchmarkDetail>>(() => ({ everyMs: 3000, while: (d) => isActive(d.status) }), []);
  const { state } = useApiData(call, fallback, poll);

  return <Gate state={state}>{(b) => <BenchmarkBody b={b} />}</Gate>;
}

function BenchmarkBody({ b }: { b: BenchmarkDetail }) {
  return (
    <div className="space-y-6">
      <p className="text-sm text-slate-600">
        Pack <strong>{b.pack}</strong> · cible <span className="font-mono text-xs">{b.target}</span> · {formatDate(b.created_at)}
      </p>
      {b.result === null ? (
        <EmptyState>
          {b.status === "error" ? (
            "Le banc a échoué : aucun résultat disponible."
          ) : (
            <>Banc <StatusPill status={b.status} /> — les résultats apparaîtront à la fin (actualisation automatique).</>
          )}
        </EmptyState>
      ) : (
        <ResultView result={b.result} />
      )}
    </div>
  );
}

const VARIANTS: BenchmarkVariant[] = ["block", "block_or_warn"];

function ResultView({ result }: { result: BenchmarkResult }) {
  const skipped = result.mutations.filter((m) => m.skipped).length;
  return (
    <>
      <div className="grid gap-4 md:grid-cols-2">
        {VARIANTS.map((variant) => (
          <MetricsBlock key={variant} title={VARIANT_LABELS[variant]} m={result[variant]} />
        ))}
      </div>
      <dl className="grid grid-cols-2 gap-3 md:grid-cols-3">
        <Stat label="Temps de détection" value={formatOptionalLatency(result.mean_detection_time_s)} hint="moyenne par mutation détectée" />
        <Stat label="Mutations jouées" value={result.mutations.length - skipped} />
        <Stat label="Mutations ignorées" value={skipped} hint="réservées à d'autres fournisseurs" />
      </dl>
      <Card className="overflow-x-auto">
        <table className="w-full min-w-[46rem] text-left text-sm">
          <caption className="sr-only">Résultat par mutation</caption>
          <thead className="border-b border-slate-200 bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
            <tr>
              <th scope="col" className="px-4 py-3 font-medium">Mutation</th>
              <th scope="col" className="px-4 py-3 font-medium">Réalité</th>
              <th scope="col" className="px-4 py-3 font-medium">Décision</th>
              {VARIANTS.map((v) => (
                <th key={v} scope="col" className="px-4 py-3 font-medium">{VARIANT_LABELS[v]}</th>
              ))}
              <th scope="col" className="px-4 py-3 text-right font-medium">Détection</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {result.mutations.map((m) => (
              <tr key={m.id} className={m.skipped ? "bg-slate-50 text-slate-500" : undefined}>
                <td className="px-4 py-3">
                  <div className="font-mono text-xs">{m.id}</div>
                  {m.skipped ? <div className="mt-1 text-[11px]">{m.skip_reason ?? "ignorée"}</div> : null}
                  {m.regressed_cases.length > 0 ? (
                    <div className="mt-1 font-mono text-[11px] text-slate-500">cas régressés : {m.regressed_cases.join(", ")}</div>
                  ) : null}
                </td>
                <td className="px-4 py-3">{m.label === "regression" ? "Régression" : "Neutre"}</td>
                <td className="px-4 py-3">{m.skipped ? <span className="text-xs font-semibold">Ignorée</span> : <DecisionBadge decision={m.decision} />}</td>
                {VARIANTS.map((v) => {
                  const outcome = mutationOutcome(m, v);
                  return (
                    <td key={v} className={`px-4 py-3 font-medium ${outcome === "skipped" ? "text-slate-400" : isBadOutcome(outcome) ? "text-red-700" : "text-emerald-700"}`}>
                      {OUTCOME_LABELS[outcome]}
                    </td>
                  );
                })}
                <td className="px-4 py-3 text-right tabular-nums">{formatOptionalLatency(m.detection_time_s)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </>
  );
}

function MetricsBlock({ title, m }: { title: string; m: BenchmarkMetrics }) {
  return (
    <Card className="p-5">
      <h3 className="text-sm font-semibold">{title}</h3>
      <dl className="mt-3 grid grid-cols-3 gap-3">
        <div>
          <dt className="text-xs text-slate-500">Précision</dt>
          <dd className="text-2xl font-semibold tabular-nums">{formatOptionalRate(m.precision)}</dd>
        </div>
        <div>
          <dt className="text-xs text-slate-500">Rappel</dt>
          <dd className="text-2xl font-semibold tabular-nums">{formatOptionalRate(m.recall)}</dd>
        </div>
        <div>
          <dt className="text-xs text-slate-500">Faux positifs</dt>
          <dd className="text-2xl font-semibold tabular-nums">{m.false_positives}</dd>
        </div>
      </dl>
      <p className="mt-3 text-xs text-slate-500">
        {m.true_positives} vrais positifs · {m.false_negatives} faux négatifs · {m.true_negatives} vrais négatifs
      </p>
    </Card>
  );
}
