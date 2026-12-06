# Example traces and how to produce your own

[`trace-example.json`](trace-example.json) shows what one campaign looks like as an OpenTelemetry trace: an API span, one `chat` span per model call (baseline and candidate, every repeat), `embeddings` spans for the guardrail, then the analyst agent. **The span names and attributes are the real schema** written by [`backend/src/groundtruth/telemetry.py`](../../backend/src/groundtruth/telemetry.py) (OpenTelemetry GenAI conventions). **All values are fictional.** The trace contains no hostname, no user and no secret. The packs themselves are fictional companies.

## Produce a trace yourself

Telemetry is **off by default**: nothing leaves the process unless `OTEL_EXPORTER_OTLP_ENDPOINT` is set.

1. Start a local collector that prints spans to its log:

   ```bash
   docker run --rm -p 4318:4318 otel/opentelemetry-collector:latest
   ```

2. Run a campaign against a real local model (needs Ollama and `ifm/k2-horizon:0.9b`). The `stub` provider makes no model call, so it emits no `chat` span:

   ```bash
   export OTEL_EXPORTER_OTLP_ENDPOINT=http://127.0.0.1:4318
   export OTEL_EXPORTER_OTLP_PROTOCOL=http/protobuf
   uv run --project backend --python 3.12 groundtruth compare --pack packs/support-rag \
     --baseline targets/k2-v1-09b.yaml --candidate targets/k2-v2-09b.yaml --repeats 1
   ```

3. To see the same trace as a tree with costs and latencies, point the endpoint to a self-hosted Langfuse instead. The production compose file ships one: `infra/compose.production-langfuse.yml`.

## Before sharing a trace

- Keep only fictional pack data. Never trace real customer conversations into a public file.
- Remove `server.address`, `url.full`, host names and any `*_HEADERS` value.
- Replace trace and span ids if they could be correlated with a private backend.
