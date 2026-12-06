# ADR 0001: Run everything locally, on CPU

**Status:** Accepted (2026-12-01)

## Context

Business test cases and model outputs can contain customer-like data. Teams adopting a regression gate on small hardware should not need a GPU, an API key or a cloud account.

## Decision

All models run through Ollama on the machine. No request leaves it unless `OTEL_EXPORTER_OTLP_ENDPOINT` is set explicitly. A deterministic `stub` provider covers CI and the demo.

## Consequences

Zero cost per run and no data egress. In exchange, small models only: K2 Horizon 0.9B generates at about 25 tok/s on CPU, which bounds campaign size (see ADR 0002).

## Evidence

- [`docs/BENCHMARKS.md`](../../docs/BENCHMARKS.md)
- [`backend/src/groundtruth/providers.py`](../../backend/src/groundtruth/providers.py)
