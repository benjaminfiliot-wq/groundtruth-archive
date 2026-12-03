export const DEFAULT_GRAFANA_URL = "http://localhost:3001";

/** Lien vers Grafana (NEXT_PUBLIC_GRAFANA_URL, figé au build) ; seules les URL http(s) sont acceptées. */
export function grafanaUrl(): string {
  const url = process.env.NEXT_PUBLIC_GRAFANA_URL?.trim();
  return url && /^https?:\/\//i.test(url) ? url : DEFAULT_GRAFANA_URL;
}
