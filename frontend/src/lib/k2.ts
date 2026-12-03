import type { K2PhaseThroughput, K2RoleId, K2RoleSettings, K2Status, K2Variant } from "./types";

/** K2 Horizon (docs/ARCHITECTURE.md §15.3) : contrôle de forme et libellés, sans appel réseau. */

export const K2_ROLES: ReadonlyArray<{ id: K2RoleId; label: string }> = [
  { id: "guardrail", label: "Garde-fou" },
  { id: "judge", label: "Juge" },
  { id: "analyst", label: "Analyste de causes" },
  { id: "designer", label: "Concepteur de tests" },
  { id: "reranker", label: "Reclassement (reranker)" },
  { id: "ragas", label: "Ragas" },
];

type Rule = (value: unknown) => boolean;

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

const isString: Rule = (v) => typeof v === "string";
const isNumber: Rule = (v) => typeof v === "number" && Number.isFinite(v);
const isFlag: Rule = (v) => typeof v === "boolean" || v === null;
const orNull =
  (rule: Rule): Rule =>
  (v) =>
    v === null || rule(v);

function invalid(path: string): never {
  throw new Error(`Réponse de GET /k2 non conforme au contrat § 15.3 : champ « ${path} »`);
}

/** Un champ absent (undefined) est refusé : il ne doit pas passer pour « inconnu » (null). */
function check(source: unknown, path: string, rules: Record<string, Rule>): Record<string, unknown> {
  if (!isRecord(source)) invalid(path || "racine");
  for (const [key, rule] of Object.entries(rules)) {
    if (!rule(source[key])) invalid(path ? `${path}.${key}` : key);
  }
  return source;
}

const THROUGHPUT_RULES: Record<string, Rule> = { samples: isNumber, mean_tps: orNull(isNumber) };

export function parseK2Status(body: unknown): K2Status {
  const root = check(body, "", {
    schema_version: (v) => v === 1,
    observed_at: isString,
    ollama: isRecord,
    variants: Array.isArray,
    roles: isRecord,
  });
  check(root.ollama, "ollama", { tags: isString, ps: isString });
  (root.variants as unknown[]).forEach((entry, index) => {
    const path = `variants[${index}]`;
    const variant = check(entry, path, {
      id: isString,
      model: isString,
      installed: isFlag,
      loaded: isFlag,
      digest: orNull(isString),
      loaded_num_ctx: orNull(isNumber),
      reference_write_tps: isNumber,
      throughput: isRecord,
    });
    const throughput = check(variant.throughput, `${path}.throughput`, { read: isRecord, write: isRecord });
    check(throughput.read, `${path}.throughput.read`, THROUGHPUT_RULES);
    check(throughput.write, `${path}.throughput.write`, THROUGHPUT_RULES);
  });
  for (const [id, role] of Object.entries(root.roles as Record<string, unknown>)) {
    check(role, `roles.${id}`, {
      variant: isString,
      transport: isString,
      think: (v) => isFlag(v) || isString(v),
      reasoning_effort: orNull(isString),
      num_ctx: isNumber,
      max_output_tokens: isNumber,
      timeout_s: isNumber,
      status: isString,
      threshold: orNull(isNumber),
    });
  }
  return body as K2Status;
}

// ------------------------------------------------------------------ libellés

export type K2Tone = "good" | "bad" | "unknown" | "neutral";

export interface K2Label {
  text: string;
  tone: K2Tone;
}

const integer = new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 0 });
const oneDecimal = new Intl.NumberFormat("fr-FR", { minimumFractionDigits: 1, maximumFractionDigits: 1 });
const score = new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 2 });

export const formatCount = (value: number) => integer.format(value);
export const formatTps = (value: number) => `${oneDecimal.format(value)} tok/s`;

/** true = présent, false = absent, null = inconnu. */
function presence(value: boolean | null, yes: string, no: string): K2Label {
  if (value === null) return { text: "inconnu", tone: "unknown" };
  return value ? { text: yes, tone: "good" } : { text: no, tone: "bad" };
}

export const installedLabel = (v: K2Variant) => presence(v.installed, "installé", "absent");

export function loadedLabel(v: K2Variant): K2Label {
  const label = presence(v.loaded, "chargé", "absent de la mémoire");
  // Un modèle non chargé est un état normal : pas d'alerte rouge.
  return v.loaded === false ? { ...label, tone: "neutral" } : label;
}

export function loadedContextLabel(v: K2Variant): K2Label {
  if (v.loaded_num_ctx !== null) return { text: `${formatCount(v.loaded_num_ctx)} tokens`, tone: "neutral" };
  if (v.loaded === false) return { text: "sans objet (modèle non chargé)", tone: "neutral" };
  return { text: "inconnu", tone: "unknown" };
}

export function digestLabel(v: K2Variant): K2Label {
  if (v.digest !== null) return { text: v.digest, tone: "neutral" };
  if (v.installed === false) return { text: "sans objet (modèle non installé)", tone: "neutral" };
  return { text: "inconnu", tone: "unknown" };
}

export function throughputLabel({ samples, mean_tps }: K2PhaseThroughput): K2Label {
  if (samples === 0) return { text: "aucune mesure (0 échantillon)", tone: "neutral" };
  const count = `${formatCount(samples)} échantillon${samples > 1 ? "s" : ""}`;
  if (mean_tps === null) return { text: `inconnu (${count})`, tone: "unknown" };
  return { text: `${formatTps(mean_tps)} (${count})`, tone: "neutral" };
}

export function thinkLabel({ think, reasoning_effort }: K2RoleSettings): string {
  if (think === true) return "activée";
  if (think === false) return "coupée";
  const level = think ?? reasoning_effort;
  if (level === null) return "inconnue";
  return level === "none" ? "coupée" : `niveau ${level}`;
}

const TRANSPORT_LABELS: Record<string, string> = {
  ollama_chat: "Ollama /api/chat",
  openai_chat: "OpenAI /v1/chat/completions",
};

export const transportLabel = (transport: string) => TRANSPORT_LABELS[transport] ?? transport;

const STATUS_LABELS: Record<string, K2Label> = {
  provisional: { text: "provisoire", tone: "unknown" },
  validated: { text: "validé", tone: "good" },
  disabled: { text: "désactivé", tone: "neutral" },
};

export const roleStatusLabel = (status: string): K2Label => STATUS_LABELS[status] ?? { text: status, tone: "neutral" };

/** Le contrat ne donne un seuil qu'au juge ; ailleurs, null veut dire « sans objet ». */
export function thresholdLabel(id: K2RoleId, role: K2RoleSettings): string {
  if (role.threshold !== null) return score.format(role.threshold);
  return id === "judge" ? "inconnu" : "sans objet";
}
