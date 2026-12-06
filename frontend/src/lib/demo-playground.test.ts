import { describe, expect, it } from "vitest";
import { detectionSummary, evaluateScenario, recordedBenchmark, scenarios } from "./demo-playground";

describe("Rejeu des campagnes enregistrées", () => {
  it.each(scenarios)("retrouve le verdict de $id", (scenario) => {
    const verdict = evaluateScenario(scenario);
    expect(verdict.decision).toBe(scenario.verdict_reel);
    expect(verdict.cases.map(({ status }) => status)).toEqual(scenario.cas.map(({ status }) => status));
  });

  it("injecte un échec uniquement côté candidate", () => {
    const neutral = scenarios.find(({ id }) => id === "mutation-espace-final")!;
    const critical = neutral.cas.find(({ critical }) => critical)!;
    const before = evaluateScenario(neutral);
    const after = evaluateScenario(neutral, new Set([critical.case_id]));
    expect(after.baseline_pass_rate).toBe(before.baseline_pass_rate);
    expect(after.critical_regressed).toBe(1);
    expect(after.decision).toBe("BLOCK");
  });

  it("retrouve les métriques publiées sur le banc K2 complet", () => {
    const full = detectionSummary(3);
    expect(full.recall).toBeCloseTo(recordedBenchmark.rappel);
    expect(full.precision).toBe(recordedBenchmark.precision);
    expect(full.falsePositives).toBe(recordedBenchmark.fp);
    expect(Math.abs(full.meanSeconds! - recordedBenchmark.temps_detection_moyen_s)).toBeLessThan(0.1);
    expect(detectionSummary(0).recall).toBeNull();
  });
});
