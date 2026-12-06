"use client";

import Link from "next/link";
import { useEffect, useState, type ReactNode } from "react";
import {
  benchmarkScenarios, campaignMarkdown, caseDefinition, caseOutputs,
  detectionSummary, evaluateScenario, percent, recordedBenchmark, recordedStubBenchmark, scenarios, supportScenario,
  type Scenario,
} from "@/lib/demo-playground";
import type { EngineCaseStatus, EngineVerdict } from "@/lib/verdict-engine";
import traceExample from "@/lib/demo-trace-example.json";
import styles from "./playground.module.css";

const panel = "min-w-0 space-y-4 rounded-xl border border-emerald-950 bg-[#10241f] p-4 sm:p-6";
const button = "rounded-lg border border-[#628779] px-4 py-2 font-semibold hover:bg-[#24443a]";
const accentButton = "rounded-lg bg-emerald-300 px-4 py-2 font-semibold text-emerald-950 hover:bg-emerald-200";
const inset = "min-w-0 rounded-lg bg-[#0b1c17] p-3";
const number = new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 2 });
const pValue = new Intl.NumberFormat("fr-FR", { maximumSignificantDigits: 4 });
const stages = ["Garde-fou", "Juge", "Analyste", "Rapporteur"];

const statusText: Record<EngineCaseStatus, string> = {
  stable_pass: "Réussite stable", stable_fail: "Échec stable",
  regressed: "Régression", fixed: "Correction", error: "Erreur",
};

const statusColor: Record<EngineCaseStatus, string> = {
  stable_pass: "bg-emerald-300", fixed: "bg-emerald-300", regressed: "bg-rose-300",
  stable_fail: "bg-slate-400", error: "bg-amber-300",
};

const pendingColor = "border border-slate-400";
const progressLegend = [
  ["Cas réussi", statusColor.stable_pass],
  ["Régression", statusColor.regressed],
  ["Échec stable", statusColor.stable_fail],
  ["Erreur", statusColor.error],
  ["En attente", pendingColor],
];

const decisionText = {
  PASS: "Aucune régression détectée",
  WARN: "Vérification requise",
  BLOCK: "Publication bloquée",
};

interface Result {
  verdict: EngineVerdict;
  computationMs: number;
}

