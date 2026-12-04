"use client";

import { demoFallbackEnabled } from "@/lib/api";

export function DemoBanner() {
  if (!demoFallbackEnabled()) return null;
  return (
    <div role="status" className="border-b border-amber-300 bg-amber-50 text-amber-950">
      <p className="mx-auto max-w-6xl px-4 py-2 text-sm">
        <strong className="font-semibold">Mode démo activé</strong> — des données fictives peuvent
        remplacer les données de l&apos;API en cas d&apos;erreur.
      </p>
    </div>
  );
}
