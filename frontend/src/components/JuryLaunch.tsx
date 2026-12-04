"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useRef, useState } from "react";
import { Card } from "@/components/ui";
import { api } from "@/lib/api";
import { juryCampaign } from "@/lib/jury";

export function JuryLaunch() {
  const router = useRouter();
  const request = useRef<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function launch() {
    if (busy) return;
    request.current ??= crypto.randomUUID();
    setBusy(true);
    setError("");
    try {
      const { id } = await api.createRun({ ...juryCampaign, request_id: request.current });
      router.push(`/runs/${encodeURIComponent(id)}`);
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Le lancement a échoué.");
      setBusy(false);
    }
  }

  return (
    <Card className="mb-6 space-y-3 p-5">
      <h2 className="font-semibold">Lancer une campagne de test</h2>
      <p className="text-sm text-slate-700">Le moteur Groundtruth compare deux fois la cible déterministe stub-v1 sur le pack support-rag. Les résultats sont calculés dans cet atelier isolé.</p>
      <div className="flex flex-wrap items-center gap-4">
        <button type="button" disabled={busy} onClick={launch} className="rounded bg-slate-900 px-4 py-2 text-sm text-white disabled:opacity-60">
          {busy ? "Lancement en cours…" : "Lancer support-rag avec stub"}
        </button>
        <Link href="/demo" className="text-sm text-blue-800 underline">Revoir la campagne K2 enregistrée</Link>
      </div>
      {error && <p role="alert" className="text-sm text-red-800">{error}</p>}
    </Card>
  );
}
