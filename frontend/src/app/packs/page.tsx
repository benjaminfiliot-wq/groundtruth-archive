"use client";

import Link from "next/link";
import { api } from "@/lib/api";
import { demoPackSummaries } from "@/lib/demo";
import { useApiData } from "@/lib/use-api-data";
import { Card, EmptyState, Gate, PageHeader } from "@/components/ui";

export default function PacksPage() {
  const { state } = useApiData(api.packs, demoPackSummaries);

  return (
    <>
      <PageHeader
        title="Packs de tests"
        subtitle="Un Domain Pack regroupe les tâches, les cas, les contrôles et les seuils d'un métier. Le cœur de Groundtruth ne connaît aucun métier."
      />
      <Gate state={state}>
        {(packs) =>
          packs.length === 0 ? (
            <EmptyState>Aucun pack trouvé dans le dossier packs/.</EmptyState>
          ) : (
            <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {packs.map((pack) => (
                <li key={pack.id}>
                  <Card className="h-full p-5">
                    <h2 className="text-lg font-semibold">
                      <Link href={`/packs/${encodeURIComponent(pack.id)}`} className="text-blue-800 hover:underline">
                        {pack.name}
                      </Link>
                    </h2>
                    <p className="mt-1 font-mono text-xs text-slate-500">{pack.id} · {pack.language}</p>
                    <dl className="mt-4 flex gap-6 text-sm">
                      <div>
                        <dt className="text-xs text-slate-500">Tâches</dt>
                        <dd className="text-xl font-semibold tabular-nums">{pack.tasks}</dd>
                      </div>
                      <div>
                        <dt className="text-xs text-slate-500">Cas</dt>
                        <dd className="text-xl font-semibold tabular-nums">{pack.cases}</dd>
                      </div>
                    </dl>
                  </Card>
                </li>
              ))}
            </ul>
          )
        }
      </Gate>
    </>
  );
}
