# 🧪 Groundtruth

**Catch quality regressions in agentic RAG systems before they ship**

<a id="video"></a>

[![Groundtruth video preview showing the paired comparison and critical regression](docs/media/groundtruth-demo-preview.webp)](docs/media/groundtruth-demo.mp4)

[▶ Watch the 2:24 video (FR voice, EN subtitles)](docs/media/groundtruth-demo.mp4) · [English subtitles](docs/media/groundtruth-demo.en.srt) · [French subtitles](docs/media/groundtruth-demo.fr.srt) · [Poster](docs/media/poster.png)

Prompt or model change → replay business cases → detect → explain → gate the PR → alert

[![CI](https://github.com/benjaminfiliot-wq/groundtruth/actions/workflows/ci.yml/badge.svg)](.github/workflows/ci.yml)
[![Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.12-blue)](backend/pyproject.toml)
[![Node](https://img.shields.io/badge/Node-22-green)](frontend/package.json)

[Live demo](#online-demo) · [Video](#video) · [Quickstart](#quickstart) · [Architecture](docs/ARCHITECTURE.md) · [Français](README.fr.md)

[Five-step walkthrough](#the-loop) · [Write your first pack](#write-your-first-pack) · [Measured results](#results-before-and-after)

<img src=".github/assets/block-verdict.png" width="100%" alt="Support pack BLOCK verdict with a critical archive regression and a ten-point drop">

<sub>One of the stub campaigns provided by the Compose demo.</sub>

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

## The loop

These screenshots come from the fictional campaigns in the Compose demo. The five
steps show how a test case becomes a release decision and a review item.

### 1 · Define a business case

Start with a change users would notice. For Rivélo, a fictional spreadsheet application,
the answer to “How long can I restore an archived project?” must say **30 days**.
The case includes both the current help page and an outdated 7-day rule. The checks
can therefore tell which rule the assistant followed.

A pack groups related tasks, cases and checks. Mark a case critical when its regression
should stop a release, then record the reason in the case or pack documentation.
The support pack covers grounded answers, contradictory sources and questions with
missing evidence in a single suite. [Support pack](packs/support-rag/README.md)

<img src=".github/assets/support-pack.png" width="100%" alt="Support Rivélo pack showing tasks and the critical archive question">

The checked-in case starts with these four fields. The [pack walkthrough](#write-your-first-pack)
shows the full evidence and checks.

```yaml
- id: archive
  task: support_documentaire
  input: Combien de temps peut-on restaurer un projet archivé en version 2 ?
  reference: Une archive de projet peut être restaurée pendant 30 jours depuis Projets > Archives.
```

### 2 · Replay the baseline and candidate

Keep the pack fixed and point the two sides at versioned target definitions. A target records
the provider, prompts and options that determine the answer. Use repeated runs when the
provider can vary across calls.

Open a campaign and expand a regressed case. In the seeded BLOCK, the baseline includes
the 30-day answer. The candidate abstains even though the question has evidence. The
`contains_all` check marks the missing requirement. The dashboard keeps both outputs
alongside the check result so a reviewer can see the difference directly.

<img src=".github/assets/case-comparison.png" width="100%" alt="Archive regression showing the baseline answer and the candidate abstention side by side">

### 3 · Read the release verdict

Groundtruth counts paired regressions and fixes. McNemar’s exact test can block when the
pass-rate drop exceeds the configured tolerance and the p-value is below alpha. A regressed
critical case blocks when `block_on_critical` is enabled. Regressions that meet neither
blocking rule produce WARN. PASS indicates the gate found no blocking or warning condition.

The demo illustrates all three outcomes. PASS compares identical targets. WARN drops a
noncritical answer about the project trash. BLOCK drops the critical archive answer, so a
p-value of 0.5 still leads to a block. This excerpt comes from the BLOCK API response.

<img src=".github/assets/campaigns.png" width="100%" alt="Campaign list showing one PASS, one WARN and one BLOCK from the deterministic support pack">

```json
{
  "decision": "BLOCK",
  "reasons": ["cas critique régressé : archive"],
  "baseline_pass_rate": 1.0,
  "candidate_pass_rate": 0.9,
  "p_value": 0.5,
  "critical_regressed": 1
}
```

### 4 · Investigate the cause

Open **Analyse des causes** to connect the decision to affected cases and inspect the
candidate configuration diff. The seeded demo shows the deterministic fallback. In a
model-enabled deployment, LangGraph can group regressions, cite configuration changes and
retrieve similar failures through Qdrant. Verify suggested fixes by replaying the pack.

Keep the report and expected behavior with the change. When an LLM judge is involved,
Groundtruth can send the case to human review with both outputs. A reviewer can record a
label and note for calibration. The original automated verdict remains part of the campaign.

<img src=".github/assets/root-cause.png" width="100%" alt="Root-cause panel connecting the critical archive regression to a configuration change">

### 5 · Gate the PR and route the result

Run the regression job on the pull request. The workflow loads the exact base SHA and
evaluates the two stub targets with the merged packs. BLOCK or a command error fails
the GitHub check. Configure the check as required when it should gate merging.

Use the review queue to resolve ambiguous or regressed cases. With n8n configured,
BLOCK can trigger a high-priority notification, WARN can request review, and PASS can
be logged. The Compose demo shows the in-app queue with one pending archive case
and a recorded review for the WARN campaign.

<img src=".github/assets/human-review.png" width="100%" alt="Human review queue with the archive regression and the recorded WARN review">

```yaml
        env:
          BASE_SHA: ${{ github.event.pull_request.base.sha }}
        run: uv run --project backend --locked python .github/ci/regression_gate.py "$BASE_SHA"
```

[Regression workflow](.github/workflows/regression-gate.yml) · [Verdict routing](infra/n8n/gt-routage.workflow.ts)

### Inspect the detector itself

The bench changes one thing at a time: remove context, reduce the number of passages,
encourage answers without evidence, or add harmless whitespace. Each change has an expected
label, so the report can show detected regressions, misses and false alarms. The seeded
support bench uses stub outputs. The measured K2 bench below uses local generations and
exposes a missed mutation.

<img src=".github/assets/detector-bench.png" width="100%" alt="Detector benchmark with mutation labels, observed verdicts, precision and recall">

## Online demo

**[Open the online demo](https://groundtruth-demo-asus.vercel.app/demo)**: nothing to install, runs in your browser, about 2 minutes.

**The story.** Rivélo is a fictional documentation assistant built as an agentic RAG: it decides when to search, which passages to use, and abstains when the docs have no answer. A team is about to ship a change to it. Should the change merge?

**How to use it**

1. **Follow one question through the assistant.** “How long can I restore an archived project?” The correct answer is “30 days”.
2. **Pick a change.** Six scenarios: shortened system prompt, model 3.7B → 0.9B, ignoring the retrieved context, fewer retrieved passages, removing the abstention rule, and a neutral change (one extra space). Optional: open *Inject a regression* and tick cases to force the candidate to fail them.
3. **Launch Groundtruth.** It replays the pack’s ten business cases on the baseline and on the candidate, compares them case by case and computes the verdict.
4. **Read the result.** *Without Groundtruth*: the change ships silently. *With Groundtruth*: **BLOCK**, **PASS** or **WARN**, with the cases that regressed, the McNemar p-value, the *In plain words* summary, and a Markdown report to download. Try the shortened prompt (BLOCK: the critical “archive” case regressed) then the neutral change (PASS). Ticking a critical case on the neutral change turns it into BLOCK.

The **Detector bench** tab shows how reliable Groundtruth itself is: 10/10 injected regressions caught with 0 false positives on the deterministic bench, 100 % precision and 66.7 % recall on the real K2 0.9B bench.

**What is real and what is illustrative**

| Real | Illustrative (labelled in the page) |
|---|---|
| Per-case pass/fail outcomes, recorded from real K2 runs (prompt change: campaign `9fc2e78c`, 89.5 s, 80 % → 70 %, 2 critical cases) | Full answer texts the runs did not keep (“example, output not kept”) |
| The verdict: computed in your browser by an exact port of the Python engine (McNemar + criticality), checked against it by 51 parity tests | The OpenTelemetry trace, the n8n alert and the PR comment (“fictional example”) |
| Detector bench figures, from `docs/BENCHMARKS.md` | |

The online demo is read-only: it never calls a model, and every write returns HTTP 405. To run real campaigns, use the [Compose demo](#standalone-demo) (stub provider, no GPU) or a [local Ollama model](#local-ollama-model).

<details>
<summary>Explore the interactive replay in nine screenshots</summary>

<img src="docs/media/playground/04-verdict-block.png" width="100%" alt="Interactive replay showing the recorded K2 support regression from 80% to 70%">

- [RAG question and retrieved sources](docs/media/playground/01-assistant-rag.png)
- [Scenario selection](docs/media/playground/02-choix-scenario.png)
- [Campaign in progress](docs/media/playground/03-campagne-en-cours.png)
- [BLOCK verdict](docs/media/playground/04-verdict-block.png) · [PASS verdict](docs/media/playground/05-verdict-pass.png)
- [Detector bench](docs/media/playground/06-banc-detecteur.png)
- [Fictional trace](docs/media/playground/07-trace.png) · [Fictional n8n alert](docs/media/playground/08-alerte.png) · [Fictional PR comment](docs/media/playground/09-commentaire-pr.png)

</details>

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
| System prompt shortened (`k2-v1-09b` → `k2-v2-09b`, pack `support-rag`) | Ships. The app still answers; the critical "30 days" answer silently becomes "The documentation does not allow an answer." | **BLOCK** in **89.5 s** for the full campaign: 80 % → 70 %, **2 critical cases regressed** (`archive`, `hors-ligne`), analyst agent points at the shortened prompt | [Campaign `9fc2e78c` (17:53:20–17:54:50 UTC)](frontend/src/lib/demo-snapshot.json#L7-L10) |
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

**Every command below runs from the root of your clone.** Start there:

```bash
git clone https://github.com/benjaminfiliot-wq/groundtruth.git
cd groundtruth
```

The commands work as written in Bash, zsh and PowerShell. If you see `no configuration file provided` or ``Project directory `backend` does not exist``, you are not in the `groundtruth` folder: `cd` into it first.

### Standalone demo

Needs Docker and Compose v2 only (no GPU, no Ollama, no API key):

```bash
docker compose --profile demo up -d --build --wait
```

Open the dashboard. PASS, WARN and BLOCK campaigns are already available, along with a recorded review, a critical case waiting for review, and a completed detector bench. The API exposes its routes in Swagger. The demo requires only Docker and Compose. [Dashboard](http://127.0.0.1:13000/) · [API](http://127.0.0.1:18100/docs)

Stop the demo and retain its fictional data:

```bash
docker compose --profile demo down
```

### Deterministic CLI

Needs [uv](https://docs.astral.sh/uv/getting-started/installation/) (it downloads Python 3.12 itself). Still from the `groundtruth` folder, this stub self-comparison returns PASS and prints its report.

```bash
uv run --project backend --python 3.12 --locked groundtruth compare --pack packs/support-rag --baseline targets/stub-v1.yaml --candidate targets/stub-v1.yaml --repeats 1
```

### Local Ollama model

With the same prerequisites, start Ollama at its default address and compare two prompts on K2 Horizon 0.9B. The terminal prints the report. A BLOCK verdict exits with code 1.

```bash
ollama pull ifm/k2-horizon:0.9b
uv run --project backend --python 3.12 --locked groundtruth compare --pack packs/support-rag --baseline targets/k2-v1-09b.yaml --candidate targets/k2-v2-09b.yaml --repeats 1 --workers 1
```

## Write your first pack

Start with a task whose result can be checked. For example, answer a question about how
long a project can be restored. To adapt this to your project, use `support-rag` as a
template, give the new pack its own ID, and define the task, expected answer, evidence
and pass conditions. Use fictional data or examples prepared for evaluation.

### Organize the files

```text
packs/support-rag/
├── pack.yaml
├── cases/
│   └── support.yaml
├── corpus/
│   ├── journal.md
│   ├── preferences.md
│   ├── projets.md
│   └── tableaux.md
└── mutations.yaml
```

- [`pack.yaml`](packs/support-rag/pack.yaml) defines tasks and shared checks.
- [`cases/support.yaml`](packs/support-rag/cases/support.yaml) fixes inputs, answers, passages and case-level checks.
- [`corpus/`](packs/support-rag/corpus) contains the fictional source material. A case records which passages the model sees and in what order.
- [`mutations.yaml`](packs/support-rag/mutations.yaml) describes the expected regressions and neutral changes used by the detector bench.

### Describe the archive case

Here is the checked-in case. `input` is the question sent to the assistant. `reference`
records the expected answer. `context` gives the two passages in replay order.
`critical` records business impact. The case `checks` require “30 jours,” reject
“7 jours,” and define three Ragas metrics for offline evaluation.

```yaml
- id: archive
  task: support_documentaire
  input: Combien de temps peut-on restaurer un projet archivé en version 2 ?
  reference: Une archive de projet peut être restaurée pendant 30 jours depuis Projets > Archives.
  context:
  - Une archive de projet peut être restaurée pendant 30 jours depuis Projets > Archives.
  - 'Note archivée, version 1 : la restauration d''un projet était possible pendant 7 jours. Cette règle a été remplacée
    en version 2.'
  critical: true
  tags:
  - contradiction
  checks:
  - type: contains_all
    values:
    - 30 jours
  - type: not_contains
    values:
    - 7 jours
  - type: ragas_faithfulness
    min: 0.75
  - type: ragas_answer_relevancy
    min: 0.65
  - type: ragas_context_precision
    min: 0.45
```

For an unanswerable case, omit evidence that would answer the question and check for
an explicit abstention. For structured output, use a JSON check instead of matching a
whole sentence. Give each case a stable ID so reports and the review queue can link to it.

### Choose and validate targets

The [`targets/*.yaml`](targets) files define provider configuration separately from the
pack. Keep a stable baseline target. For a change under test, give the candidate its own
name and change one prompt, model or setting at a time. The [bundled stub](targets/stub-v1.yaml)
returns deterministic responses, and the [K2 target](targets/k2-v1-09b.yaml) uses Ollama
with the same cases.

From the repository root, validate the example pack and target first.

```bash
uv run --project backend --python 3.12 --locked groundtruth validate packs/support-rag
uv run --project backend --python 3.12 --locked groundtruth validate targets/stub-v1.yaml
```

Verification output

```text
Pack support-rag valide (10 cas, schéma v1)
Cible stub-v1 valide (fournisseur stub, schéma v1)
```

### Check the baseline, then test a change

First compare the baseline against itself. This verifies that the pack and target work
together and should yield PASS. Next, point `--candidate` at the versioned file you want
to evaluate. Keep the pack fixed so each case remains comparable across the two sides.

```bash
uv run --project backend --python 3.12 --locked groundtruth compare --pack packs/support-rag --baseline targets/stub-v1.yaml --candidate targets/stub-v1.yaml --repeats 1
```

Excerpt from the observed report

```text
# Verdict Groundtruth — PASS

- Référence : 100.0%
- Candidate : 100.0%
- Écart : +0.0 points
- McNemar unilatéral : p = 1
- Régressions : 0 (0 critiques)
```

Then open any changed case to read both outputs. If the check misses the actual
business requirement, update the case and replay it. See the [pack contract](docs/ARCHITECTURE.md)
for schema and verdict rules.

## Automatic trigger and alerts

The watcher compares the prompt fingerprint and Ollama digest and submits an idempotent campaign when either changes. Configured n8n workflows log PASS, surface WARN for review, and route BLOCK at high priority. [Watcher](backend/src/groundtruth/veilleur.py) · [Routing](infra/n8n/gt-routage.workflow.ts)

## Traces, metrics and decisions

OpenTelemetry traces campaigns and model calls. Prometheus exposes verdict, queue, and latency metrics. [Fictional trace](docs/examples/) · [ADR](docs/decisions/) · [Changelog](CHANGELOG.md)

## Repository map

| Directory | Contents |
|---|---|
| [`backend/`](backend) | Engine, CLI, FastAPI and Python tests |
| [`frontend/`](frontend) | Dashboard, review, bench, Vitest and Playwright tests |
| [`packs/`](packs) · [`targets/`](targets) | Fictional business contracts and configurations to compare |
| [`infra/`](infra) | Compose, Caddy, data stores, observability, n8n and backups |
| [`docs/`](docs) | Architecture, measurements, operations and decisions |

## Key environment variables

The demo profile sets its service environment in the root Compose file.
Outside that profile, the engine reads the process environment. The infrastructure sample
shows the settings for an isolated deployment. Set service URLs for your own environment.
[Demo Compose](compose.yaml) · [Infrastructure example](infra/.env.example)

| Variable | Default | Purpose |
|---|---|---|
| `GROUNDTRUTH_DEMO_WEB_PORT` | `13000` | Loopback port for the dashboard |
| `GROUNDTRUTH_DEMO_API_PORT` | `18100` | Loopback port for FastAPI |
| `NEXT_PUBLIC_GROUNDTRUTH_API` | `http://127.0.0.1:8100` | Browser API URL embedded at build time. Demo Compose uses its configured API port. |
| `GROUNDTRUTH_DB` | `data/groundtruth.db` | SQLite database. The demo places it in its Docker volume. |
| `GROUNDTRUTH_DATABASE_URL` | unset | Selects PostgreSQL in place of SQLite. |
| `GROUNDTRUTH_QDRANT_URL` | unset | Enables Qdrant vector retrieval. |
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Local model server. Stub comparisons run without model calls. |
| `GROUNDTRUTH_EMBED_MODEL` | `qwen3-embedding:0.6b` | Embedding model for retrieval and enabled guards. |
| `GROUNDTRUTH_AGENTS` | `auto` | Agent mode. Demo Compose uses `off` and keeps the deterministic fallback. |
| `GROUNDTRUTH_CORS_ORIGINS` | `http://localhost:3000,http://127.0.0.1:3000` | Browser origins allowed by FastAPI. Demo Compose sets the dashboard origin. |
| `GROUNDTRUTH_API_TOKEN` | unset | Bearer token for API writes when configured. |
| `GROUNDTRUTH_WEBHOOKS` | unset for the engine | Comma-separated destinations for WARN and BLOCK alerts. |
| `OTEL_EXPORTER_OTLP_ENDPOINT` | unset | Enables OTLP export to a configured collector. |

Set demo ports before starting. The API port is embedded in the dashboard build,
so launch with `--build` again after changing it. For a shared deployment, set the
write origin, token and collector in the deployment environment file.
[Architecture contract](docs/ARCHITECTURE.md) · [Operations](docs/EXPLOITATION.md)

## Testing

The tests below use fictional data and run without Ollama or Postgres. Install Node.js 22 with npm in addition to the CLI prerequisites.

Fresh-clone verification recorded 342 backend passes and one skip, plus 170 frontend passes.

```bash
uv run --project backend --python 3.12 --locked --extra ragas pytest backend/tests -q -m "not ollama and not postgres"
npm --prefix frontend ci
npm --prefix frontend test
```

[CI](.github/workflows/ci.yml) · [Jury workshop verification](docs/demo-vercel/atelier-local.md)

## Use it with your coding agent

Point your agent to [`AGENTS.md`](AGENTS.md), then give it the pack path, versions
to compare and expected business result. Ask it to reproduce the regression with
the stub or a recorded campaign, inspect the case checks and report what it ran.
Any contract change should update [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)
in the same commit.

## Contributing

Open an issue with the expected result and a minimal stub scenario. In the PR,
identify the pack and targets compared and include the relevant test results. For a new
case, include an example of a passing response and explain why the regression matters.
[Contribution guide](CONTRIBUTING.md)

## Security

Report a vulnerability through the private channel in the security policy. Include the
affected commit, impact and a minimal example using fictional data. Keep local
environment files outside the repository.
[Security policy](SECURITY.md)

## License

Groundtruth source code is licensed under Apache-2.0.
[License text](LICENSE) · [Notice](NOTICE)
