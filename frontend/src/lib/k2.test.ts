import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { K2View } from "@/components/k2/K2View";
import { api } from "./api";
import { demoK2Status } from "./demo.fixtures";
import { demoK2Status as capturedK2Status } from "./demo";
import { parseK2Status, thinkLabel, throughputLabel } from "./k2";
import { loadK2 } from "./k2-load";
import type { K2Status } from "./types";

/** Copie de l'exemple JSON du contrat § 15.3 : ne pas la « corriger » pour faire passer un test. */
const CONTRACT_EXAMPLE = `{
  "schema_version": 1,
  "observed_at": "2026-12-03T12:00:00Z",
  "ollama": {"tags": "ok", "ps": "unavailable"},
  "variants": [{
    "id": "0.9b", "model": "ifm/k2-horizon:0.9b",
    "installed": true, "loaded": null, "digest": "sha256:example",
    "loaded_num_ctx": null, "reference_write_tps": 25.5,
    "throughput": {
      "read": {"samples": 0, "mean_tps": null},
      "write": {"samples": 4, "mean_tps": 25.1}
    }
  }],
  "roles": {
    "guardrail": {
      "variant": "0.9b", "transport": "ollama_chat", "think": false,
      "reasoning_effort": null, "num_ctx": 8192,
      "max_output_tokens": 512, "timeout_s": 60,
      "status": "provisional", "threshold": null
    }
  }
}`;

const example = (): K2Status => parseK2Status(JSON.parse(CONTRACT_EXAMPLE));

const fetchMock = vi.fn<typeof fetch>();
const reply = (body: unknown, status = 200) =>
  fetchMock.mockResolvedValueOnce(new Response(JSON.stringify(body), { status }));

const view = (props: Parameters<typeof K2View>[0]) => renderToStaticMarkup(createElement(K2View, props));
const render = (status: K2Status) => view({ state: { phase: "ready", data: status, demo: false } });

/** Texte visible, balises retirées. */
const text = (markup: string) => markup.replace(/<[^>]+>/g, " ").replace(/\s+/g, " ").trim();

function card(out: string, id: string): string {
  const start = out.indexOf(`aria-label="Variante ${id}"`);
  expect(start).toBeGreaterThan(-1);
  return text(out.slice(out.indexOf(">", start) + 1, out.indexOf("</article>", start)));
}

beforeEach(() => {
  vi.stubGlobal("fetch", fetchMock);
  vi.stubEnv("NEXT_PUBLIC_GROUNDTRUTH_API", "");
});

