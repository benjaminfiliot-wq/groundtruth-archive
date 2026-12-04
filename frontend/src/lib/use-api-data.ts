"use client";

import { useCallback, useEffect, useState } from "react";
import { loadOrDemo } from "./api";

export type DataState<T> =
  | { phase: "loading" }
  | { phase: "error"; message: string }
  | { phase: "ready"; data: T; demo: boolean };

export interface PollOptions<T> {
  /** Intervalle de relecture en ms tant que `while` renvoie vrai. */
  everyMs: number;
  while: (data: T) => boolean;
}

/**
 * Charge des données depuis l'API, avec repli si le mode démo est activé.
 * `call`, `fallback` et `poll` doivent être stables (fonctions de module, useCallback, useMemo).
 * `reload()` relit sans repasser par l'état de chargement.
 */
export function useApiData<T>(call: () => Promise<T>, fallback: (error: unknown) => T, poll?: PollOptions<T>) {
  const [state, setState] = useState<DataState<T>>({ phase: "loading" });
  const [tick, setTick] = useState(0);

  useEffect(() => {
    let active = true;
    loadOrDemo(call, fallback).then(
      (result) => {
        if (!active) return;
        setState({ phase: "ready", data: result.data, demo: result.demo });
      },
      (error: unknown) => {
        if (!active) return;
        setState({ phase: "error", message: error instanceof Error ? error.message : "Erreur inconnue" });
      },
    );
    return () => {
      active = false;
    };
  }, [call, fallback, tick]);

  const shouldPoll = poll && state.phase === "ready" && !state.demo && poll.while(state.data);
  const everyMs = poll?.everyMs;
  useEffect(() => {
    if (!shouldPoll || everyMs === undefined) return;
    const timer = setTimeout(() => setTick((n) => n + 1), everyMs);
    return () => clearTimeout(timer);
  }, [shouldPoll, everyMs, state]);

  const reload = useCallback(() => setTick((n) => n + 1), []);
  return { state, reload };
}
