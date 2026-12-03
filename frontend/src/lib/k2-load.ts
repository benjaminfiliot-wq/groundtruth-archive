import { api, ApiError } from "./api";
import { demoK2Status } from "./demo";
import type { K2Status } from "./types";
import type { DataState } from "./use-api-data";

/**
 * Lit GET /k2 sans jamais rejeter. Comme le reste du frontend, une API injoignable bascule sur
 * les données fictives (bandeau « mode démo »). En revanche, une API qui répond par une erreur
 * ou sous une autre forme l'affiche : un inventaire fictif passerait pour l'état de la machine.
 */
export async function loadK2(): Promise<DataState<K2Status>> {
  try {
    return { phase: "ready", data: await api.k2(), demo: false };
  } catch (error) {
    if (error instanceof ApiError && error.status === 0) {
      return { phase: "ready", data: demoK2Status(), demo: true };
    }
    if (error instanceof ApiError && error.status === 404) {
      return { phase: "error", message: "Cette API ne propose pas encore GET /k2 (HTTP 404, contrat § 15.3)." };
    }
    return { phase: "error", message: error instanceof Error ? error.message : "Erreur inconnue" };
  }
}
