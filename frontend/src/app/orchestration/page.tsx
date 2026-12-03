"use client";

import { OrchestrationView } from "@/components/OrchestrationView";
import { fetchOrchestration, orchestrationFallback, orchestrationPoll } from "@/lib/orchestration";
import { useApiData } from "@/lib/use-api-data";

export default function OrchestrationPage() {
  const { state, reload } = useApiData(fetchOrchestration, orchestrationFallback, orchestrationPoll);
  return <OrchestrationView state={state} onRefresh={reload} />;
}
