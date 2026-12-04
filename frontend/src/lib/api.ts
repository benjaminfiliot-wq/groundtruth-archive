import { parseK2Status } from "./k2";
import { normalizeSearchResults } from "./search";
import type {
  Analysis,
  BenchmarkDetail,
  BenchmarkRequest,
  BenchmarkSummary,
  Health,
  OrchestrationStatus,
  PackDetail,
  PackSummary,
  ProposalBatch,
  ReviewInput,
  ReviewQueueItem,
  ReviewRecord,
  RunCreated,
  RunDetail,
  RunRequest,
  RunStatus,
  RunSummary,
  SearchHit,
  Target,
} from "./types";

export const DEFAULT_API_URL = "http://127.0.0.1:8100";
export const REQUEST_TIMEOUT_MS = 4000;
/** La recherche hybride reclasse ses résultats avec K2 en local : plusieurs minutes sans GPU. */
export const SEARCH_TIMEOUT_MS = 600_000;

export function demoFallbackEnabled(): boolean {
  return process.env.NEXT_PUBLIC_GROUNDTRUTH_DEMO === "true";
}

export function apiBaseUrl(): string {
  const url = process.env.NEXT_PUBLIC_GROUNDTRUTH_API;
  return (url && url.trim() !== "" ? url.trim() : DEFAULT_API_URL).replace(/\/+$/, "");
}

/** Erreur d'appel à l'API : `status` vaut 0 quand l'API ne répond pas du tout. */
export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

async function request<T>(path: string, init?: RequestInit, timeoutMs = REQUEST_TIMEOUT_MS): Promise<T> {
  const url = init?.method === "POST" ? `/api/write${path}` : `${apiBaseUrl()}${path}`;
  const timeout = AbortSignal.timeout(timeoutMs);
  let response: Response;
  try {
    response = await fetch(url, {
      ...init,
      headers: { Accept: "application/json", ...init?.headers },
      signal: init?.signal ? AbortSignal.any([init.signal, timeout]) : timeout,
    });
  } catch (error) {
    const reason = error instanceof Error ? error.message : "erreur réseau";
    throw new ApiError(`API injoignable (${url}) : ${reason}`, 0);
  }
  if (!response.ok) {
    throw new ApiError(`${init?.method ?? "GET"} ${path} : HTTP ${response.status}`, response.status);
  }
  return (await response.json()) as T;
}

const seg = encodeURIComponent;

function withQuery(path: string, values: Record<string, string | number | undefined>): string {
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(values)) {
    if (value !== undefined) query.set(key, String(value));
  }
  return query.size ? `${path}?${query}` : path;
}

export const api = {
  health: () => request<Health>("/health"),
  k2: async () => parseK2Status(await request<unknown>("/k2")),
  packs: () => request<PackSummary[]>("/packs"),
  pack: (id: string) => request<PackDetail>(`/packs/${seg(id)}`),
  targets: () => request<Target[]>("/targets"),
  orchestrationStatus: () => request<OrchestrationStatus>("/orchestration/status"),
  runs: ({ status, since, limit }: { status?: RunStatus[]; since?: string; limit?: number } = {}) =>
    request<RunSummary[]>(withQuery("/runs", { status: status?.join(",") || undefined, since, limit })),
  run: (id: string) => request<RunDetail>(`/runs/${seg(id)}`),
  createRun: (body: RunRequest) =>
    request<RunCreated>("/runs", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }),
  reportUrl: (id: string) => `${apiBaseUrl()}/runs/${seg(id)}/report.md`,
  /** null tant que l'analyse n'existe pas (l'API répond 404). */
  runAnalysis: async (id: string): Promise<Analysis | null> => {
    try {
      return await request<Analysis>(`/runs/${seg(id)}/analysis`);
    } catch (error) {
      if (error instanceof ApiError && error.status === 404) return null;
      throw error;
    }
  },
  proposals: (packId: string) => request<ProposalBatch[]>(`/packs/${seg(packId)}/proposals`),
  search: async (q: string, collection: string, k: number, signal?: AbortSignal): Promise<SearchHit[]> => {
    const query = new URLSearchParams({ q, collection, k: String(k) });
    return normalizeSearchResults(await request<unknown>(`/search?${query}`, { signal }, SEARCH_TIMEOUT_MS));
  },
  metricsUrl: () => `${apiBaseUrl()}/metrics`,
  postReview: (review: ReviewInput) =>
    request<unknown>("/reviews", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(review),
    }),
  reviewQueue: (limit?: number) => request<ReviewQueueItem[]>(withQuery("/reviews/queue", { limit })),
  reviews: () => request<ReviewRecord[]>("/reviews"),
  benchmarks: () => request<BenchmarkSummary[]>("/benchmarks"),
  benchmark: (id: string) => request<BenchmarkDetail>(`/benchmarks/${seg(id)}`),
  createBenchmark: (body: BenchmarkRequest) =>
    request<RunCreated>("/benchmarks", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }),
};

export interface Loaded<T> {
  data: T;
  /** true si l'API n'a pas répondu et que `data` vient des données fictives. */
  demo: boolean;
}

/** Appelle l'API et laisse le repli décider comment traiter un échec. */
export async function loadOrDemo<T>(call: () => Promise<T>, fallback: (error: unknown) => T): Promise<Loaded<T>> {
  try {
    return { data: await call(), demo: false };
  } catch (error) {
    if (!demoFallbackEnabled()) throw error;
    return { data: fallback(error), demo: true };
  }
}
