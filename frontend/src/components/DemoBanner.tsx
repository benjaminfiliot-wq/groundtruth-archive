"use client";

import { demoModeEnabled } from "@/lib/api";

export function DemoBanner() {
  if (!demoModeEnabled()) return null;
  return (
    <div role="status" className="border-b border-amber-300 bg-amber-50 text-amber-950">
      <p className="mx-auto max-w-6xl px-4 py-2 text-sm">
        <strong className="font-semibold">Démo en lecture seule</strong> : résultats réels enregistrés le 4 décembre 2026 sur le mini-PC ASUS (K2 Horizon 0.9B en local). Les campagnes se lancent sur la machine.
      </p>
    </div>
  );
}
