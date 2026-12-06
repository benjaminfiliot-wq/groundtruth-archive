# Architecture decision records

Short records of the decisions that shape Groundtruth: context → decision → consequences, with evidence links. Format inspired by Michael Nygard's ADRs.

| # | Decision | Status |
|---|---|---|
| 0001 | [Run everything locally, on CPU](0001-local-first-cpu-only.md) | Accepted (2026-12-01) |
| 0002 | [K2 Horizon 0.9B for every model role](0002-k2-horizon-09b.md) | Accepted (2026-12-03) |
| 0003 | [Paired McNemar exact test + business criticality](0003-paired-mcnemar-verdict.md) | Accepted (2026-12-01) |
| 0004 | [Deterministic stub provider in CI](0004-stub-provider-in-ci.md) | Accepted (2026-12-02) |
| 0005 | [The LLM judge never blocks on its own](0005-judge-under-human-review.md) | Accepted (2026-12-04) |
| 0006 | [Qwen3-Embedding 0.6B for retrieval and the guardrail](0006-qwen3-embedding-guardrail.md) | Accepted (2026-12-04) |
| 0007 | [LangGraph agents explain, they do not decide](0007-langgraph-agents.md) | Accepted (2026-12-02) |
| 0008 | [Watcher: trigger on prompt or model digest change](0008-watcher-trigger.md) | Accepted (2026-12-06) |

History of changes: [`CHANGELOG.md`](../../CHANGELOG.md).
