import { demoModeEnabled } from "@/lib/api";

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
    const upstream = await fetch(new URL(path, apiUrl), {
      method: "POST",
      headers,
      body: await request.text(),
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
