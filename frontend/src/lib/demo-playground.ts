import { DEMO_PACKS } from "./demo-packs";
import data from "./scenarios-demo.json";
import { computeVerdict, type EngineVerdict, type RepeatOutcome } from "./verdict-engine";

type RecordedScenario = (typeof data.scenarios)[number];
export type Scenario = Omit<RecordedScenario, "cas"> & { cas: ScenarioCase[] };

export interface ScenarioCase {
  case_id: string;
  critical: boolean;
  status: string;
  sortie: string;
  question?: string;
  reference?: string;
  context?: string[];
  baseline_rate?: number;
  candidate_rate?: number;
  baseline_output?: string;
  candidate_output?: string;
  failed_checks?: string[];
}

export const scenarios: Scenario[] = data.scenarios;
export const supportScenario = scenarios[0]!;
export const recordedBenchmark = data.banc_detecteur.k2_reel;
export const recordedStubBenchmark = data.banc_detecteur.stub_4_packs;
export const benchmarkScenarios = scenarios.filter((scenario) => "label_banc" in scenario);

const packCases = new Map(
  DEMO_PACKS.flatMap((pack) => (pack.cases ?? []).map((item) => [`${pack.id}:${item.id}`, item] as const)),
);

export function caseDefinition(scenario: Scenario, item: ScenarioCase) {
  const definition = packCases.get(`${scenario.pack}:${item.case_id}`);
  return {
    question: item.question ?? definition?.input ?? item.case_id,
    reference: item.reference ?? definition?.reference,
    context: item.context ?? [],
  };
}

function outcomes(rate: number, repeats: number): RepeatOutcome[] {
  return Array.from({ length: repeats }, (_, index) =>
    index < Math.round(rate * repeats) ? "pass" : "fail",
  );
}

export function evaluateScenario(scenario: Scenario, injected: ReadonlySet<string> = new Set()) {
  // La campagne BTP conserve les taux de trois répétitions. Pour les mutations,
  // le banc conserve uniquement le statut du cas, représenté ici par une paire.
  const repeats = scenario.id === "modele-37b-vers-09b" ? 3 : 1;
  return computeVerdict(scenario.cas.map((item) => {
    const baseline = item.baseline_rate ?? Number(["stable_pass", "regressed"].includes(item.status));
    const candidate = item.candidate_rate ?? Number(["stable_pass", "fixed"].includes(item.status));
    return {
      case_id: item.case_id,
      critical: item.critical,
      baseline: outcomes(baseline, repeats),
      candidate: outcomes(injected.has(item.case_id) ? 0 : candidate, repeats),
    };
  }));
}

export function detectionSummary(count: number) {
  const regressions = benchmarkScenarios.filter((scenario) => scenario.label_banc === "regression").slice(0, count);
  const neutral = benchmarkScenarios.filter((scenario) => scenario.label_banc === "neutral");
  const selected = [...regressions, ...neutral];
  const verdicts = selected.map((scenario) => ({ scenario, decision: evaluateScenario(scenario).decision }));
  const detected = verdicts.filter(({ scenario, decision }) => scenario.label_banc === "regression" && decision !== "PASS");
  const falsePositives = verdicts.filter(({ scenario, decision }) => scenario.label_banc === "neutral" && decision !== "PASS").length;
  return {
    verdicts,
    falsePositives,
    recall: regressions.length ? detected.length / regressions.length : null,
    precision: detected.length + falsePositives ? detected.length / (detected.length + falsePositives) : null,
    meanSeconds: verdicts.length
      ? verdicts.reduce((total, { scenario }) => total + (scenario.temps_detection_s ?? 0), 0) / verdicts.length
      : null,
  };
}

const percentages = new Intl.NumberFormat("fr-FR", { style: "percent", maximumFractionDigits: 1 });
export const percent = (rate: number) => percentages.format(rate);

export function analystNote(scenario: Scenario, verdict: EngineVerdict, injected: boolean) {
  if (injected) return `Simulation. Le moteur relève ${verdict.regressed} cas en régression, dont ${verdict.critical_regressed} critiques.`;
  return scenario.analyse_agent ?? (verdict.reasons.length
    ? `Synthèse des contrôles enregistrés. ${verdict.reasons.join(". ")}.`
    : "Aucune régression détectée lors de ce rejeu.");
}

export function caseOutputs(scenario: Scenario, item: ScenarioCase, injected: boolean) {
  const { reference } = caseDefinition(scenario, item);
  const example = reference ?? "Exemple de réponse conforme.";
  const failure = "Exemple de réponse incomplète.";
  return {
    baseline: item.baseline_output ?? (["stable_pass", "regressed"].includes(item.status) ? example : failure),
    candidate: injected
      ? "Échec simulé pour cette candidate."
      : item.candidate_output ?? (["stable_pass", "fixed"].includes(item.status) ? example : failure),
    baselineLabel: item.baseline_output ? item.sortie : "exemple",
    candidateLabel: injected ? "exemple · injection" : item.candidate_output ? item.sortie : "exemple",
  };
}

export function campaignMarkdown(scenario: Scenario, verdict: EngineVerdict, injected: ReadonlySet<string>) {
  return [
    `# Verdict Groundtruth — ${verdict.decision}`,
    "",
    scenario.titre,
    `Pack **${scenario.pack}**`,
    `Source des cas : ${scenario.provenance}`,
    `Injections simulées : ${[...injected].join(", ") || "aucune"}`,
    "",
    `Réussite des cas : ${percent(verdict.baseline_pass_rate)} → ${percent(verdict.candidate_pass_rate)}`,
    `Régressions : ${verdict.regressed} (dont ${verdict.critical_regressed} critiques)`,
    `McNemar exact, p = ${verdict.p_value}`,
    ...verdict.reasons.map((reason) => `- ${reason}`),
    "",
    "## Analyse",
    analystNote(scenario, verdict, injected.size > 0),
    "",
    "## Cas comparés",
    ...verdict.cases.map((item) => `- ${item.case_id} : ${percent(item.baseline_rate)} → ${percent(item.candidate_rate)} (${item.status})`),
  ].join("\n");
}
