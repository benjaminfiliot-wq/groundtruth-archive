import { demoModeEnabled } from "@/lib/api";
import { juryCampaign, juryModeEnabled } from "@/lib/jury";

const writePaths = new Map([
  ["runs", "/runs"],
  ["reviews", "/reviews"],
  ["benchmarks", "/benchmarks"],
]);

export async function POST(request: Request, context: { params: Promise<{ resource: string }> }) {
  if (demoModeEnabled()) return Response.json({ detail: "Démo en lecture seule." }, { status: 405 });
  const { resource } = await context.params;
  const path = writePaths.get(resource);
  if (!path) return Response.json({ detail: "Écriture inconnue." }, { status: 404 });

  const requestUrl = new URL(request.url);
  const publicOrigin = process.env.GROUNDTRUTH_WRITE_ORIGIN ||
    `${requestUrl.protocol}//${request.headers.get("host") ?? requestUrl.host}`;
  if (request.headers.get("origin") !== publicOrigin) {
    return Response.json({ detail: "Origine refusée." }, { status: 403 });
  }
  const contentType = request.headers.get("content-type")?.split(";")[0]?.trim().toLowerCase();
  if (contentType !== "application/json") {
    return Response.json({ detail: "Une requête JSON est requise." }, { status: 415 });
  }

  const apiUrl = process.env.GROUNDTRUTH_API_INTERNAL_URL || "http://127.0.0.1:8100";
  const token = process.env.GROUNDTRUTH_API_TOKEN;
  const headers = new Headers({ "Content-Type": "application/json", Accept: "application/json" });
  if (token) headers.set("Authorization", `Bearer ${token}`);

  try {
    let body = await request.text();
    if (juryModeEnabled()) {
      if (resource !== "runs") return Response.json({ detail: "Seules les campagnes de test sont autorisées." }, { status: 405 });
      // API isolée : boucle locale (atelier jury) ou service `demo-api` du réseau privé Compose (profil demo).
      if (!/^http:\/\/(127\.0\.0\.1|demo-api):\d+$/.test(apiUrl)) {
        return Response.json({ detail: "API isolée requise." }, { status: 503 });
      }
      let requestId: unknown;
      try {
        requestId = JSON.parse(body)?.request_id;
      } catch {
        return Response.json({ detail: "JSON invalide." }, { status: 400 });
      }
      if (typeof requestId !== "string" || !/^[a-f0-9-]{36}$/.test(requestId)) {
        return Response.json({ detail: "Identifiant de lancement invalide." }, { status: 400 });
      }
      body = JSON.stringify({ ...juryCampaign, request_id: requestId });
    }
    const upstream = await fetch(new URL(path, apiUrl), {
      method: "POST",
      headers,
      body,
      cache: "no-store",
      redirect: "error",
      signal: AbortSignal.timeout(3500),
    });
    if (!upstream.ok) {
      return Response.json({ detail: "Écriture refusée par Groundtruth." }, { status: upstream.status });
    }
    return Response.json(await upstream.json(), { status: upstream.status });
  } catch {
    return Response.json({ detail: "API Groundtruth injoignable." }, { status: 502 });
  }
}
