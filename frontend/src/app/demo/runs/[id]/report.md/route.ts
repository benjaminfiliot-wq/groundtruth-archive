import { demoModeEnabled } from "@/lib/api";
import { demoReport } from "@/lib/demo";
import { juryModeEnabled } from "@/lib/jury";

export async function GET(_request: Request, { params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const report = demoModeEnabled() || juryModeEnabled() ? demoReport(id) : undefined;
  if (!report) return new Response("Rapport introuvable.", { status: 404 });
  return new Response(report, {
    headers: { "Content-Type": "text/plain; charset=utf-8" },
  });
}
