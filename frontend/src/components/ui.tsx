import type { ReactNode } from "react";
import {
  DELTA_TONE_CLASS,
  decisionStyle,
  deltaTone,
  formatDelta,
  STATUS_LABELS,
} from "@/lib/verdict";
import type { Decision, RunStatus } from "@/lib/types";
import type { DataState } from "@/lib/use-api-data";

export function PageHeader({
  title,
  subtitle,
  actions,
}: {
  title: string;
  subtitle?: ReactNode;
  actions?: ReactNode;
}) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
      <div className="min-w-0">
        <h1 className="break-words text-2xl font-semibold tracking-tight">{title}</h1>
        {subtitle ? <p className="mt-1 max-w-3xl text-sm text-slate-600">{subtitle}</p> : null}
      </div>
      {actions}
    </div>
  );
}

export function Card({ children, className = "" }: { children: ReactNode; className?: string }) {
  return (
    <section className={`rounded-lg border border-slate-200 bg-white shadow-sm ${className}`}>
      {children}
    </section>
  );
}

export function DecisionBadge({ decision }: { decision: Decision | null }) {
  if (decision === null) {
    return (
      <span className="inline-flex rounded border border-slate-300 bg-slate-50 px-2 py-0.5 text-xs font-semibold text-slate-600">
        —
      </span>
    );
  }
  const style = decisionStyle(decision);
  return (
    <span
      className={`inline-flex rounded border px-2 py-0.5 text-xs font-bold tracking-wide ${style.badge}`}
    >
      {style.label}
    </span>
  );
}

export function StatusPill({ status }: { status: RunStatus }) {
  const tone =
    status === "error"
      ? "border-red-300 bg-red-50 text-red-800"
      : status === "done"
        ? "border-slate-300 bg-slate-50 text-slate-700"
        : "border-blue-300 bg-blue-50 text-blue-800";
  return (
    <span className={`inline-flex rounded border px-2 py-0.5 text-xs font-medium ${tone}`}>
      {STATUS_LABELS[status]}
    </span>
  );
}

export function Delta({ delta }: { delta: number | null }) {
  if (delta === null) return <span className="text-slate-400">—</span>;
  return (
    <span className={`font-medium tabular-nums ${DELTA_TONE_CLASS[deltaTone(delta)]}`}>
      {formatDelta(delta)}
    </span>
  );
}

export function Stat({
  label,
  value,
  hint,
}: {
  label: string;
  value: ReactNode;
  hint?: ReactNode;
}) {
  return (
    <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
      <dt className="text-xs font-medium uppercase tracking-wide text-slate-500">{label}</dt>
      <dd className="mt-1 text-2xl font-semibold tabular-nums">{value}</dd>
      {hint ? <p className="mt-1 text-xs text-slate-500">{hint}</p> : null}
    </div>
  );
}

export function Loading({ label = "Chargement…" }: { label?: string }) {
  return (
    <p role="status" className="py-10 text-center text-sm text-slate-500">
      {label}
    </p>
  );
}

export function EmptyState({ children }: { children: ReactNode }) {
  return (
    <p className="rounded-lg border border-dashed border-slate-300 bg-white p-8 text-center text-sm text-slate-600">
      {children}
    </p>
  );
}

export function formatDate(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return new Intl.DateTimeFormat("fr-FR", {
    dateStyle: "medium",
    timeStyle: "short",
    timeZone: "UTC",
  }).format(date) + " UTC";
}

/** Affiche chargement / erreur, sinon délègue le rendu des données prêtes. */
export function Gate<T>({
  state,
  children,
}: {
  state: DataState<T>;
  children: (data: T, demo: boolean) => ReactNode;
}) {
  if (state.phase === "loading") return <Loading />;
  if (state.phase === "error") {
    return (
      <p role="alert" className="rounded-lg border border-red-300 bg-red-50 p-6 text-sm text-red-900">
        {state.message}
      </p>
    );
  }
  return <>
    {state.demo && <p role="status" className="mb-3 text-sm text-amber-900">Données de démonstration.</p>}
    {children(state.data, state.demo)}
  </>;
}
