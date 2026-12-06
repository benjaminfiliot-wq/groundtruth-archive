# ADR 0002: K2 Horizon 0.9B for every model role

**Status:** Accepted (2026-12-03)

## Context

Measured on the same CPU: 3.7B q8 5.9 tok/s, 3.7B q4 9.9 tok/s, 0.9B 25.5 tok/s. A q8 → q4 campaign stayed stuck for more than three hours.

## Decision

K2 Horizon 0.9B is used for the tested assistant, the judge, the analyst and the test designer. The historical q4 → 0.9B campaign is kept as evidence (BLOCK, 87.5 % → 62.5 %).

## Consequences

Campaigns finish in about a minute (80.6 s cold, 3.5 s with the Warmstart cache). The 0.9B judge is not reliable enough to block on its own (ADR 0005).

## Evidence

- [`docs/BENCHMARKS.md#décision-du-03122026-vers-15-h-30`](../../docs/BENCHMARKS.md#décision-du-03122026-vers-15-h-30)
- [`reports/k2/q4-vs-09b/`](../../reports/k2/q4-vs-09b/)
