# ADR 0007: LangGraph agents explain, they do not decide

**Status:** Accepted (2026-12-02)

## Context

A BLOCK without a reason is ignored by developers. A free-form agent that decides the verdict cannot be audited.

## Decision

The verdict is computed first (ADR 0003). LangGraph then runs guardrail → judge → analyst → test designer → reporter. The analyst uses RAG over past failures to name a probable cause. The designer proposes new cases for human approval.

## Consequences

Every BLOCK comes with a cause and next steps. Agent output is advisory and traced, so a wrong analysis cannot change a verdict.

## Evidence

- [`backend/src/groundtruth/agents.py`](../../backend/src/groundtruth/agents.py)
