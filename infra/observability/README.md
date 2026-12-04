# Suivi : OpenTelemetry, Prometheus, Grafana

Contrat : `docs/ARCHITECTURE.md` § 12. Tout est local, aucune donnée ne quitte la machine.

| Brique | Rôle | Port local (modifiable) |
|---|---|---|
| API `GET /metrics` | métriques Prometheus (débit du modèle, latence, campagnes, décisions, cache) | `127.0.0.1:8100` |
| Collecteur OpenTelemetry | reçoit les traces OTLP (un span par appel de modèle) et les journalise | `127.0.0.1:4328` (`OTEL_HTTP_PORT`) |
| Prometheus | collecte `api:8000/metrics` toutes les 15 s | `127.0.0.1:9090` (`PROMETHEUS_PORT`) |
| Grafana | tableau « Groundtruth - K2 local », source de données provisionnée | `127.0.0.1:3002` (`GRAFANA_PORT`) |

## Démo de suivi (PowerShell)

Depuis la racine, dans un premier terminal. L’API utilise une base SQLite temporaire et écoute uniquement en local sur 8119. Ses endpoints de simulation répondent avec du texte et des vecteurs fictifs.

```powershell
uv run --project backend --python 3.12 --locked python infra/observability/demo-api.py
```

Dans un deuxième terminal, sur Docker Desktop, démarrer les deux services et vérifier que la cible a l’état `up` après un scrape. Grafana est en lecture seule anonyme pour cette démo, sur la boucle locale.

La surcharge réserve le réseau `<projet>_observability`. L’alias `prometheus` du datasource est résolu sur ce réseau privé. Pour migrer des conteneurs de démo déjà lancés sur le réseau partagé, ajouter `--force-recreate` à la commande `up` ci-dessous. Pour lancer une seconde instance en parallèle, choisir un autre nom de projet et des ports hôte libres avec `PROMETHEUS_PORT` et `GRAFANA_PORT`.

```powershell
docker compose -p groundtruth-suivi -f infra/docker-compose.yml -f infra/compose.suivi.yml up -d prometheus grafana
(Invoke-RestMethod http://127.0.0.1:9090/api/v1/targets).data.activeTargets |
    Select-Object scrapeUrl,health,lastError
```

Le 3 décembre, deux projets ont tourné en parallèle sur `groundtruth-suivi_observability` et `groundtruth-suivi-verif_observability`. Dans chaque Grafana, `getent hosts prometheus` a renvoyé uniquement l’IP du Prometheus du même projet. Le proxy Grafana `/api/datasources/proxy/uid/prometheus-groundtruth/api/v1/status/runtimeinfo` a renvoyé le même `startTime` que l’accès direct au Prometheus du projet, et une valeur distincte de celle de l’autre projet.

Une fois la cible disponible, envoyer les campagnes. Les deux premières utilisent uniquement les cibles stub (PASS et BLOCK). Les deux suivantes utilisent le serveur Ollama simulé pour exercer les appels de modèle, l’embedding et le cache Warmstart à froid puis à chaud.

```powershell
$api = 'http://127.0.0.1:8119'
foreach ($candidate in 'baseline','candidate','simulation','simulation') {
    $payload = @{pack='fictif'; baseline='baseline'; candidate=$candidate; repeats=1} | ConvertTo-Json
    $run = Invoke-RestMethod "$api/runs" -Method Post -ContentType 'application/json' -Body $payload
    do {
        Start-Sleep -Milliseconds 500
        $result = Invoke-RestMethod "$api/runs/$($run.id)"
    } while ($result.status -in 'queued','running')
    $result | Select-Object id,status,@{n='verdict';e={$_.verdict.decision}},@{n='cache';e={$_.verdict.cache}}
}
curl.exe -fsS "$api/metrics"
curl.exe -fsS http://127.0.0.1:9090/api/v1/rules
curl.exe -fsS http://127.0.0.1:3002/api/dashboards/uid/groundtruth-k2-local
```

Ouvrir [Groundtruth – K2 local](http://127.0.0.1:3002/d/groundtruth-k2-local). Les panneaux utilisent par défaut les quinze dernières minutes. Une série de débit, de latence ou de cache reste vide en l’absence d’observation. Le [relevé de l’API Grafana](../../docs/preuve-suivi-grafana.json) récapitule les valeurs numériques reçues par `POST /api/ds/query` pour chaque panneau. Il indique également les noms d’échantillons confrontés au texte réel de `GET /metrics`.

Les alertes sont visibles dans Prometheus, sous **Alerts**. La collecte est déclarée en panne après une minute. Un échec de campagne est signalé pendant les dix minutes qui suivent sa fin. L’attente d’un travail est signalée si l’âge du plus ancien travail dépasse quinze minutes pendant cinq minutes. Une campagne modèle longue peut justifier ce délai. Les règles évaluent l’état local dans Prometheus.

```powershell
docker exec groundtruth-suivi-prometheus-1 promtool check config /etc/prometheus/prometheus.yml
$f = (Resolve-Path infra/observability).Path
docker run --rm --entrypoint promtool --mount "type=bind,source=$f,target=/verification,readonly" prom/prometheus:v3.16.0 test rules /verification/groundtruth-alerts.test.yml
docker compose -p groundtruth-suivi -f infra/docker-compose.yml -f infra/compose.suivi.yml stop prometheus grafana
```

Arrêter ensuite l’API de démonstration dans son terminal avec Ctrl+C.

### Sondes Uptime Kuma

Après création de son compte administrateur, Benjamin peut ajouter des sondes **HTTP(s)** toutes les 60 secondes, avec un code attendu 200 pour l’API (`/health` et, pour vérifier la collecte, `/metrics`), la disponibilité Prometheus (`/-/ready`) et Grafana (`/api/health`). Depuis le conteneur Kuma sur Docker Desktop, utiliser `http://host.docker.internal:8119` pour l’API de démo, `http://host.docker.internal:8100` pour l’API de l’hôte, et les ports 9090 et 3002 pour Prometheus et Grafana. Pour la pile Compose standard, depuis son réseau partagé, les adresses de service sont aussi utilisables (`api:8000`, `prometheus:9090`, `grafana:3000`). Lancer **Tester** pour chaque sonde avant de l’enregistrer.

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
