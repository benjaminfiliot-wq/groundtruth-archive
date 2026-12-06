import type { ReactNode } from "react";
import { demoModeEnabled } from "@/lib/api";
import { Card, EmptyState, formatDate, Loading, PageHeader } from "@/components/ui";
import {
  digestLabel,
  formatCount,
  formatTps,
  installedLabel,
  K2_ROLES,
  loadedContextLabel,
  loadedLabel,
  roleStatusLabel,
  thinkLabel,
  thresholdLabel,
  throughputLabel,
  transportLabel,
  type K2Label,
  type K2Tone,
} from "@/lib/k2";
import type { K2SourceStatus, K2Status, K2Variant } from "@/lib/types";
import type { DataState } from "@/lib/use-api-data";

const BADGE: Record<K2Tone, string> = {
  good: "border-emerald-300 bg-emerald-50 text-emerald-900",
  bad: "border-red-300 bg-red-50 text-red-900",
  unknown: "border-amber-300 bg-amber-50 text-amber-950",
  neutral: "border-slate-300 bg-slate-50 text-slate-700",
};

function Badge({ label }: { label: K2Label }) {
  return <span className={`inline-flex rounded border px-2 py-0.5 text-xs font-medium ${BADGE[label.tone]}`}>{label.text}</span>;
}

export function K2View({
  state,
  refreshing = false,
  onRefresh,
}: {
  state: DataState<K2Status>;
  refreshing?: boolean;
  onRefresh?: () => void;
}) {
  return (
    <div className="space-y-6">
      <PageHeader
        title="K2 Horizon"
        subtitle="Le modèle local de la démonstration : état d'Ollama, variantes, débits et réglages de chaque rôle d'assistance (contrat § 15.3)."
        actions={!demoModeEnabled() &&
          <button
            type="button"
            onClick={onRefresh}
            disabled={refreshing || state.phase === "loading"}
            className="rounded-md bg-slate-900 px-4 py-1.5 text-sm font-medium text-white hover:bg-slate-700 disabled:opacity-50"
          >
            {refreshing ? "Actualisation…" : "Rafraîchir"}
          </button>
        }
      />
      {state.phase === "loading" ? <Loading label="Lecture de l'état de K2 Horizon…" /> : null}
      {state.phase === "error" ? (
        <p role="alert" className="rounded-lg border border-red-300 bg-red-50 p-6 text-sm text-red-900">
          {state.message}
        </p>
      ) : null}
      {state.phase === "ready" ? (
        <>
          {state.demo && <p role="status" className="text-sm text-amber-900">État enregistré lors de l’export.</p>}
          <Status status={state.data} />
        </>
      ) : null}
    </div>
  );
}

function Status({ status }: { status: K2Status }) {
  return (
    <>
      <OllamaState status={status} />
      <section aria-labelledby="variantes-titre">
        <h2 id="variantes-titre" className="mb-3 text-base font-semibold">Variantes</h2>
        {status.variants.length === 0 ? (
          <EmptyState>L&apos;API n&apos;a renvoyé aucune variante.</EmptyState>
        ) : (
          <div className="grid gap-4 lg:grid-cols-3">
            {status.variants.map((variant) => (
              <VariantCard key={variant.id} variant={variant} />
            ))}
          </div>
        )}
        <p className="mt-3 text-xs text-slate-500">
          Le débit de référence est un relevé fixe (mémoire partagée, sans GPU dédié), distinct du débit courant. Les débits observés
          sont des moyennes cumulées depuis le démarrage de l&apos;API.
        </p>
      </section>
      <Roles status={status} />
    </>
  );
}

const SOURCES: ReadonlyArray<{ key: "tags" | "ps"; label: string; missing: string }> = [
  { key: "tags", label: "Modèles installés (/api/tags)", missing: "installation et empreinte des modèles" },
  { key: "ps", label: "Modèles en mémoire (/api/ps)", missing: "chargement et contexte chargé" },
];

function sourceLabel(value: K2SourceStatus): K2Label {
  return value === "ok" ? { text: "disponible", tone: "good" } : { text: "indisponible", tone: "bad" };
}

function OllamaState({ status }: { status: K2Status }) {
  const missing = SOURCES.filter((source) => status.ollama[source.key] !== "ok");
  return (
    <Card className="p-4">
      <h2 className="text-base font-semibold">État d&apos;Ollama</h2>
      <dl className="mt-3 flex flex-wrap gap-x-8 gap-y-2 text-sm">
        {SOURCES.map((source) => (
          <div key={source.key} className="flex flex-wrap items-center gap-2">
            <dt className="text-slate-600">{source.label}</dt>
            <dd><Badge label={sourceLabel(status.ollama[source.key])} /></dd>
          </div>
        ))}
      </dl>
      {missing.length > 0 ? (
        <p role="status" className="mt-3 rounded border border-amber-300 bg-amber-50 p-3 text-sm text-amber-950">
          État partiel, informations non lues : {missing.map((source) => source.missing).join(" ; ")}.
        </p>
      ) : null}
      <p className="mt-3 text-xs text-slate-500">
        Relevé du {formatDate(status.observed_at)}. L&apos;API garde cet inventaire 15 secondes en mémoire.
      </p>
    </Card>
  );
}

