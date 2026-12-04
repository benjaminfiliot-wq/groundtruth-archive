import { api, ApiError, demoFallbackEnabled } from "./api";
import { demoK2Status } from "./demo";
import type { K2Status } from "./types";
import type { DataState } from "./use-api-data";

/**
 * Lit GET /k2. Le repli de démonstration explicitement activé couvre une panne réseau.
 * Les erreurs HTTP et les réponses invalides restent visibles.
 */
export async function loadK2(): Promise<DataState<K2Status>> {
  try {
    return { phase: "ready", data: await api.k2(), demo: false };
  } catch (error) {
    if (demoFallbackEnabled() && error instanceof ApiError && error.status === 0) {
      return { phase: "ready", data: demoK2Status(), demo: true };
    }
    if (error instanceof ApiError && error.status === 404) {
      return { phase: "error", message: "Cette API ne propose pas encore GET /k2 (HTTP 404, contrat § 15.3)." };
    }
    return { phase: "error", message: error instanceof Error ? error.message : "Erreur inconnue" };
  }
}
