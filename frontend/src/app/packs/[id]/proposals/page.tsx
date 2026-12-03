"use client";

import Link from "next/link";
import { use, useCallback } from "react";
import { ProposalList } from "@/components/ProposalList";
import { Gate, PageHeader } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { demoProposals } from "@/lib/demo";
import { useApiData } from "@/lib/use-api-data";

export default function ProposalsPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const call = useCallback(() => api.proposals(id), [id]);
  const fallback = useCallback(() => {
    const batches = demoProposals(id);
    if (!batches) throw new ApiError(`Pack ${id} introuvable dans les données de démo`, 404);
    return batches;
  }, [id]);
  const { state } = useApiData(call, fallback);

  return (
    <>
      <p className="mb-2 text-sm">
        <Link href={`/packs/${encodeURIComponent(id)}`} className="text-blue-800 hover:underline">← Pack {id}</Link>
      </p>
      <PageHeader
        title="Cas proposés"
        subtitle={<>Propositions du concepteur de tests pour le pack <strong>{id}</strong>, en lecture seule.</>}
      />
      <Gate state={state}>{(batches) => <ProposalList packId={id} batches={batches} />}</Gate>
    </>
  );
}