function Row({ term, children }: { term: string; children: ReactNode }) {
  return (
    <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1 py-2">
      <dt className="text-slate-600">{term}</dt>
      <dd className="ml-auto min-w-0 break-words text-right tabular-nums">{children}</dd>
    </div>
  );
}

function VariantCard({ variant }: { variant: K2Variant }) {
  return (
    <article aria-label={`Variante ${variant.id}`} className="min-w-0 rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
      <h3 className="font-mono text-lg font-semibold">{variant.id}</h3>
      <p className="break-all font-mono text-xs text-slate-500">{variant.model}</p>
      <dl className="mt-3 divide-y divide-slate-100 text-sm">
        <Row term="Installation"><Badge label={installedLabel(variant)} /></Row>
        <Row term="Chargement"><Badge label={loadedLabel(variant)} /></Row>
        <Row term="Contexte chargé">{loadedContextLabel(variant).text}</Row>
        <Row term="Débit de référence (écriture)">{formatTps(variant.reference_write_tps)}</Row>
        <Row term="Débit observé en lecture">{throughputLabel(variant.throughput.read).text}</Row>
        <Row term="Débit observé en écriture">{throughputLabel(variant.throughput.write).text}</Row>
        <Row term="Empreinte"><span className="break-all font-mono text-xs">{digestLabel(variant).text}</span></Row>
      </dl>
    </article>
  );
}

const COLUMNS = ["Rôle", "Variante", "Transport", "Réflexion", "Contexte", "Plafond", "Délai HTTP", "Statut", "Seuil"];
const CELL = "px-3 py-2 align-top";

function Roles({ status }: { status: K2Status }) {
  return (
    <section aria-labelledby="roles-titre">
      <h2 id="roles-titre" className="mb-3 text-base font-semibold">Réglages par rôle</h2>
      <Card tabIndex={0} aria-label="Tableau des réglages par rôle" className="overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="border-b border-slate-200 text-xs uppercase tracking-wide text-slate-500">
            <tr>
              {COLUMNS.map((column) => (
                <th key={column} scope="col" className={`${CELL} font-medium`}>{column}</th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {K2_ROLES.map(({ id, label }) => {
              const role = status.roles[id];
              if (!role) {
                return (
                  <tr key={id}>
                    <th scope="row" className={`${CELL} font-medium`}>{label}</th>
                    <td colSpan={COLUMNS.length - 1} className={`${CELL} text-slate-500`}>réglages non fournis par l&apos;API</td>
                  </tr>
                );
              }
              const installed = status.variants.find((v) => v.id === role.variant)?.installed;
              return (
                <tr key={id}>
                  <th scope="row" className={`${CELL} font-medium`}>{label}</th>
                  <td className={CELL}>
                    <span className="font-mono">{role.variant}</span>
                    {installed === false ? <span className="block text-xs text-red-800">modèle absent</span> : null}
                    {installed === null ? <span className="block text-xs text-amber-800">installation inconnue</span> : null}
                  </td>
                  <td className={CELL}>{transportLabel(role.transport)}</td>
                  <td className={CELL}>
                    {thinkLabel(role)}
                    {role.reasoning_effort !== null ? (
                      <span className="block font-mono text-xs text-slate-500">reasoning_effort : {role.reasoning_effort}</span>
                    ) : null}
                  </td>
                  <td className={`${CELL} tabular-nums`}>{formatCount(role.num_ctx)}</td>
                  <td className={`${CELL} tabular-nums`}>{formatCount(role.max_output_tokens)}</td>
                  <td className={`${CELL} whitespace-nowrap tabular-nums`}>{formatCount(role.timeout_s)} s</td>
                  <td className={CELL}><Badge label={roleStatusLabel(role.status)} /></td>
                  <td className={`${CELL} tabular-nums`}>{thresholdLabel(id, role)}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </Card>
      <p className="mt-3 text-xs text-slate-500">
        Contexte et plafond de génération sont en tokens ; sur /v1, le contexte est celui que le serveur doit offrir.
        « Provisoire » : réglage pas encore validé par la calibration. Le modèle testé (cible) dépend du fichier choisi
        pour la campagne, et les surcharges d&apos;une requête ou d&apos;un pack ne figurent pas ici.
      </p>
    </section>
  );
}
