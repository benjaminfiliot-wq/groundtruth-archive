# 🧪 Groundtruth

**Catch quality regressions in agentic RAG systems before they ship**

Prompt or model change → replay business cases → detect → explain → gate the PR → alert

[![CI](https://github.com/benjaminfiliot-wq/groundtruth/actions/workflows/ci.yml/badge.svg)](.github/workflows/ci.yml)
[![Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.12-blue)](backend/pyproject.toml)
[![Node](https://img.shields.io/badge/Node-22-green)](frontend/package.json)

[Live demo](https://groundtruth-demo-asus.vercel.app/demo) · [Video](#video) · [Quickstart](#quickstart) · [Architecture](docs/ARCHITECTURE.md) · [Français](README.fr.md)

<a id="video"></a>

> Demo video placeholder.

## Why

A shorter prompt can turn a correct support answer, “30 days,” into “The documentation does not allow an answer.” The assistant remains responsive and can pass a smoke test. Groundtruth replays the same cases against the baseline and candidate so reviewers see the changes and get a release verdict.


## Comparison

> Rule used for this table: we only state what each tool is **built for** according to its own public documentation, and what Groundtruth **adds or does differently**. We do not claim a tool "cannot" do something. Several of these tools are complementary: Groundtruth itself uses **Ragas** metrics offline and sends its traces to **Langfuse**.

### Eval tools answer "is this output good?". Groundtruth answers "did this change make my agentic RAG worse, and should the PR merge?"

| Tool | Built for (per its docs) | Where Groundtruth differs |
|---|---|---|
| [Promptfoo](https://www.promptfoo.dev/docs/intro/) | Prompt/model test matrices with assertions, red-teaming, CLI + CI | Paired **baseline vs candidate** on the same business cases, repeated runs, **McNemar exact test** + business **criticality** → PASS / WARN / BLOCK, not a per-assertion pass rate |
| [DeepEval](https://deepeval.com/docs/getting-started) | Pytest-style LLM unit tests with LLM-as-judge metrics | The LLM judge is **measured** (83.3 % on a frozen set) and, being under the 85 % bar, **never blocks on its own**: deterministic checks + statistics decide, the judge goes to human review |
| [Ragas](https://docs.ragas.io/) | RAG quality metrics (faithfulness, answer relevancy, context precision…) | Used **inside** Groundtruth as an offline, non-blocking signal; the gate itself relies on paired statistics, because small local judges are too noisy to block |
| [Langfuse](https://langfuse.com/docs) / [LangSmith](https://docs.smith.langchain.com/) | Tracing, datasets, evaluations, prompt management | Groundtruth **ships traces to Langfuse** (OTel) and adds what happens next: verdict, root-cause agents, CI gate, alert |
| [Tracely](https://github.com/jwuthri-cloud/Tracely-ai) | Turning production trace failures into regression tests, CI gate, alerts | Same loop philosophy; Groundtruth starts **before production** from curated business packs, adds the paired statistical verdict and a **watcher** that fingerprints prompt + model digest |
| [reg-suit](https://github.com/reg-viz/reg-suit) | Visual regression testing of screenshots, CI reports | Same idea (compare before/after, report in CI), applied to **LLM answers** instead of pixels |

### What you get that is hard to find in one box

1. **A verdict with a p-value, not a vibe.** Paired McNemar exact test on repeated runs; a critical case that regresses blocks regardless of the p-value.
2. **Agentic analysis.** LangGraph agents (guardrail → judge → analyst → test designer → reporter) explain *why* it regressed, using RAG over past failures, and propose new test cases.
3. **Automatic trigger.** The watcher detects a prompt edit or a new model digest and launches the campaign itself.
4. **Runs 100 % locally, on CPU.** K2 Horizon 0.9B + Qwen3-Embedding 0.6B through Ollama; no API key, no data leaves the machine. A `stub` provider makes CI deterministic and free.
5. **Honest about itself.** The detector is benchmarked with injected regressions (recall, precision, false positives, time to detection), and its limits are published.

## The loop in five steps

1. **Define business cases.** The pack pairs questions with evidence, checks, and business criticality. [`support-rag`](packs/support-rag/README.md)
2. **Replay both versions.** Compare outputs and checks case by case, with repeated runs.
3. **Read the verdict.** McNemar’s exact test measures the paired change. A critical regression can block on its own. **PASS / WARN / BLOCK**
4. **Investigate the cause.** LangGraph orchestrates the assistant roles. The analyst can retrieve past failures and suggest hypotheses to verify.
5. **Enforce the verdict.** The CI gate blocks the PR on BLOCK. When configured, n8n routes WARN and BLOCK alerts.

## Architecture

An agentic RAG system can select a source, reformulate a query, retry retrieval, or abstain. The support pack measures answering and abstention against supplied passages, including conflicting and missing evidence.

```mermaid
flowchart LR
  subgraph RAG[Agentic RAG]
    Query --> Router --> Retrieval --> Evidence{Evidence?}
    Evidence -- Retry --> Router
    Evidence --> Answer[Answer or abstain]
  end
  subgraph GT[Groundtruth]
    API[FastAPI] --> Compare[Paired evaluation]
    Compare --> DB[(SQLite / Postgres)]
    Compare --> Graph[LangGraph agents]
    Graph --> History[(Qdrant + Qwen3-Embedding)]
    Graph --> K2[K2 Horizon 0.9B / Ollama]
    Compare --> CI[CI gate]
    Compare --> N8N[n8n alerts]
    Graph --> OTel[OpenTelemetry / Langfuse]
    API --> Metrics[Prometheus / Grafana]
    Caddy --> API
    Kuma --> Caddy
    DB --> Restic
  end
  Compare --> Query
```

[Architecture contract](docs/ARCHITECTURE.md)


## Results before and after

> Every number below comes from a recorded run of this repository. Packs are fictional; no personal data. Real-model runs use **K2 Horizon 0.9B** through Ollama, on CPU only.

### The problem, measured

The “Without Groundtruth” column illustrates what could happen without the gate. The measured runs are in the “With Groundtruth” column.

| Change shipped to the agentic RAG assistant | Without Groundtruth | With Groundtruth | Source |
|---|---|---|---|
| System prompt shortened (`k2-v1-09b` → `k2-v2-09b`, pack `support-rag`) | Ships. The app still answers; the critical "30 days" answer silently becomes "The documentation does not allow an answer." | **BLOCK** in **80.6 s**: pass rate 80 % → 70 %, **2 critical cases regressed** (`archive`, `hors-ligne`), analyst agent points at the shortened prompt | [Cold run](docs/BENCHMARKS.md#cache-warmstart-sur-k2-réel) · [Recorded campaign `9fc2e78c`](docs/ARCHITECTURE.md#14-état) |
| Model swap K2 3.7B q4 → 0.9B (pack `artisans-btp`) | Ships; the faster model looks fine on a smoke test | **BLOCK**: 87.5 % → 62.5 %, 6 cases regressed incl. critical `rep-prospect-pii` | `docs/BENCHMARKS.md` line 71 |
| Model swap K2 3.7B q4 → 0.9B (pack `industrie-logistique`) | Ships | **BLOCK**: 77.8 % → 55.6 %, critical `email-reclamation` regressed | `docs/BENCHMARKS.md` line 73 |
| Model swap K2 3.7B q4 → 0.9B (pack `clinique-esthetique`) | Ships | **WARN**: 90 % → 60 %, no critical case; McNemar p = 0.125 → human review, not a hard block | `docs/BENCHMARKS.md` line 72 |
| Prompt edited on disk, nobody runs the tests | Nobody notices | The **watcher** fingerprints prompt + Ollama model digest every 5 min and launched campaign `bf2814a8` on its own (47 s, PASS, 25 Langfuse observations) | `CHANGELOG.md` (Unreleased), PR #59 |

### Detector quality (is Groundtruth itself trustworthy?)

| Metric | Injected-regression bench, stub provider, 4 packs | Injected-regression bench, **real K2 0.9B**, `support-rag` |
|---|---:|---:|
| Regressions injected / neutral changes | 10 / 5 | 3 / 1 |
| **Detection recall** | **100 %** (10/10: 9 BLOCK, 1 WARN) | **66.7 %** (2/3: `contexte-ignore`, `reponse-sans-source` caught; `top-k-reduit` passed) |
| **Detection precision** | **100 %** | **100 %** |
| **False positives** | **0** (5/5 neutral changes PASS) | **0** (`espace-final` PASS) |
| **Critical errors caught** | every injected critical regression → BLOCK | 2 BLOCK with critical cases named |
| **Time to detection** | seconds (no model) | **40.6 s** mean per mutation (206.8 s for the whole bench) |
| Source | [Offline bench](docs/benchmarks/evaluations-finales/CLOTURE.md#vérification-hors-ligne) | [K2 bench](docs/benchmarks/evaluations-finales/CLOTURE.md#banc-de-mutations-k2-réel--2-régressions-détectées-sur-3) · [Raw results](docs/benchmarks/evaluations-finales/cloture-bruts/mutations-k2.json) |

### Speed and honesty

| Measure | Before | After | Source |
|---|---:|---:|---|
| Re-running an unchanged campaign (Warmstart cache, real K2) | 80.6 s | **3.5 s** (identical case results and decision, cache counters changed) | [Warmstart cache measurements](docs/BENCHMARKS.md#cache-warmstart-sur-k2-réel) |
| Guardrail (rules + Qwen3-Embedding), validation set | — | precision **100 %**, recall **100 %** (16 inputs, 32 outputs; small set) | `docs/ARCHITECTURE.md` line 531 |
| LLM judge K2 0.9B (temperature 0) | — | precision **83.3 %**, recall **83.3 %**: **below the 85 % bar → judge verdicts always go to human review** | `CLOTURE.md` line 7 |

**Known limits, stated up front.** Real-model bench is small (one pack, 3 regressions): recall 66.7 % is not a general estimate. The 0.9B judge is not qualified, so it never blocks on its own. Ragas runs offline only (2 of 4 BLOCKs were false positives with the 0.9B judge).

## Everything in the box

| Component | Role |
|---|---|
| [FastAPI / CLI](backend/src/groundtruth) | Campaigns, paired checks, reports and reviews |
| [Next.js](frontend) | Dashboard, campaigns, human review and detector bench |
| [Packs et cibles](packs) · [Targets](targets) | Fictional business cases and versions to compare |
| [LangGraph](backend/src/groundtruth/agents.py) · [Qdrant](backend/src/groundtruth/retrieval.py) | Analysis and retrieval over past failures |
| [n8n](infra/n8n) · [OpenTelemetry](backend/src/groundtruth/telemetry.py) · [Observability](infra/observability) | Alerts, traces and metrics |
| [Compose](infra/docker-compose.yml) · [Caddy](infra/caddy) · [Restic](infra/backup) | Local services, TLS, monitoring and backup |

<a id="quickstart"></a>

## Quickstart

### Standalone demo

From a clone’s root, with Docker and Compose v2:

```console
docker compose --profile demo up -d --build --wait
```

Open the dashboard. PASS, WARN and BLOCK campaigns are already available, along with a recorded review, a critical case waiting for review, and a completed detector bench. The API exposes its routes in Swagger. The demo requires only Docker and Compose. [Dashboard](http://127.0.0.1:13000/) · [API](http://127.0.0.1:18100/docs)

Stop the demo and retain its fictional data:

```console
docker compose --profile demo down
```

### Deterministic CLI

Install uv and Python 3.12. This stub self-comparison returns PASS and prints its report.

```console
uv run --project backend --python 3.12 --locked groundtruth compare --pack packs/support-rag --baseline targets/stub-v1.yaml --candidate targets/stub-v1.yaml --repeats 1
```

### Local Ollama model

With the same prerequisites, start Ollama at its default address and compare two prompts on K2 Horizon 0.9B. The terminal prints the report. A BLOCK verdict exits with code 1.

```console
ollama pull ifm/k2-horizon:0.9b
uv run --project backend --python 3.12 --locked groundtruth compare --pack packs/support-rag --baseline targets/k2-v1-09b.yaml --candidate targets/k2-v2-09b.yaml --repeats 1 --workers 1
```

## Gate your PRs

Excerpt from the regression workflow. The job compares the base and PR stub targets using the merged packs. BLOCK or an error fails the GitHub check. [Workflow](.github/workflows/regression-gate.yml)

```yaml
        env:
          BASE_SHA: ${{ github.event.pull_request.base.sha }}
        run: uv run --project backend --locked python .github/ci/regression_gate.py "$BASE_SHA"
```

## Automatic trigger and alerts

The watcher compares the prompt fingerprint and Ollama digest and submits an idempotent campaign when either changes. Configured n8n workflows log PASS, surface WARN for review, and route BLOCK at high priority. [Watcher](backend/src/groundtruth/veilleur.py) · [Routing](infra/n8n/gt-routage.workflow.ts)

## Traces, metrics and decisions

OpenTelemetry traces campaigns and model calls. Prometheus exposes verdict, queue, and latency metrics. [Fictional trace](docs/examples/) · [ADR](docs/decisions/) · [Changelog](CHANGELOG.md)

## Repository map and configuration

Find the engine and API in `backend/`, the dashboard in `frontend/`, business cases in `packs/`, targets in `targets/`, and deployment files in `infra/`.

| Variable | Value or purpose |
|---|---|
| `GROUNDTRUTH_DEMO_WEB_PORT` / `GROUNDTRUTH_DEMO_API_PORT` | `13000` / `18100` |
| `OLLAMA_BASE_URL` | `http://localhost:11434` |
| `GROUNDTRUTH_DB` | SQLite database path |
| `GROUNDTRUTH_DATABASE_URL` / `GROUNDTRUTH_QDRANT_URL` | Optional Postgres and Qdrant services |
| `GROUNDTRUTH_EMBED_MODEL` | `qwen3-embedding:0.6b` |
| `GROUNDTRUTH_API_TOKEN` / `GROUNDTRUTH_WEBHOOKS` | Deployment-specific write authentication and alert destinations |

[Infrastructure configuration](infra/.env.example)

## Testing

The tests below use fictional data and run without Ollama or Postgres. Install Node.js 22 with npm in addition to the CLI prerequisites.

Fresh-clone verification recorded 342 backend passes and one skip, plus 111 frontend passes.

On Windows PowerShell, use the `npm.cmd` launcher shown below. On Linux and macOS, use `npm`.

```console
uv run --project backend --python 3.12 --locked --extra ragas pytest backend/tests -q -m "not ollama and not postgres"
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend test
```

[CI](.github/workflows/ci.yml) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [Apache-2.0](LICENSE) · [Notice](NOTICE)
