"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { SearchOutcome, type SearchState } from "@/components/search/SearchOutcome";
import { Card, PageHeader } from "@/components/ui";
import { api } from "@/lib/api";
import { clampK, DEFAULT_COLLECTION, DEFAULT_K, describeSearchError, MAX_K, SEARCH_COLLECTIONS } from "@/lib/search";

const FIELD = "rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm";

export default function SearchPage() {
  const [query, setQuery] = useState("");
  const [collection, setCollection] = useState(DEFAULT_COLLECTION);
  const [k, setK] = useState(String(DEFAULT_K));
  const [state, setState] = useState<SearchState>({ phase: "idle" });
  const running = useRef<AbortController | null>(null);

  useEffect(() => () => running.current?.abort(), []);

  async function submit(event: FormEvent) {
    event.preventDefault();
    const q = query.trim();
    const target = collection.trim();
    if (!q || !target) return;
    running.current?.abort();
    const controller = new AbortController();
    running.current = controller;
    setState({ phase: "searching" });
    try {
      const hits = await api.search(q, target, clampK(Number(k)), controller.signal);
      if (running.current === controller) setState({ phase: "done", query: q, collection: target, hits });
    } catch (error) {
      if (running.current === controller) setState({ phase: "failed", failure: describeSearchError(error) });
    }
  }

  function cancel() {
    running.current?.abort();
    running.current = null;
    setState({ phase: "idle" });
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Recherche hybride"
        subtitle="BM25 et vecteurs bge-m3 fusionnés, puis reclassés par K2 Horizon quand Ollama répond (contrat § 13.2)."
      />
      <Card className="p-4">
        <form role="search" onSubmit={submit} className="flex flex-wrap items-end gap-3">
          <label className="flex min-w-[14rem] flex-1 flex-col gap-1 text-xs font-medium text-slate-600">
            Requête
            <input
              type="search"
              required
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="vitre cassée après effraction"
              className={FIELD}
            />
          </label>
          <label className="flex flex-col gap-1 text-xs font-medium text-slate-600">
            Collection
            <input list="collections" required value={collection} onChange={(e) => setCollection(e.target.value)} className={`${FIELD} font-mono`} />
            <datalist id="collections">
              {SEARCH_COLLECTIONS.map((c) => (
                <option key={c.id} value={c.id}>{c.label}</option>
              ))}
            </datalist>
          </label>
          <label className="flex flex-col gap-1 text-xs font-medium text-slate-600">
            Résultats
            <input type="number" min={1} max={MAX_K} value={k} onChange={(e) => setK(e.target.value)} className={`${FIELD} w-24`} />
          </label>
          <button
            type="submit"
            disabled={state.phase === "searching"}
            className="rounded-md bg-slate-900 px-4 py-1.5 text-sm font-medium text-white hover:bg-slate-700 disabled:opacity-50"
          >
            Chercher
          </button>
        </form>
      </Card>
      <SearchOutcome state={state} onCancel={cancel} />
    </div>
  );
}
