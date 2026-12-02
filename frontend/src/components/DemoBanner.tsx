"use client";

import { apiBaseUrl } from "@/lib/api";
import { useDemoMode } from "@/lib/demo-mode";

export function DemoBanner() {
  const demo = useDemoMode();
  if (!demo) return null;
  return (
    <div role="status" className="border-b border-amber-300 bg-amber-50 text-amber-950">
      <p className="mx-auto max-w-6xl px-4 py-2 text-sm">
        <strong className="font-semibold">Mode démo</strong> — l&apos;API Groundtruth ne répond pas
        ({apiBaseUrl()}). Les données affichées sont fictives. Lancez le backend ou ajustez{" "}
        <code className="font-mono text-xs">NEXT_PUBLIC_GROUNDTRUTH_API</code>.
      </p>
    </div>
  );
}
