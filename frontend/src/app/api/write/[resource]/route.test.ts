import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { POST } from "./route";

const origin = "https://groundtruth.localhost:8443";
const fetchMock = vi.fn<typeof fetch>();

function send(resource: string, headers: HeadersInit = { Origin: origin, "Content-Type": "application/json" }) {
  const request = new Request(`http://frontend:3000/api/write/${resource}`, {
    method: "POST",
    headers,
    body: '{"fixture":true}',
  });
  return POST(request, { params: Promise.resolve({ resource }) });
}

beforeEach(() => {
  vi.stubGlobal("fetch", fetchMock);
  vi.stubEnv("GROUNDTRUTH_WRITE_ORIGIN", origin);
  vi.stubEnv("GROUNDTRUTH_API_INTERNAL_URL", "http://api:8000");
  vi.stubEnv("GROUNDTRUTH_API_TOKEN", "jeton-fictif");
});

afterEach(() => {
  fetchMock.mockReset();
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

describe("relais des écritures Groundtruth", () => {
  it.each(["runs", "reviews", "benchmarks"])("authentifie uniquement le POST /%s", async (resource) => {
    fetchMock.mockResolvedValueOnce(Response.json({ id: "fixture" }));
    const response = await send(resource, {
      Origin: origin,
      "Content-Type": "application/json; charset=utf-8",
      Authorization: "Bearer valeur-navigateur",
      Cookie: "valeur=fictive",
    });
    expect(response.status).toBe(200);
    expect(await response.text()).toBe('{"id":"fixture"}');
    const [url, options] = fetchMock.mock.calls[0]!;
    expect(String(url)).toBe(`http://api:8000/${resource}`);
    expect(options).toMatchObject({ method: "POST", body: '{"fixture":true}', redirect: "error", cache: "no-store" });
    expect(new Headers(options?.headers).get("Authorization")).toBe("Bearer jeton-fictif");
    expect(new Headers(options?.headers).has("Cookie")).toBe(false);
    expect(response.headers.has("Authorization")).toBe(false);
  });

  it("rejette les chemins inconnus, les autres origines et les formulaires non JSON", async () => {
    expect((await send("proposals")).status).toBe(404);
    expect((await send("runs", { "Content-Type": "application/json" })).status).toBe(403);
    expect((await send("runs", { Origin: "https://autre.localhost", "Content-Type": "application/json" })).status).toBe(403);
    expect((await send("runs", { Origin: origin, "Content-Type": "text/plain" })).status).toBe(415);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("fonctionne en local avec une API sans jeton", async () => {
    vi.stubEnv("GROUNDTRUTH_API_TOKEN", undefined);
    fetchMock.mockResolvedValueOnce(Response.json({ id: "fixture" }));
    expect((await send("runs")).status).toBe(200);
    expect(new Headers(fetchMock.mock.calls[0]?.[1]?.headers).has("Authorization")).toBe(false);
  });

  it("conserve le statut de refus sans transmettre le corps de l’amont", async () => {
    fetchMock.mockResolvedValueOnce(Response.json({ detail: "jeton-fictif" }, { status: 401 }));
    const response = await send("reviews");
    expect(response.status).toBe(401);
    expect(await response.text()).not.toContain("jeton-fictif");
  });

  it("retourne 502 lorsque l’amont est indisponible", async () => {
    fetchMock.mockRejectedValueOnce(new Error("panne simulée"));
    expect((await send("benchmarks")).status).toBe(502);
  });
});

describe("mode jury : campagne stub imposée sur une API isolée", () => {
  const requestId = "11111111-2222-3333-4444-555555555555";
  function sendJury() {
    const request = new Request("http://frontend:3000/api/write/runs", {
      method: "POST",
      headers: { Origin: origin, "Content-Type": "application/json" },
      body: JSON.stringify({ pack: "autre", request_id: requestId }),
    });
    return POST(request, { params: Promise.resolve({ resource: "runs" }) });
  }

  beforeEach(() => vi.stubEnv("NEXT_PUBLIC_GROUNDTRUTH_JURY", "true"));

  it.each(["http://127.0.0.1:8100", "http://demo-api:8000"])("relaie vers %s avec la campagne stub", async (apiUrl) => {
    vi.stubEnv("GROUNDTRUTH_API_INTERNAL_URL", apiUrl);
    fetchMock.mockResolvedValueOnce(Response.json({ id: "fixture" }));
    const response = await sendJury();
    expect(response.status).toBe(200);
    const [url, options] = fetchMock.mock.calls[0]!;
    expect(String(url)).toBe(`${apiUrl}/runs`);
    expect(JSON.parse(String(options!.body))).toMatchObject({ pack: "support-rag", baseline: "targets/stub-v1.yaml", request_id: requestId });
  });

  it("refuse une API qui n’est pas isolée", async () => {
    vi.stubEnv("GROUNDTRUTH_API_INTERNAL_URL", "http://api:8000");
    const response = await sendJury();
    expect(response.status).toBe(503);
    expect(fetchMock).not.toHaveBeenCalled();
  });
});
