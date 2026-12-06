import { describe, expect, it } from "vitest";
import { computeVerdict, mcnemarExact, type EngineCaseInput, type EngineThresholds } from "./verdict-engine";
import parity from "./verdict-engine.parity.json";

/**
 * Les attentes de `verdict-engine.parity.json` sont produites par le vrai moteur Python
 * (`groundtruth.engine.compare`) sur 48 campagnes : 8 cas limites et 40 tirages aléatoires
 * (graine 7, seuils variés, répétitions en erreur). Le portage TypeScript doit les
 * reproduire à l'identique.
 */
interface Fixture {
  name: string;
  thresholds: EngineThresholds;
  cases: EngineCaseInput[];
  expected: {
    decision: string;
    reasons: string[];
    error_cases: number;
    compared_cases: number;
    baseline_pass_rate: number;
    candidate_pass_rate: number;
    delta: number;
    p_value: number;
    regressed: number;
    fixed: number;
    critical_regressed: number;
    flaky: number;
    statuses: Record<string, [string, boolean]>;
  };
}

describe("verdict-engine : parité avec le backend Python", () => {
  it.each((parity as unknown as Fixture[]).map((f) => [f.name, f] as const))("%s", (_name, fixture) => {
    const v = computeVerdict(fixture.cases, fixture.thresholds);
    const e = fixture.expected;
    expect(v.decision).toBe(e.decision);
    expect(v.reasons).toEqual(e.reasons);
    expect(v.error_cases).toBe(e.error_cases);
    expect(v.compared_cases).toBe(e.compared_cases);
    expect(v.regressed).toBe(e.regressed);
    expect(v.fixed).toBe(e.fixed);
    expect(v.critical_regressed).toBe(e.critical_regressed);
    expect(v.flaky).toBe(e.flaky);
    expect(v.baseline_pass_rate).toBeCloseTo(e.baseline_pass_rate, 12);
    expect(v.candidate_pass_rate).toBeCloseTo(e.candidate_pass_rate, 12);
    expect(v.delta).toBeCloseTo(e.delta, 12);
    expect(v.p_value).toBeCloseTo(e.p_value, 12);
    const statuses = Object.fromEntries(v.cases.map((c) => [c.case_id, [c.status, c.flaky]]));
    expect(statuses).toEqual(e.statuses);
  });
});

describe("mcnemarExact", () => {
  it("vaut 1 sans désaccord", () => expect(mcnemarExact(0, 0)).toBe(1));
  it("vaut 1/64 pour 6 régressions et 0 correction", () => expect(mcnemarExact(6, 0)).toBe(1 / 64));
  it("reproduit la campagne réelle 9fc2e78c (2 régressés, 1 corrigé)", () =>
    expect(mcnemarExact(2, 1)).toBe(0.5));
});
