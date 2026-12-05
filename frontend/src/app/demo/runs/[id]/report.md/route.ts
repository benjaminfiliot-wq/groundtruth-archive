import { createHash } from "node:crypto";
import { demoModeEnabled } from "@/lib/api";
import { demoReport } from "@/lib/demo";
import snapshot from "@/lib/demo-snapshot.json";
import { juryModeEnabled } from "@/lib/jury";

const snapshotSha256 = createHash("sha256").update(JSON.stringify(snapshot)).digest("hex");

export async function GET(_request: Request, { params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const report = demoModeEnabled() || juryModeEnabled() ? demoReport(id) : undefined;
  if (!report) return new Response("Rapport introuvable.", { status: 404 });
  return new Response(report, {
    headers: {
      "Content-Type": "text/plain; charset=utf-8",
      "X-Groundtruth-Snapshot-SHA256": snapshotSha256,
    },
  });
}
