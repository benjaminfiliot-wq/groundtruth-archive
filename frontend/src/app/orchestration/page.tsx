"use client";

import { OrchestrationView } from "@/components/OrchestrationView";
import { fetchOrchestration, orchestrationSnapshot, orchestrationPoll } from "@/lib/orchestration";
import { useApiData } from "@/lib/use-api-data";

export default function OrchestrationPage() {
  const { state, reload } = useApiData(fetchOrchestration, orchestrationSnapshot, orchestrationPoll);
  return <OrchestrationView state={state} onRefresh={reload} />;
}
