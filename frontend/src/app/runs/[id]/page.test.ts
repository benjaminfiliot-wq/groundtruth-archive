import { createElement } from "react";
import { renderToReadableStream } from "react-dom/server";
import { expect, it, vi } from "vitest";
import type { RunDetail } from "@/lib/types";
import { useApiData } from "@/lib/use-api-data";
import RunPage from "./page";

vi.mock("@/lib/use-api-data");

const failure = "Campagne interrompue avant le redémarrage de l'API";

it.each([failure, null, undefined])("affiche l'échec de la campagne avec la raison %s", async (reason) => {
  const run: RunDetail = {
    id: "campagne-fictive",
    status: "error",
    trigger: "manuel",
    pack: "fictif",
    baseline: "baseline",
    candidate: "candidate",
    created_at: "2026-01-01T10:00:00Z",
    finished_at: "2026-01-01T11:00:00Z",
    verdict: null,
    ...(reason !== undefined ? { failure_reason: reason } : {}),
  };
  vi.mocked(useApiData).mockReturnValue({ state: { phase: "ready", data: run, demo: false }, reload: vi.fn() });
  const stream = await renderToReadableStream(createElement(RunPage, { params: Promise.resolve({ id: run.id }) }));
  const html = await new Response(stream).text();

  expect(html).toContain("La campagne a échoué : aucun verdict disponible.");
  expect(html).not.toContain("le verdict apparaîtra à la fin");
  if (reason) {
    expect(html).toContain(`class="mt-2 block">${reason.replace("'", "&#x27;")}</span>`);
  } else {
    expect(html).not.toContain("Campagne interrompue");
  }
});
