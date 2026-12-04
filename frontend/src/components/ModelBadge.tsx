"use client";

import { useEffect, useState } from "react";
import { api, demoModeEnabled } from "@/lib/api";
import { LOCAL_MODEL } from "@/lib/demo";
import type { Health } from "@/lib/types";

/**
 * Badge d'en-tête : la démonstration officielle tourne avec K2 Horizon en local
 * (docs/ARCHITECTURE.md §0). Affiché selon GET /health ; rien si l'API est absente.
 */
export function ModelBadge() {
  const [health, setHealth] = useState<Health | null>(null);

  useEffect(() => {
    if (demoModeEnabled()) return;
    let active = true;
    api.health().then(
      (h) => active && setHealth(h),
      () => active && setHealth(null),
    );
    return () => {
      active = false;
    };
  }, []);

  if (health === null) return null;
  if (health.ollama) {
    return (
      <span
        title="Le système testé, le juge et les embeddings tournent sur cette machine via Ollama."
        className="ml-auto inline-flex items-center gap-2 rounded-full border border-emerald-300 bg-emerald-50 px-3 py-1 text-xs font-medium text-emerald-900"
      >
        <span aria-hidden="true" className="size-2 rounded-full bg-emerald-600" />
        modèle local : <span className="font-mono">{health.agent_model ?? LOCAL_MODEL}</span>
      </span>
    );
  }
  return (
    <span
      title="Ollama ne répond pas : seules les cibles stub (CI) sont utilisables."
      className="ml-auto inline-flex items-center gap-2 rounded-full border border-slate-300 bg-slate-50 px-3 py-1 text-xs font-medium text-slate-700"
    >
      <span aria-hidden="true" className="size-2 rounded-full bg-slate-400" />
      Ollama hors ligne
    </span>
  );
}
