import Link from "next/link";
import { notFound } from "next/navigation";
import { Card, DecisionBadge, PageHeader, Stat } from "@/components/ui";
import { CaseDetail } from "@/components/run/CaseDetail";
import { demoModeEnabled } from "@/lib/api";
import { demoPack, demoRun, featuredRunId } from "@/lib/demo";
import { juryModeEnabled } from "@/lib/jury";
import { formatRate } from "@/lib/verdict";

export default function DemoPage() {
  if (!demoModeEnabled() && !juryModeEnabled()) notFound();

  const run = demoRun(featuredRunId);
  if (!run?.verdict) notFound();
  const verdict = run.verdict;
  const pack = demoPack(run.pack);
  const cases = verdict.cases.filter((item) => item.status === "regressed" && item.critical);
  const campaign = `/runs/${run.id}`;

  return (
    <div className="space-y-6">
      <PageHeader title="Tester une régression enregistrée"
        subtitle="K2 Horizon 0.9B a répondu aux mêmes questions avec deux configurations. Ouvrez un cas critique pour vérifier les sorties et comprendre la décision." />
      <Card className="space-y-4 p-5">
        <h2 className="font-semibold">1. Choisissez un cas critique</h2>
        {cases.map((item) => {
          const definition = pack?.cases?.find(({ id }) => id === item.case_id);
          return (
            <details key={item.case_id} className="rounded-md border border-slate-200 bg-slate-50 p-4">
              <summary className="cursor-pointer font-medium text-blue-900">{item.case_id}</summary>
              <div className="mt-4 space-y-3">
                {definition && <p className="whitespace-pre-wrap text-sm"><strong>Question du pack</strong><br />{definition.input}</p>}
                <CaseDetail c={item} />
                <p className="text-sm"><strong>Contrôles en échec</strong><br />
                  {item.failed_checks.map((check) => (
                    <code key={check} className="mr-2">{check}</code>
                  ))}
                </p>
              </div>
            </details>
          );
        })}
      </Card>
      <Card className="space-y-4 p-5">
        <h2 className="font-semibold">2. Vérifiez le verdict de la campagne</h2>
        <dl className="grid gap-3 sm:grid-cols-3">
          <Stat label="Référence" value={formatRate(verdict.baseline_pass_rate)} />
          <Stat label="Candidate" value={formatRate(verdict.candidate_pass_rate)} />
          <Stat label="Verdict" value={<DecisionBadge decision={verdict.decision} />} />
        </dl>
        <p className="text-sm text-slate-700">
          Le pack bloque la candidate lorsqu’un cas critique qui réussissait échoue. Le rapport détaille cette règle et le résultat statistique.
        </p>
        <div className="flex flex-wrap gap-4 text-sm text-blue-800 underline">
          <Link href={campaign}>Ouvrir la campagne complète</Link>
          <a href={`/demo${campaign}/report.md`}>Lire le rapport</a>
        </div>
      </Card>
      <Card className="space-y-2 p-5">
        <h2 className="font-semibold">3. Suivez le trajet dans la pile locale</h2>
        <p className="text-sm text-slate-700">Du pack au moteur d’évaluation, puis du verdict aux alertes et à la revue humaine.</p>
        <Link href="/architecture" className="text-sm text-blue-800 underline">Explorer les treize briques et leurs preuves</Link>
      </Card>
    </div>
  );
}
