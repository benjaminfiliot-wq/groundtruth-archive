# ADR 0008: Watcher: trigger on prompt or model digest change

**Status:** Accepted (2026-12-06)

## Context

People edit prompts or pull a new model tag without running anything. Ollama can change the weights behind the same tag.

## Decision

A scheduled watcher fingerprints each target (system prompt + Ollama model digest) every 5 minutes and launches a campaign only when the fingerprint changes. It has a deadline and an orphan-lock recovery, and it reserves the local model slot only when there is work to do.

## Consequences

Regressions are caught without anyone remembering to test. Proof: campaign `bf2814a8` was launched by the watcher alone (47 s, PASS).

## Evidence

- [`backend/src/groundtruth/veilleur.py`](../../backend/src/groundtruth/veilleur.py)
- [`backend/tests/test_veilleur.py`](../../backend/tests/test_veilleur.py)
