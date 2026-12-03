import type { Check } from "./types";

/** Affichage des cas proposés par le concepteur de tests (§9). */

/** « 20261203T091200123456Z-abcd1234 » -> date ISO ; null si l'identifiant n'a pas cette forme. */
export function batchDate(id: string): string | null {
  const m = /^(\d{4})(\d{2})(\d{2})T(\d{2})(\d{2})(\d{2})\d*Z/.exec(id);
  if (!m) return null;
  const iso = `${m[1]}-${m[2]}-${m[3]}T${m[4]}:${m[5]}:${m[6]}Z`;
  return Number.isNaN(Date.parse(iso)) ? null : iso;
}

/** « json_field_equals · path=urgent · value=true » */
export function describeCheck(check: Check): string {
  const params = Object.entries(check)
    .filter(([key, value]) => key !== "type" && value !== undefined && value !== null)
    .map(([key, value]) => `${key}=${typeof value === "string" ? value : JSON.stringify(value)}`);
  return [check.type, ...params].join(" · ");
}
