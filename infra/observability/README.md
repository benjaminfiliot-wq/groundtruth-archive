# Suivi : OpenTelemetry, Prometheus, Grafana

Contrat : `docs/ARCHITECTURE.md` § 12. Tout est local, aucune donnée ne quitte la machine.

| Brique | Rôle | Port local (modifiable) |
|---|---|---|
| API `GET /metrics` | métriques Prometheus (débit du modèle, latence, campagnes, décisions, cache) | `127.0.0.1:8100` |
| Collecteur OpenTelemetry | reçoit les traces OTLP (un span par appel de modèle) et les journalise | `127.0.0.1:4328` (`OTEL_HTTP_PORT`) |
| Prometheus | collecte `api:8000/metrics` toutes les 15 s | `127.0.0.1:9090` (`PROMETHEUS_PORT`) |
| Grafana | tableau « Groundtruth - K2 local », source de données provisionnée | `127.0.0.1:3002` (`GRAFANA_PORT`) |

## Lancer (Docker Compose)

```bash
cd infra
cp .env.example .env     # puis, dans .env :
#   COMPOSE_PROFILES=rocm,observability     (ou cpu / gpu ; Ollama déjà sur la machine : observability seul)
#   OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4318
docker compose up -d --build
# Grafana : http://127.0.0.1:3002 (admin / GRAFANA_ADMIN_PASSWORD, « admin » par défaut), tableau « Groundtruth - K2 local »
```

Sans `OTEL_EXPORTER_OTLP_ENDPOINT`, l'API n'exporte aucune trace ; les métriques `/metrics` sont servies dans tous les cas.
API lancée hors Docker : exporter `OTEL_EXPORTER_OTLP_ENDPOINT=http://127.0.0.1:4328` et remplacer la cible de
`prometheus.yml` par `host.docker.internal:8100`.

## Lancer (Terraform)

```bash
cd infra/terraform/local
terraform init
terraform apply -var observability_enabled=true   # démo locale, jamais lancé par la CI
```

## Vérifier sans Docker

```bash
uv run --project backend pytest backend/tests/test_telemetry.py backend/tests/test_observability_infra.py
```

## Vérifier la configuration avec Docker

```bash
docker compose -f infra/docker-compose.yml --profile observability config --quiet
docker run --rm --entrypoint promtool -v "$PWD/infra/observability/prometheus.yml:/p.yml:ro" prom/prometheus:v3.16.0 check config /p.yml
docker run --rm -v "$PWD/infra/observability/otel-collector.yaml:/c.yaml:ro" otel/opentelemetry-collector:0.166.0 validate --config=/c.yaml
```

## Envoyer aussi les traces à Langfuse

Profil compose `langfuse` (§ 13.4) : Langfuse v3 auto-hébergé et un collecteur `otel-langfuse` qui envoie les traces à `/api/public/otel`
avec les clés `LANGFUSE_PUBLIC_KEY` / `LANGFUSE_SECRET_KEY` lues dans l'environnement (jamais dans un fichier). L'API pointe dessus avec
`OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-langfuse:4318`. Voie directe sans collecteur (`OTEL_EXPORTER_OTLP_ENDPOINT` + `OTEL_EXPORTER_OTLP_HEADERS`),
secrets et démarrage : `infra/langfuse/README.md`.

## Métriques et attributs des spans

Histogrammes `groundtruth_model_tokens_per_second{model,phase}` (phase `lecture` = évaluation du prompt,
`ecriture` = génération), `groundtruth_model_call_seconds{model}`, `groundtruth_campaign_seconds{pack,target}` ;
compteurs `groundtruth_decisions_total{decision}`, `groundtruth_cache_hits_total`, `groundtruth_cache_misses_total`.

Les débits viennent de la réponse Ollama : `prompt_eval_count / prompt_eval_duration` et `eval_count / eval_duration`
(durées en nanosecondes). Un débit n'est pas calculé quand le compteur ou la durée vaut 0 (prompt entièrement en cache
côté Ollama). Attributs des spans : `gen_ai.system`, `gen_ai.operation.name`, `gen_ai.request.model`,
`gen_ai.usage.input_tokens` / `output_tokens` (et `prompt_tokens` / `completion_tokens`),
`groundtruth.prompt_eval_seconds`, `groundtruth.eval_seconds`, `groundtruth.load_seconds`,
`groundtruth.prompt_tokens_per_second`, `groundtruth.tokens_per_second`.
