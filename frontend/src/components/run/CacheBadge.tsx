import { cacheSummary } from "@/lib/analysis";
import type { CacheStats } from "@/lib/types";

export function CacheBadge({ cache }: { cache: CacheStats | null | undefined }) {
  const summary = cacheSummary(cache);
  return (
    <span
      title={summary.title}
      className={`inline-flex rounded border px-2 py-0.5 text-xs font-medium tabular-nums ${
        summary.used ? "border-sky-300 bg-sky-50 text-sky-900" : "border-slate-300 bg-white text-slate-600"
      }`}
    >
      {summary.label}
    </span>
  );
}