export function Playground({ recordedRunId, recordedDuration }: { recordedRunId: string; recordedDuration: number | null }) {
  const [view, setView] = useState<"campaign" | "benchmark">("campaign");
  const [scenario, setScenario] = useState(supportScenario);
  const [injected, setInjected] = useState<ReadonlySet<string>>(new Set());
  const [result, setResult] = useState<Result | null>(null);
  const [progress, setProgress] = useState(0);
  const totalSteps = scenario.cas.length + stages.length;
  const running = Boolean(result) && progress < totalSteps;

  useEffect(() => {
    if (!running) return;
    const timeout = window.setTimeout(
      () => setProgress(progress + 1),
      progress < scenario.cas.length ? 80 : 210,
    );
    return () => window.clearTimeout(timeout);
  }, [progress, running, scenario.cas.length]);

  function selectScenario(next: Scenario) {
    setScenario(next);
    setInjected(new Set());
    setResult(null);
    setProgress(0);
  }

  function inject(caseId: string, checked: boolean) {
    const next = new Set(injected);
    if (checked) next.add(caseId);
    else next.delete(caseId);
    setInjected(next);
    setResult(null);
  }

  function launch() {
    const start = performance.now();
    const verdict = evaluateScenario(scenario, injected);
    const computationMs = performance.now() - start;
    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    setProgress(reducedMotion ? totalSteps : 0);
    setResult({ verdict, computationMs });
  }

  return (
    <div className={`${styles.playground} min-w-0 space-y-5 rounded-2xl bg-[#091712] p-3 text-[#eef8f3] sm:p-8`}>
      <header className="space-y-3 px-1 py-3">
        <h1 className="text-3xl font-semibold tracking-tight sm:text-5xl">Testez un changement d’IA</h1>
        <p className="max-w-2xl text-[#b8d2c8]">
          Modifiez une consigne, un modèle ou la recherche documentaire.
          Groundtruth compare les réponses aux mêmes tests et signale les régressions.
        </p>
        <nav aria-label="Vues de la démo" className="flex flex-wrap gap-2 pt-2">
          <button type="button" className={view === "campaign" ? accentButton : button} aria-pressed={view === "campaign"} onClick={() => setView("campaign")}>Playground</button>
          <button type="button" className={view === "benchmark" ? accentButton : button} aria-pressed={view === "benchmark"} onClick={() => setView("benchmark")}>Banc du détecteur</button>
        </nav>
      </header>
      {view === "benchmark" ? <DetectorBenchmark /> : (
        <>
          <SystemPreview />

          <section className={panel} aria-labelledby="change-title">
            <h2 id="change-title" className="text-xl font-semibold">2. Choisissez un changement</h2>
            <fieldset disabled={running} className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
              <legend className="sr-only">Scénario de campagne</legend>
              {scenarios.map((option) => (
                <label key={option.id} className="flex cursor-pointer items-start gap-2 rounded-lg border border-[#537769] p-3 has-checked:border-emerald-300 has-checked:bg-[#19382d] has-disabled:cursor-default">
                  <input type="radio" name="scenario" checked={scenario.id === option.id} onChange={() => selectScenario(option)} className="mt-1 accent-emerald-300" />
                  <span>{option.titre}</span>
                </label>
              ))}
            </fieldset>
            <p className="text-sm text-[#b8d2c8]">
              Pack <strong>{scenario.pack}</strong> · {scenario.cas.length} cas · {scenario.source}
            </p>
            <details key={scenario.id} className={inset}>
              <summary className="cursor-pointer font-medium">Injecter une régression</summary>
              <fieldset disabled={running} className="mt-3 space-y-2">
                <legend className="text-sm text-[#b8d2c8]">Forcez l’échec de la candidate sur les cas cochés.</legend>
                <div className="mt-2 grid gap-2 sm:grid-cols-2">
                  {scenario.cas.map((item) => (
                    <label key={item.case_id} className="flex items-start gap-2 break-all">
                      <input type="checkbox" className="mt-1 accent-emerald-300" checked={injected.has(item.case_id)} onChange={(event) => inject(item.case_id, event.target.checked)} />
                      {item.case_id}{item.critical ? " · critique" : ""}
                    </label>
                  ))}
                </div>
              </fieldset>
            </details>
          </section>

          <section className={panel} aria-labelledby="run-title">
            <h2 id="run-title" className="text-xl font-semibold">3. Lancez Groundtruth</h2>
            <p className="text-sm text-[#b8d2c8]">Le navigateur reprend les résultats des contrôles et calcule le verdict avec le test exact de McNemar et les règles de criticité.</p>
            <button type="button" className={`${accentButton} aria-disabled:opacity-70`} aria-disabled={running} onClick={() => { if (!running) launch(); }}>Lancer la campagne</button>
            {result && (
              <div className="space-y-3">
                <p role="status" className="font-medium">{running ? "Rejeu en cours…" : `Campagne terminée · ${result.verdict.decision}`}</p>
                <ol aria-label="État des cas" className="flex flex-wrap gap-2">
                  {result.verdict.cases.map((item, index) => {
                    const state = progress > index ? statusText[item.status] : "En attente";
                    const color = progress > index ? statusColor[item.status] : pendingColor;
                    return <li key={item.case_id} title={`${item.case_id} · ${state}`}><span aria-hidden="true" className={`block size-3 rounded-full ${color}`} /><span className="sr-only">{item.case_id} · {state}</span></li>;
                  })}
                </ol>
                <ul aria-label="Légende des états" className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-[#b8d2c8]">
                  {progressLegend.map(([label, color]) => (
                    <li key={label} className="flex items-center gap-1.5">
                      <span aria-hidden="true" className={`size-2.5 rounded-full ${color}`} />
                      {label}
                    </li>
                  ))}
                </ul>
                <ol aria-label="Étapes rejouées des agents" className="flex flex-wrap gap-2 text-sm">
                  {stages.map((stage, index) => (
                    <li key={stage} className={`${inset} ${progress > scenario.cas.length + index ? "text-emerald-200" : "text-[#b8d2c8]"}`}>
                      {progress > scenario.cas.length + index ? "✓ " : "○ "}{stage}
                    </li>
                  ))}
                </ol>
              </div>
            )}
          </section>

          <section className={panel} aria-labelledby="result-title">
            <h2 id="result-title" className="text-xl font-semibold">4. Comprenez le résultat</h2>
            {result && !running
              ? <CampaignResult
                  key={scenario.id}
                  scenario={scenario}
                  result={result}
                  injected={injected}
                  recordedHref={scenario === supportScenario ? `/runs/${recordedRunId}` : null}
                  recordedDuration={scenario === supportScenario ? recordedDuration : null}
                />
              : <p className="text-sm text-[#b8d2c8]">Le verdict, les sorties comparées et le rapport apparaissent à la fin du rejeu.</p>}
          </section>
        </>
      )}
    </div>
  );
}

function SystemPreview() {
  const [abstain, setAbstain] = useState(false);
  const item = supportScenario.cas.find((entry) => entry.case_id === (abstain ? "hors-ligne" : "export"))!;
  const { question, context, reference } = caseDefinition(supportScenario, item);
  const steps = [
    ["Question", question],
    ["Décision de l’agent", "Chercher dans la documentation de Rivélo."],
    ["Passages Qdrant", context[0] ?? "Aucun passage ne couvre cette question."],
    [abstain ? "Abstention" : "Réponse sourcée", reference],
  ];

  return (
    <section className={panel} aria-labelledby="system-title">
      <h2 id="system-title" className="text-xl font-semibold">1. Suivez une question dans l’assistant Rivélo</h2>
      <p className="text-sm text-[#b8d2c8]">Rivélo est un assistant documentaire fictif. Il utilise un RAG agentique pour décider quand chercher des passages et s’abstenir si les sources sont insuffisantes.</p>
      <button type="button" className={`text-sm ${button}`} aria-pressed={abstain} onClick={() => setAbstain(!abstain)}>Question sans réponse dans la documentation</button>
      <ol key={String(abstain)} className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
        {steps.map(([label, detail]) => (
          <li key={label} className={`${inset} ${styles.flow}`}>
            <span className="font-semibold text-emerald-200">{label}</span>
            <p className="mt-1 text-sm text-[#d3e7df]">{detail}</p>
          </li>
        ))}
      </ol>
    </section>
  );
}

function Metric({ label, children }: { label: string; children: ReactNode }) {
  return <div className={inset}><dt className="text-sm text-[#b8d2c8]">{label}</dt><dd className="mt-1 text-lg font-semibold">{children}</dd></div>;
}

interface CampaignResultProps {
  scenario: Scenario;
  result: Result;
  injected: ReadonlySet<string>;
  recordedHref: string | null;
  recordedDuration: number | null;
}

function CampaignResult({ scenario, result, injected, recordedHref, recordedDuration }: CampaignResultProps) {
  const { verdict, computationMs } = result;
  const ordered = [...verdict.cases].sort((a, b) =>
    Number(b.status === "regressed") - Number(a.status === "regressed") || Number(b.critical) - Number(a.critical),
  );
  const [caseId, setCaseId] = useState(ordered[0]!.case_id);
  const selected = ordered.find(({ case_id }) => case_id === caseId)!;
  const item = scenario.cas.find(({ case_id }) => case_id === caseId)!;
  const { question, reference } = caseDefinition(scenario, item);
  const isInjected = injected.has(caseId);
  const outputs = caseOutputs(scenario, item, isInjected);
  const detectionTime = injected.size === 0 ? scenario.temps_detection_s : undefined;
  const campaignTime = injected.size === 0 ? recordedDuration : null;
  const regressions = verdict.cases.filter(({ status }) => status === "regressed");
  const criticalLabel = `${verdict.critical_regressed} cas critique${verdict.critical_regressed > 1 ? "s" : ""}`;
  const checkNames = [...new Set(regressions.flatMap(({ case_id }) =>
    injected.has(case_id) ? [] : scenario.cas.find((entry) => entry.case_id === case_id)?.failed_checks ?? [],
  ))];
  const showRawAnalysis = Boolean(scenario.analyse_agent) && injected.size === 0;

  function download() {
    const blob = new Blob([campaignMarkdown(scenario, verdict, injected)], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = `groundtruth-${scenario.id}.md`;
    anchor.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  return (
    <>
      <div className="grid gap-2 sm:grid-cols-2">
        <div className={`${inset} border border-[#426052]`}>
          <h3 className="font-semibold">Sans Groundtruth</h3>
          <p className="mt-2 text-sm text-[#d3e7df]">
            {verdict.critical_regressed
              ? `Sans ce contrôle, le changement pourrait partir en production avec ${criticalLabel} en échec.`
              : verdict.regressed
                ? `Sans ce contrôle, ${verdict.regressed} cas en régression pourraient passer inaperçus.`
                : "Le changement pourrait être publié sans résultat de comparaison."}
          </p>
        </div>
        <div className={`${inset} border border-[#628779]`}>
          <h3 className="font-semibold">Avec Groundtruth</h3>
          <div className="mt-2 flex flex-wrap items-center gap-2">
            <strong className={`rounded-lg px-3 py-1 text-lg ${verdict.decision === "BLOCK" ? "bg-rose-200 text-rose-950" : verdict.decision === "WARN" ? "bg-amber-200 text-amber-950" : "bg-emerald-200 text-emerald-950"}`}>{verdict.decision}</strong>
            <span className="text-sm font-medium">{decisionText[verdict.decision]}</span>
          </div>
          {detectionTime !== undefined && (
            <p className="mt-2 text-sm text-[#d3e7df]">Temps de détection enregistré · {number.format(detectionTime)} s</p>
          )}
          {campaignTime !== null && (
            <p className="mt-2 text-sm text-[#d3e7df]">Durée de la campagne enregistrée · {number.format(campaignTime)} s</p>
          )}
        </div>
      </div>
      {verdict.reasons.length > 0 && <ul className="list-disc space-y-1 pl-5 text-sm">{verdict.reasons.map((reason) => <li key={reason}>{reason}</li>)}</ul>}
      <dl className="grid grid-cols-2 gap-2">
        <RateBar label="Réussite · avant" rate={verdict.baseline_pass_rate} />
        <RateBar label="Réussite · après" rate={verdict.candidate_pass_rate} decreased={verdict.delta < 0} />
      </dl>
      <dl className="grid grid-cols-2 gap-2 sm:grid-cols-3">
        <Metric label="Cas en régression">{verdict.regressed}</Metric>
        <Metric label="Dont cas critiques">{verdict.critical_regressed}</Metric>
        <Metric label="McNemar · p-value">{pValue.format(verdict.p_value)}</Metric>
      </dl>
      <p className="text-xs text-[#b8d2c8]">Calcul du verdict dans le navigateur · {number.format(computationMs)} ms</p>
      <div className="space-y-3 border-t border-[#426052] pt-4">
        <h3 className="text-lg font-semibold">Comparer les sorties par cas</h3>
        <label className="block text-sm" htmlFor="demo-case">Cas à inspecter</label>
        <select id="demo-case" value={caseId} onChange={(event) => setCaseId(event.target.value)} className="w-full rounded-lg border border-[#628779] bg-[#0b1c17] p-2 text-[#eef8f3]">
          {ordered.map((entry) => <option value={entry.case_id} key={entry.case_id}>{entry.case_id} · {statusText[entry.status]}{entry.critical ? " · critique" : ""}</option>)}
        </select>
        <p className="text-sm"><strong>Question</strong> · {question}</p>
        {reference && <p className="text-sm"><strong>Réponse attendue</strong> · {reference}</p>}
        <div className="grid gap-2 sm:grid-cols-2">
          <Output title="Avant · référence" label={outputs.baselineLabel} text={outputs.baseline} rate={selected.baseline_rate} />
          <Output title="Après · candidate" label={outputs.candidateLabel} text={outputs.candidate} rate={selected.candidate_rate} />
        </div>
        <p className="text-sm text-[#b8d2c8]">
          {isInjected ? "Échec forcé pour l’ensemble des répétitions de la candidate." :
            item.failed_checks?.length ? `Contrôles en échec · ${item.failed_checks.join(", ")}` : "Aucun détail de contrôle en échec disponible pour ce cas."}
        </p>
      </div>
      <div className={`${inset} space-y-3`}>
        <div>
          <h3 className="font-semibold">En clair</h3>
          <p className="mt-1 text-sm text-[#d3e7df]">
            Changement testé · {scenario.titre}.
            {regressions.length ? ` ${regressions.length} cas en régression, dont ${verdict.critical_regressed} critiques.` : " Aucune régression détectée."}
          </p>
          {regressions.length > 0 && (
            <p className="mt-1 text-sm text-[#d3e7df]">Cas concernés · {regressions.map(({ case_id }) => case_id).join(", ")}.</p>
          )}
          {checkNames.length > 0 && (
            <p className="mt-1 text-sm text-[#d3e7df]">Contrôles en échec · {checkNames.join(", ")}.</p>
          )}
          {injected.size > 0 && (
            <p className="mt-1 text-sm text-[#d3e7df]">Échecs forcés sur {injected.size} cas de la candidate.</p>
          )}
        </div>
        {showRawAnalysis && (
          <div>
            <h4 className="font-semibold">Analyse brute de l’agent analyste (K2 0.9B, non retouchée)</h4>
            <p className="mt-2 whitespace-pre-wrap text-sm text-[#d3e7df]">{scenario.analyse_agent}</p>
          </div>
        )}
      </div>
      <Evidence verdict={verdict} pack={scenario.pack} />
      <p className="break-words text-xs text-[#b8d2c8]">Source · {scenario.provenance}</p>
      <div className="flex flex-wrap items-center gap-3">
        <button type="button" className={accentButton} onClick={download}>Télécharger le rapport Markdown</button>
        {recordedHref && (
          <Link className="text-sm text-emerald-200 underline" href={recordedHref}>Consulter la campagne enregistrée</Link>
        )}
      </div>
    </>
  );
}

function RateBar({ label, rate, decreased = false }: { label: string; rate: number; decreased?: boolean }) {
  return (
    <div className={inset}>
      <dt className="text-sm text-[#b8d2c8]">{label}</dt>
      <dd className="mt-1 font-mono text-2xl font-semibold">{percent(rate)}</dd>
      <dd aria-hidden="true" className="mt-2">
        <progress value={rate} max={1} className={`${styles.rate} ${decreased ? styles.decreased : ""}`} />
      </dd>
    </div>
  );
}

function Output({ title, label, text, rate }: { title: string; label: string; text: string; rate: number }) {
  return (
    <section className={inset}>
      <h4 className="font-semibold">{title}</h4>
      <p className="mt-1 text-sm text-emerald-100">{label} · {percent(rate)} des répétitions réussies</p>
      <p className="mt-2 whitespace-pre-wrap break-words text-sm text-[#d3e7df]">{text}</p>
    </section>
  );
}

function Evidence({ verdict, pack }: { verdict: EngineVerdict; pack: string }) {
  const shouldAlert = verdict.decision !== "PASS";
  return (
    <div className="grid gap-2 lg:grid-cols-3">
      <TraceExample />
      <details className={inset}>
        <summary className="cursor-pointer font-semibold">Alerte n8n · exemple fictif</summary>
        <p className="mt-3 text-sm">{shouldAlert ? `${pack} · ${verdict.decision} · ${verdict.regressed} cas en régression` : "Aucune alerte pour cette campagne."}</p>
        <p className="mt-2 text-sm text-[#b8d2c8]">Aperçu local du message.</p>
      </details>
      <details className={inset}>
        <summary className="cursor-pointer font-semibold">Commentaire de PR · exemple fictif</summary>
        <p className="mt-3 text-sm">Groundtruth · {verdict.decision} · {percent(verdict.baseline_pass_rate)} → {percent(verdict.candidate_pass_rate)}</p>
        <p className="mt-2 text-sm text-[#b8d2c8]">{decisionText[verdict.decision]} · code de sortie {verdict.decision === "BLOCK" ? 1 : 0}</p>
      </details>
    </div>
  );
}

type TraceSpan = (typeof traceExample.spans)[number];
const spanRoles: Record<string, string> = {
  "00f067aa0ba902b7": "Référence · cas archive",
  "53995c3f42cd8ad8": "Candidate · cas archive",
  "a3ce929d0e0e4736": "Garde-fou",
  "c5f1a0b2d3e4f607": "Agent analyste",
};

function TraceExample() {
  const root = traceExample.spans.find(({ parent_span_id }) => parent_span_id === null)!;
  const children = traceExample.spans.filter(({ parent_span_id }) => parent_span_id === root.span_id);
  return (
    <details className={`${inset} lg:col-span-3`}>
      <summary className="cursor-pointer font-semibold">Trace · exemple fictif</summary>
      <p className="mt-3 text-sm text-[#b8d2c8]">
        Exemple OpenTelemetry du cas archive dans la campagne « Raccourcir la consigne système ».
        Les durées et les comptes de jetons sont fictifs.
      </p>
      <ul className="mt-3">
        <li>
          <SpanDetails span={root} />
          <ul className="ml-1 mt-3 space-y-3 border-l border-[#628779] pl-3">
            {children.map((span) => <li key={span.span_id}><SpanDetails span={span} /></li>)}
          </ul>
        </li>
      </ul>
    </details>
  );
}

function SpanDetails({ span }: { span: TraceSpan }) {
  return (
    <details className="min-w-0">
      <summary className="cursor-pointer break-words text-sm">
        <code>{span.name}</code>
        {spanRoles[span.span_id] && <span> · {spanRoles[span.span_id]}</span>}
        <span className="text-[#b8d2c8]"> · {number.format(span.duration_ms)} ms</span>
      </summary>
      <dl className="mt-2 space-y-1 break-all pl-3 font-mono text-xs text-[#d3e7df]">
        {Object.entries(span.attributes).map(([key, value]) => (
          <div className="grid gap-x-3 sm:grid-cols-2" key={key}>
            <dt>{key}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
    </details>
  );
}

function DetectorBenchmark() {
  const regressionCount = benchmarkScenarios.filter(({ label_banc }) => label_banc === "regression").length;
  const [count, setCount] = useState(regressionCount);
  const { verdicts, recall, precision, falsePositives, meanSeconds } = detectionSummary(count);
  return (
    <section className={panel} aria-labelledby="bench-title">
      <h2 id="bench-title" className="text-xl font-semibold">Banc du détecteur</h2>
      <p className="max-w-3xl text-sm text-[#b8d2c8]">Testez le détecteur sur les mutations enregistrées de {recordedBenchmark.pack} avec {recordedBenchmark.modele}. Le changement neutre sert à mesurer les fausses alertes.</p>
      <div>
        <label htmlFor="regression-count" className="font-medium">Régressions injectées · {count}</label>
        <input id="regression-count" type="range" min={0} max={regressionCount} value={count} onChange={(event) => setCount(event.target.valueAsNumber)} className="mt-2 block w-full max-w-sm accent-emerald-300" />
      </div>
      <dl className="grid grid-cols-2 gap-2 lg:grid-cols-4" aria-live="polite">
        <Metric label="Rappel">{recall === null ? "—" : percent(recall)}</Metric>
        <Metric label="Précision">{precision === null ? "—" : percent(precision)}</Metric>
        <Metric label="Faux positifs">{falsePositives}</Metric>
        <Metric label="Temps moyen par mutation">{meanSeconds === null ? "—" : `${number.format(meanSeconds)} s`}</Metric>
      </dl>
      <ul className="space-y-2">
        {verdicts.map(({ scenario, decision }) => (
          <li key={scenario.id} className={`${inset} flex flex-wrap items-baseline justify-between gap-2`}>
            <span>{scenario.titre}</span>
            <span className="text-sm text-emerald-200">{decision} · {scenario.label_banc === "neutral" ? "neutre" : decision === "PASS" ? "faux négatif" : "détectée"} · {number.format(scenario.temps_detection_s!)} s</span>
          </li>
        ))}
      </ul>
      <p className="break-words text-xs text-[#b8d2c8]">Source K2 · {recordedBenchmark.source}</p>
      <p className="text-sm text-[#d3e7df]">
        Banc déterministe sur quatre packs · {recordedStubBenchmark.detectees}/{recordedStubBenchmark.regressions_injectees} régressions détectées et {recordedStubBenchmark.faux_positifs} faux positif.
      </p>
      <p className="break-words text-xs text-[#b8d2c8]">Source stub · {recordedStubBenchmark.source}</p>
    </section>
  );
}
