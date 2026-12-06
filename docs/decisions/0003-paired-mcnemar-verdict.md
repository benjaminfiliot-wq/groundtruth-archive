# ADR 0003: Paired McNemar exact test + business criticality

**Status:** Accepted (2026-12-01)

## Context

A raw pass-rate drop on 10–40 cases is mostly noise, and a global average hides the one case that matters (a wrong refund delay, a leaked phone number).

## Decision

Baseline and candidate run the same cases with repeats. A case passes when its pass rate reaches `min_case_pass_rate`. The exact one-sided McNemar test on regressed vs fixed cases gives a p-value. **BLOCK** when a critical case regresses or when the drop exceeds `max_pass_rate_drop` with p < `alpha`. **WARN** when cases regress without meeting a BLOCK rule. Otherwise **PASS**.

## Consequences

Verdicts are explainable and reproducible (seeded, cached). Small packs rarely reach significance, so criticality carries most BLOCKs. That is the intent: critical cases are business rules.

## Evidence

- [`backend/src/groundtruth/engine.py`](../../backend/src/groundtruth/engine.py)
- [`frontend/src/lib/verdict-engine.ts`](../../frontend/src/lib/verdict-engine.ts)
