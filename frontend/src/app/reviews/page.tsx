"use client";

import { useState } from "react";
import { api } from "@/lib/api";
import { demoReviewQueue, demoReviews } from "@/lib/demo";
import { useApiData } from "@/lib/use-api-data";
import { Card, EmptyState, formatDate, Gate, PageHeader } from "@/components/ui";
import { REVIEW_REASON_LABELS } from "@/lib/verdict";
import type { ReviewLabel, ReviewQueueItem, ReviewRecord } from "@/lib/types";

const keyOf = (item: Pick<ReviewQueueItem, "run_id" | "case_id">) => `${item.run_id}/${item.case_id}`;

export default function ReviewsPage() {
  const queue = useApiData(api.reviewQueue, demoReviewQueue);
  const history = useApiData(api.reviews, demoReviews);

  return (
    <>
      <PageHeader
        title="Revue humaine"
        subtitle="Cas où l'avis automatique est fragile (juge LLM, similarité, résultat instable ou régression). Vos notes ok/ko calibrent le juge : elles sont envoyées à l'API (POST /reviews)."
      />
      <Gate state={queue.state}>
        {(items, offline) => (
          <Gate state={history.state}>
            {(past) => <ReviewBoard items={items} past={past} offline={offline} onSaved={history.reload} />}
          </Gate>
        )}
      </Gate>
    </>
  );
}

