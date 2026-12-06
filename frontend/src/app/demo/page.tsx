import { notFound } from "next/navigation";
import { demoModeEnabled } from "@/lib/api";
import { demoRun, featuredRunId } from "@/lib/demo";
import { juryModeEnabled } from "@/lib/jury";
import { Playground } from "./Playground";
import { RecordedReplay } from "./RecordedReplay";

export default function DemoPage() {
  if (demoModeEnabled()) {
    const recorded = demoRun(featuredRunId);
    const recordedDuration = recorded?.finished_at
      ? (Date.parse(recorded.finished_at) - Date.parse(recorded.created_at)) / 1000
      : null;
    return <Playground recordedRunId={featuredRunId} recordedDuration={recordedDuration} />;
  }
  if (juryModeEnabled()) return <RecordedReplay />;
  notFound();
}
