import { api, ApiError, demoModeEnabled } from "./api";
import { demoK2Status } from "./demo";
import type { K2Status } from "./types";
import type { DataState } from "./use-api-data";

/**
 * Lit l’instantané en mode démo ou GET /k2 en mode local.
 */
export async function loadK2(): Promise<DataState<K2Status>> {
  if (demoModeEnabled()) return { phase: "ready", data: demoK2Status(), demo: true };
  try {
    return { phase: "ready", data: await api.k2(), demo: false };
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) {
      return { phase: "error", message: "Cette API ne propose pas encore GET /k2 (HTTP 404, contrat § 15.3)." };
    }
    return { phase: "error", message: error instanceof Error ? error.message : "Erreur inconnue" };
  }
}
