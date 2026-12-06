# ADR 0006: Qwen3-Embedding 0.6B for retrieval and the guardrail

**Status:** Accepted (2026-12-04)

## Context

The guardrail and the failure-history RAG need embeddings. K2 alone as a guardrail scored 66.7 % precision and added false positives on abstentions.

## Decision

Rules + Qwen3-Embedding 0.6B guardrail (packaged profile, on by default), Qdrant for vectors, hybrid search tuned on a held-out set.

## Consequences

Guardrail validated at 100 % precision and recall on a small set (16 inputs, 32 outputs). A false positive is still possible outside that set: it goes to review and never blocks.

## Evidence

- [`docs/BENCHMARKS.md`](../../docs/BENCHMARKS.md)
- [`backend/src/groundtruth/embed_guard.py`](../../backend/src/groundtruth/embed_guard.py)
