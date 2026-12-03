"use client";

import { useEffect, useState } from "react";
import { K2View } from "@/components/k2/K2View";
import { setDemoMode } from "@/lib/demo-mode";
import { loadK2 } from "@/lib/k2-load";
import type { K2Status } from "@/lib/types";
import type { DataState } from "@/lib/use-api-data";

export default function K2Page() {
  const [state, setState] = useState<DataState<K2Status>>({ phase: "loading" });
  const [refreshing, setRefreshing] = useState(false);
  const [tick, setTick] = useState(0);

  useEffect(() => {
    let active = true;
    loadK2().then((next) => {
      if (!active) return;
      setDemoMode(next.phase === "ready" && next.demo);
      setState(next);
      setRefreshing(false);
    });
    return () => {
      active = false;
    };
  }, [tick]);

  function refresh() {
    setRefreshing(true);
    setTick((n) => n + 1);
  }

  return <K2View state={state} refreshing={refreshing} onRefresh={refresh} />;
}