afterEach(() => {
  fetchMock.mockReset();
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

describe("GET /k2", () => {
  it("lit l'exemple du contrat tel quel", async () => {
    reply(JSON.parse(CONTRACT_EXAMPLE));
    await expect(api.k2()).resolves.toEqual(JSON.parse(CONTRACT_EXAMPLE));
    expect(fetchMock.mock.calls[0]?.[0]).toBe("http://127.0.0.1:8100/k2");
  });

  it("refuse un champ mal nommé en le désignant, au lieu d'afficher « inconnu »", async () => {
    reply(JSON.parse(CONTRACT_EXAMPLE.replace('"mean_tps": 25.1', '"tps": 25.1')));
    await expect(api.k2()).rejects.toThrow("variants[0].throughput.write.mean_tps");
    const renamed = (from: string, to: string) => () => parseK2Status(JSON.parse(CONTRACT_EXAMPLE.replace(from, to)));
    expect(renamed('"installed"', '"present"')).toThrow("variants[0].installed");
    expect(renamed('"timeout_s"', '"timeout"')).toThrow("roles.guardrail.timeout_s");
    expect(renamed('"schema_version": 1', '"schema_version": 2')).toThrow("schema_version");
    expect(() => parseK2Status([])).toThrow("racine");
  });

  it("les données de démonstration respectent la forme du contrat", () => {
    expect(() => parseK2Status(demoK2Status())).not.toThrow();
  });
});

describe("chargement de la page", () => {
  it("attente : message de lecture et bouton désactivé", () => {
    const out = view({ state: { phase: "loading" } });
    expect(out).toContain("Lecture de l&#x27;état de K2 Horizon");
    expect(out).toMatch(/<button[^>]*disabled=""[^>]*>Rafraîchir</);
  });

  it("actualisation en cours : le bouton le dit", () => {
    const out = view({ state: { phase: "ready", data: example(), demo: false }, refreshing: true });
    expect(out).toMatch(/<button[^>]*disabled=""[^>]*>Actualisation…</);
  });

  it.each([
    [404, "ne propose pas encore GET /k2"],
    [500, "GET /k2 : HTTP 500"],
  ])("erreur HTTP %i : alerte, sans données fictives", async (status, message) => {
    reply({ detail: "x" }, status);
    const state = await loadK2();
    expect(state.phase).toBe("error");
    const out = view({ state });
    expect(out).toContain('role="alert"');
    expect(out).toContain(message);
    expect(out).not.toContain("Variante 0.9b");
    expect(out).not.toMatch(/<button[^>]*disabled=""/);
  });

  it("réponse d'une autre forme : alerte", async () => {
    reply({ variants: [] });
    await expect(loadK2()).resolves.toMatchObject({ phase: "error", message: expect.stringContaining("§ 15.3") });
  });

  it("mode démo : lit le relevé sans appel à l’API", async () => {
    vi.stubEnv("NEXT_PUBLIC_GROUNDTRUTH_DEMO", "true");
    await expect(loadK2()).resolves.toEqual({ phase: "ready", data: capturedK2Status(), demo: true });
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("API injoignable : erreur sans activation de la démo", async () => {
    vi.stubEnv("NEXT_PUBLIC_GROUNDTRUTH_DEMO", undefined);
    fetchMock.mockRejectedValueOnce(new TypeError("fetch failed"));
    await expect(loadK2()).resolves.toMatchObject({
      phase: "error", message: expect.stringContaining("API injoignable"),
    });
  });

  it("API disponible : données réelles", async () => {
    reply(JSON.parse(CONTRACT_EXAMPLE));
    await expect(loadK2()).resolves.toMatchObject({ phase: "ready", demo: false });
  });
});

describe("rendu de l'état", () => {
  it("état partiel (ps indisponible) : chargement et contexte inconnus, débits conservés", () => {
    const out = render(example());
    expect(text(out)).toContain("Modèles installés (/api/tags) disponible");
    expect(text(out)).toContain("Modèles en mémoire (/api/ps) indisponible");
    expect(out).toContain("État partiel");
    const tiny = card(out, "0.9b");
    expect(tiny).toContain("Installation installé");
    expect(tiny).toContain("Chargement inconnu");
    expect(tiny).toContain("Contexte chargé inconnu");
    expect(tiny).toContain("Débit de référence (écriture) 25,5 tok/s");
    expect(tiny).toContain("Débit observé en lecture aucune mesure (0 échantillon)");
    expect(tiny).toContain("Débit observé en écriture 25,1 tok/s (4 échantillons)");
  });

  it("Ollama indisponible : inventaire inconnu, jamais « absent »", () => {
    const status = example();
    status.ollama = { tags: "unavailable", ps: "unavailable" };
    status.variants[0] = { ...status.variants[0]!, installed: null, loaded: null, digest: null };
    const out = render(status);
    const tiny = card(out, "0.9b");
    expect(tiny).toContain("Installation inconnu");
    expect(tiny).toContain("Empreinte inconnu");
    expect(tiny).not.toContain("absent");
    expect(out).toContain("installation inconnue");
  });

  it("variantes absentes : « absent », signalé aussi dans le tableau des rôles", () => {
    const status = demoK2Status();
    status.variants = status.variants.map((v) => ({ ...v, installed: false, loaded: false, digest: null, loaded_num_ctx: null }));
    const out = render(status);
    const tiny = card(out, "0.9b");
    expect(tiny).toContain("Installation absent");
    expect(tiny).toContain("Chargement absent de la mémoire");
    expect(tiny).toContain("Contexte chargé sans objet");
    expect(tiny).not.toContain("inconnu");
    expect(out.match(/modèle absent<\/span>/g)).toHaveLength(6);
  });

  it("liste de variantes vide", () => {
    expect(render({ ...example(), variants: [] })).toContain("aucune variante");
  });

  it("aucune mesure : aucun débit observé inventé", () => {
    const status = demoK2Status();
    const idle = { samples: 0, mean_tps: null };
    status.variants = status.variants.map((v) => ({ ...v, throughput: { read: idle, write: idle } }));
    expect(render(status).match(/aucune mesure \(0 échantillon\)/g)).toHaveLength(2);
  });

  it("tableau des rôles : réglages, statut, seuil et rôles manquants", () => {
    const partial = text(render(example()));
    expect(partial).toMatch(/Garde-fou 0\.9b Ollama \/api\/chat coupée 8\s192 512 60 s provisoire sans objet/);
    expect(partial).toContain("Juge réglages non fournis");
    const demo = demoK2Status();
    demo.roles.judge = { ...demo.roles.judge!, status: "validated" };
    demo.roles.designer = { ...demo.roles.designer!, status: "disabled" };
    const full = text(render(demo));
    expect(full).toMatch(/Juge 0\.9b Ollama \/api\/chat coupée 8\s192 128 45 s validé 3,5/);
    expect(full).toMatch(/Concepteur de tests 0\.9b Ollama \/api\/chat coupée 16\s384 1\s024 120 s désactivé sans objet/);
    expect(full).toContain("reasoning_effort : none");
    expect(full).not.toContain("réglages non fournis");
  });
});

describe("libellés", () => {
  it("débit : échantillons sans moyenne = inconnu, singulier pour un seul", () => {
    expect(throughputLabel({ samples: 2, mean_tps: null }).text).toBe("inconnu (2 échantillons)");
    expect(throughputLabel({ samples: 1, mean_tps: 10 }).text).toBe("10,0 tok/s (1 échantillon)");
  });

  it("réflexion selon think puis reasoning_effort", () => {
    const base = demoK2Status().roles.ragas!;
    expect(thinkLabel({ ...base, think: false })).toBe("coupée");
    expect(thinkLabel({ ...base, think: true })).toBe("activée");
    expect(thinkLabel({ ...base, think: "low" })).toBe("niveau low");
    expect(thinkLabel({ ...base, think: null, reasoning_effort: "none" })).toBe("coupée");
    expect(thinkLabel({ ...base, think: null, reasoning_effort: null })).toBe("inconnue");
  });
});
