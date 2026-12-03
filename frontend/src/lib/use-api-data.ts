"use client";

import { useCallback, useEffect, useState } from "react";
import { loadOrDemo } from "./api";
import { setDemoMode } from "./demo-mode";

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
 * Charge des données depuis l'API, avec repli sur les données fictives.
 * `call`, `fallback` et `poll` doivent être stables (fonctions de module, useCallback, useMemo).
 * Si l'API ne répond pas, le bandeau « mode démo » s'active pour toute l'application.
 * `reload()` relit sans repasser par l'état de chargement. La phase `error` n'arrive que si le repli échoue aussi.
 */
export function useApiData<T>(call: () => Promise<T>, fallback: (error: unknown) => T, poll?: PollOptions<T>) {
  const [state, setState] = useState<DataState<T>>({ phase: "loading" });
  const [tick, setTick] = useState(0);

  useEffect(() => {
    let active = true;
    loadOrDemo(call, fallback).then(
      (result) => {
        if (!active) return;
        setDemoMode(result.demo);
        setState({ phase: "ready", data: result.data, demo: result.demo });
      },
      (error: unknown) => {
        // Le repli lui-même peut échouer (identifiant inconnu de la démo).
        if (!active) return;
        setDemoMode(false);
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