function ReviewBoard({
  items,
  past,
  offline,
  onSaved,
}: {
  items: ReviewQueueItem[];
  past: ReviewRecord[];
  offline: boolean;
  onSaved: () => void;
}) {
  const [saved, setSaved] = useState<Record<string, ReviewRecord>>({});
  const pending = items.filter((item) => !(keyOf(item) in saved));
  const records = [...Object.values(saved), ...past.filter((r) => !(keyOf(r) in saved))];

  return (
    <div className="space-y-8">
      <section aria-labelledby="file-titre">
        <h2 id="file-titre" className="mb-3 text-base font-semibold">
          File d&apos;attente <span className="font-normal text-slate-500">({pending.length})</span>
        </h2>
        {items.length === 0 ? (
          <EmptyState>Aucun cas à revoir : les campagnes terminées ne contiennent rien d&apos;incertain.</EmptyState>
        ) : pending.length === 0 ? (
          <EmptyState>File vide : toutes les revues sont enregistrées, merci.</EmptyState>
        ) : (
          <ul className="space-y-4">
            {pending.map((item) => (
              <li key={keyOf(item)}>
                <ReviewCard
                  item={item}
                  offline={offline}
                  onSaved={(record) => {
                    setSaved((s) => ({ ...s, [keyOf(item)]: record }));
                    onSaved();
                  }}
                />
              </li>
            ))}
          </ul>
        )}
      </section>

      <section aria-labelledby="historique-titre">
        <h2 id="historique-titre" className="mb-3 text-base font-semibold">
          Revues enregistrées <span className="font-normal text-slate-500">({records.length})</span>
        </h2>
        {records.length === 0 ? (
          <EmptyState>Aucune revue enregistrée pour l&apos;instant.</EmptyState>
        ) : (
          <Card className="overflow-x-auto">
            <table className="w-full min-w-[36rem] text-left text-sm">
              <caption className="sr-only">Revues humaines enregistrées</caption>
              <thead className="border-b border-slate-200 bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
                <tr>
                  <th scope="col" className="px-4 py-3 font-medium">Cas</th>
                  <th scope="col" className="px-4 py-3 font-medium">Avis</th>
                  <th scope="col" className="px-4 py-3 font-medium">Note</th>
                  <th scope="col" className="px-4 py-3 font-medium">Date</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {records.map((r) => (
                  <tr key={keyOf(r)}>
                    <td className="px-4 py-3">
                      <div className="font-mono text-xs font-medium">{r.case_id}</div>
                      <div className="text-[11px] text-slate-500">{r.run_id}</div>
                    </td>
                    <td className={`px-4 py-3 font-semibold ${r.label === "ok" ? "text-emerald-700" : "text-red-700"}`}>
                      {r.label.toUpperCase()}
                    </td>
                    <td className="px-4 py-3 text-slate-700">{r.note || "—"}</td>
                    <td className="whitespace-nowrap px-4 py-3 text-slate-600">{formatDate(r.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>
        )}
      </section>
    </div>
  );
}

function ReviewCard({
  item,
  offline,
  onSaved,
}: {
  item: ReviewQueueItem;
  offline: boolean;
  onSaved: (record: ReviewRecord) => void;
}) {
  const [note, setNote] = useState("");
  const [sending, setSending] = useState<ReviewLabel | null>(null);
  const [error, setError] = useState<string | null>(null);
  const noteId = `note-${keyOf(item)}`;
  const noteRequired = item.reason === "judge_review_required";

  async function submit(label: ReviewLabel) {
    if (noteRequired && !note.trim()) return;
    setError(null);
    const record: ReviewRecord = {
      run_id: item.run_id,
      case_id: item.case_id,
      label,
      note: note.trim(),
      created_at: new Date().toISOString(),
    };
    if (offline) {
      // Mode démo : rien n'est envoyé, la revue n'est conservée que dans cette page.
      onSaved(record);
      return;
    }
    setSending(label);
    try {
      await api.postReview({ run_id: record.run_id, case_id: record.case_id, label, note: record.note });
      onSaved(record);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Échec de l'envoi");
      setSending(null);
    }
  }

  return (
    <Card className="p-5">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h3 className="font-mono text-sm font-semibold">{item.case_id}</h3>
        <p className="text-xs text-slate-500">
          campagne {item.run_id} · tâche <span className="font-mono">{item.task}</span>
        </p>
      </div>
      <p className="mt-2 text-sm text-amber-900">{REVIEW_REASON_LABELS[item.reason]}</p>
      <div className="mt-3 grid gap-3 md:grid-cols-2">
        <figure>
          <figcaption className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-500">Avant (baseline)</figcaption>
          <pre className="overflow-x-auto whitespace-pre-wrap break-words rounded border border-slate-200 bg-slate-50 p-3 font-mono text-xs">{item.baseline_output}</pre>
        </figure>
        <figure>
          <figcaption className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-500">Après (candidate)</figcaption>
          <pre className="overflow-x-auto whitespace-pre-wrap break-words rounded border border-slate-200 bg-slate-50 p-3 font-mono text-xs">{item.candidate_output}</pre>
        </figure>
      </div>
      <div className="mt-4">
        <label htmlFor={noteId} className="text-xs font-medium text-slate-600">
          {noteRequired ? "Note de revue (obligatoire)" : "Note (facultative)"}
        </label>
        <textarea
          id={noteId}
          required={noteRequired}
          value={note}
          onChange={(event) => setNote(event.target.value)}
          rows={2}
          className="mt-1 w-full rounded-md border border-slate-300 p-2 text-sm"
        />
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-3">
        <button
          type="button"
          disabled={sending !== null || (noteRequired && !note.trim())}
          onClick={() => submit("ok")}
          className="rounded-md bg-emerald-700 px-4 py-2 text-sm font-medium text-white hover:bg-emerald-800 disabled:opacity-50"
        >
          {sending === "ok" ? "Envoi…" : "OK — sortie acceptable"}
        </button>
        <button
          type="button"
          disabled={sending !== null || (noteRequired && !note.trim())}
          onClick={() => submit("ko")}
          className="rounded-md bg-red-700 px-4 py-2 text-sm font-medium text-white hover:bg-red-800 disabled:opacity-50"
        >
          {sending === "ko" ? "Envoi…" : "KO — sortie inacceptable"}
        </button>
        {offline ? <span className="text-xs text-slate-500">Mode démo : non envoyé à l&apos;API.</span> : null}
        {error ? <span role="alert" className="text-xs text-red-700">{error}</span> : null}
      </div>
    </Card>
  );
}
