# ADR 0004: Deterministic stub provider in CI

**Status:** Accepted (2026-12-02)

## Context

CI runners have no GPU and no Ollama. A gate that depends on a live model would be slow and flaky.

## Decision

CI replays the packs with `targets/stub-v1.yaml`, a deterministic provider, and runs the injected-regression bench on it. Real-model runs are done locally and their reports are committed.

## Consequences

The gate is free and stable (393/393 stub repetitions pass; 10/10 injected regressions detected, 0 false positive). It proves the detector logic, not model quality, so both kinds of evidence are published.

## Evidence

- [`.github/workflows/`](../../.github/workflows/)
- [`docs/benchmarks/evaluations-finales/CLOTURE.md`](../../docs/benchmarks/evaluations-finales/CLOTURE.md)
