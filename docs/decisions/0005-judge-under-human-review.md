# ADR 0005: The LLM judge never blocks on its own

**Status:** Accepted (2026-12-04)

## Context

K2 0.9B as a judge scored precision and recall of 83.3 % on a frozen, balanced set, under the 85 % qualification bar. Ragas with the same judge produced 2 false BLOCKs out of 4.

## Decision

Deterministic checks and statistics decide the verdict. Judge disagreements go to a human review queue. Ragas metrics are an offline, non-blocking signal.

## Consequences

No false BLOCK from a noisy judge. Humans review the borderline cases. A larger judge can be qualified later with the same protocol.

## Evidence

- [`docs/benchmarks/evaluations-finales/CLOTURE.md`](../../docs/benchmarks/evaluations-finales/CLOTURE.md)
- [`backend/src/groundtruth/agents.py`](../../backend/src/groundtruth/agents.py)
