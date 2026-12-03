import type { SearchHit } from "./types";

/** Recherche hybride (docs/ARCHITECTURE.md §13.2 et §13.5). Logique pure, testée dans search.test.ts. */

export const SEARCH_COLLECTIONS = [
  { id: "gt_cases", label: "Cas de test (gt_cases)" },
  { id: "gt_failures", label: "Échecs passés (gt_failures)" },
] as const;

export const DEFAULT_COLLECTION: string = SEARCH_COLLECTIONS[0].id;
export const DEFAULT_K = 5;
export const MAX_K = 20;

export function clampK(value: number): number {
  if (!Number.isFinite(value)) return DEFAULT_K;
  return Math.min(MAX_K, Math.max(1, Math.round(value)));
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

const ID_KEYS = ["id", "key", "case_id"];
const TEXT_KEYS = ["text", "content", "input"];

function firstString(source: Record<string, unknown>, keys: string[]): string | null {
  for (const key of keys) {
    const value = source[key];
    if (typeof value === "string" && value !== "") return value;
  }
  return null;
}

/**
 * Le contrat fixe la route mais pas encore la forme de la réponse : on accepte une
 * liste ou `{results: [...]}`, avec `id|key|case_id`, `rerank_score|rrf_score|score`, `text|content|input`
 * (au premier niveau ou dans `payload`). Les autres champs sont gardés en détail.
 * Une réponse d'une autre forme lève une erreur plutôt que d'afficher « aucun résultat ».
 */
const SCORE_KEYS = ["rerank_score", "rrf_score", "score"] as const;

export function normalizeSearchResults(body: unknown): SearchHit[] {
  const list = Array.isArray(body) ? body : isRecord(body) ? body.results : undefined;
  if (!Array.isArray(list)) throw new Error("Réponse de GET /search non reconnue");
  return list.map((entry, index) => {
    if (typeof entry === "string") return { id: `résultat ${index + 1}`, score: null, text: entry, details: {} };
    if (!isRecord(entry)) throw new Error("Réponse de GET /search non reconnue");
    const payload = isRecord(entry.payload) ? entry.payload : {};
    const flat: Record<string, unknown> = { ...payload, ...entry };
    delete flat.payload;
    const id = firstString(flat, ID_KEYS);
    const text = firstString(flat, TEXT_KEYS);
    // Contrat § 13.2 : la note du reranker K2 prime sur la fusion RRF ; `score` reste accepté.
    const scoreKey = SCORE_KEYS.find((key) => typeof flat[key] === "number");
    const score = scoreKey ? (flat[scoreKey] as number) : null;
    const details = Object.fromEntries(
      Object.entries(flat).filter(([key, value]) => key !== scoreKey && value !== id && value !== text),
    );
    return { id: id ?? `résultat ${index + 1}`, score, text: text ?? "", details };
  });
}

export type SearchFailure = { kind: "unavailable" | "unreachable" | "error"; message: string };

/** 404 = la route n'existe pas encore sur ce backend ; 0 = l'API ne répond pas. */
export function describeSearchError(error: unknown): SearchFailure {
  const status = isRecord(error) || error instanceof Error ? (error as { status?: unknown }).status : undefined;
  if (status === 404) {
    return {
      kind: "unavailable",
      message: "Recherche hybride indisponible : cette API ne propose pas encore GET /search (contrat § 13.2).",
    };
  }
  if (status === 0) {
    return {
      kind: "unreachable",
      message: "L'API ne répond pas. La recherche n'a pas de données de démonstration : lancez le backend puis réessayez.",
    };
  }
  return { kind: "error", message: error instanceof Error ? error.message : "Erreur inconnue" };
}

export function formatScore(score: number | null): string {
  return score === null ? "n/a" : score.toFixed(3).replace(".", ",");
}
