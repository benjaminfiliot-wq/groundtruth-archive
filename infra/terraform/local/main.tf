# Déploiement local de la pile Groundtruth avec le fournisseur Docker
# (kreuzwerker/docker), équivalent de docker-compose.yml en Terraform.
# Démo : `terraform apply` ; jamais exécuté automatiquement en CI (seuls
# `fmt -check` et `validate` tournent dans .github/workflows/ci.yml).

locals {
  repo_root = abspath("${path.module}/../../..")

  # Suivi (profil observability de docker-compose) : activé par var.observability_enabled.
  observability_count = var.observability_enabled ? 1 : 0
  observability_dir   = "${local.repo_root}/infra/observability"

  # Phase 3 (profils compose postgres, qdrant, langfuse, ops, backup) : un compteur par variable.
  infra_dir      = "${local.repo_root}/infra"
  postgres_count = var.postgres_enabled ? 1 : 0
  qdrant_count   = var.qdrant_enabled ? 1 : 0
  langfuse_count = var.langfuse_enabled ? 1 : 0
  ops_count      = var.ops_enabled ? 1 : 0
  backup_count   = var.backup_enabled ? 1 : 0

  # Point de terminaison OTLP de l'API : valeur explicite, sinon suivi, sinon Langfuse, sinon rien.
  otlp_endpoint = (
    var.otel_exporter_otlp_endpoint != "" ? var.otel_exporter_otlp_endpoint :
    var.observability_enabled ? "http://otel-collector:4318" :
    var.langfuse_enabled ? "http://otel-langfuse:4318" : ""
  )
}

resource "docker_network" "groundtruth" {
  name = "groundtruth-tf"
}

resource "docker_volume" "api_data" {
  name = "groundtruth-tf-api-data"
}

resource "docker_volume" "ollama_data" {
  name = "groundtruth-tf-ollama-data"
}

resource "docker_volume" "webhook_data" {
  name = "groundtruth-tf-webhook-data"
}

resource "docker_volume" "prometheus_data" {
  count = local.observability_count
  name  = "groundtruth-tf-prometheus-data"
}

resource "docker_volume" "grafana_data" {
  count = local.observability_count
  name  = "groundtruth-tf-grafana-data"
}

# --- Images construites localement (mêmes Dockerfiles que docker-compose) ---

resource "docker_image" "api" {
  name = "groundtruth-api:tf-local"
  build {
    context    = local.repo_root
    dockerfile = "infra/docker/backend.Dockerfile"
  }
}

resource "docker_image" "frontend" {
  name = "groundtruth-frontend:tf-local"
  build {
    context    = local.repo_root
    dockerfile = "infra/docker/frontend.Dockerfile"
  }
}

resource "docker_image" "webhook" {
  name = "groundtruth-webhook-test:tf-local"
  build {
    context = "${local.repo_root}/infra/docker/webhook"
  }
}

resource "docker_image" "ollama" {
  name         = "ollama/ollama:${var.ollama_image_tag}"
  keep_locally = true
}

resource "docker_image" "otel_collector" {
  count        = local.observability_count
  name         = "otel/opentelemetry-collector:${var.otel_collector_image_tag}"
  keep_locally = true
}

resource "docker_image" "prometheus" {
  count        = local.observability_count
  name         = "prom/prometheus:${var.prometheus_image_tag}"
  keep_locally = true
}

resource "docker_image" "grafana" {
  count        = local.observability_count
  name         = "grafana/grafana:${var.grafana_image_tag}"
  keep_locally = true
}

# --- Conteneurs ---

resource "docker_container" "api" {
  name  = "groundtruth-tf-api"
  image = docker_image.api.image_id

  env = concat(
    [
      "GROUNDTRUTH_DB=${var.groundtruth_db}",
      "OLLAMA_BASE_URL=http://groundtruth-tf-ollama:11434",
      "GROUNDTRUTH_WEBHOOKS=http://groundtruth-tf-webhook:8910/webhook",
    ],
    # Traces OTLP uniquement avec un point de terminaison (suivi, Langfuse ou explicite) ; sinon rien n'est envoyé.
    local.otlp_endpoint != "" ? ["OTEL_EXPORTER_OTLP_ENDPOINT=${local.otlp_endpoint}"] : [],
    # Stockage Postgres et Qdrant : seulement si une URL est fournie (sinon SQLite et index mémoire).
    var.groundtruth_database_url != "" ? ["GROUNDTRUTH_DATABASE_URL=${var.groundtruth_database_url}"] : [],
    var.groundtruth_qdrant_url != "" ? ["GROUNDTRUTH_QDRANT_URL=${var.groundtruth_qdrant_url}"] : [],
  )

  ports {
    internal = 8000
    external = var.api_port
    ip       = "127.0.0.1"
  }

  networks_advanced {
    name    = docker_network.groundtruth.name
    aliases = ["api"]
  }

  volumes {
    volume_name    = docker_volume.api_data.name
    container_path = "/data"
  }

  volumes {
    host_path      = "${local.repo_root}/packs"
    container_path = "/app/packs"
    read_only      = true
  }

  volumes {
    host_path      = "${local.repo_root}/targets"
    container_path = "/app/targets"
    read_only      = true
  }
}

resource "docker_container" "frontend" {
  name  = "groundtruth-tf-frontend"
  image = docker_image.frontend.image_id

  env = [
    "NEXT_PUBLIC_GROUNDTRUTH_API=http://127.0.0.1:${var.api_port}",
  ]

  ports {
    internal = 3000
    external = var.frontend_port
    ip       = "127.0.0.1"
  }

  networks_advanced {
    name    = docker_network.groundtruth.name
    aliases = ["frontend"]
  }

  depends_on = [docker_container.api]
}

resource "docker_container" "webhook" {
  name  = "groundtruth-tf-webhook"
  image = docker_image.webhook.image_id

  ports {
    internal = 8910
    external = var.webhook_port
    ip       = "127.0.0.1"
  }

  networks_advanced {
    name = docker_network.groundtruth.name
  }

  volumes {
    volume_name    = docker_volume.webhook_data.name
    container_path = "/data"
  }
}

resource "docker_container" "ollama" {
  name  = "groundtruth-tf-ollama"
  image = docker_image.ollama.image_id

  ports {
    internal = 11434
    external = var.ollama_port
    ip       = "127.0.0.1"
  }

  networks_advanced {
    name = docker_network.groundtruth.name
  }

  volumes {
    volume_name    = docker_volume.ollama_data.name
    container_path = "/root/.ollama"
  }

  # Réservation GPU : le provider kreuzwerker/docker expose les capacités
  # NVIDIA via gpus = "all" (équivalent des "device reservations" de
  # docker-compose), activée uniquement quand var.ollama_gpu = true.
  gpus = var.ollama_gpu ? "all" : null
}

# --- Suivi : collecteur OpenTelemetry, Prometheus, Grafana (mêmes fichiers que docker-compose) ---
# Les alias réseau reprennent les noms de services de docker-compose : les fichiers de
# infra/observability/ (prometheus.yml, source de données Grafana) servent tels quels.

resource "docker_container" "otel_collector" {
  count   = local.observability_count
  name    = "groundtruth-tf-otel-collector"
  image   = docker_image.otel_collector[0].image_id
  command = ["--config=/etc/otelcol/config.yaml"]

  ports {
    internal = 4318
    external = var.otel_http_port
    ip       = "127.0.0.1"
  }

  networks_advanced {
    name    = docker_network.groundtruth.name
    aliases = ["otel-collector"]
  }

  volumes {
    host_path      = "${local.observability_dir}/otel-collector.yaml"
    container_path = "/etc/otelcol/config.yaml"
    read_only      = true
  }
}

resource "docker_container" "prometheus" {
  count = local.observability_count
  name  = "groundtruth-tf-prometheus"
  image = docker_image.prometheus[0].image_id

  command = [
    "--config.file=/etc/prometheus/prometheus.yml",
    "--storage.tsdb.path=/prometheus",
    "--storage.tsdb.retention.time=15d",
  ]

  ports {
    internal = 9090
    external = var.prometheus_port
    ip       = "127.0.0.1"
  }

  networks_advanced {
    name    = docker_network.groundtruth.name
    aliases = ["prometheus"]
  }

  volumes {
    volume_name    = docker_volume.prometheus_data[0].name
    container_path = "/prometheus"
  }

  volumes {
    host_path      = "${local.observability_dir}/prometheus.yml"
    container_path = "/etc/prometheus/prometheus.yml"
    read_only      = true
  }
}

resource "docker_container" "grafana" {
  count = local.observability_count
  name  = "groundtruth-tf-grafana"
  image = docker_image.grafana[0].image_id

  env = [
    "GF_SECURITY_ADMIN_PASSWORD=${var.grafana_admin_password}",
    "GF_ANALYTICS_REPORTING_ENABLED=false",
    "GF_ANALYTICS_CHECK_FOR_UPDATES=false",
  ]

  ports {
    internal = 3000
    external = var.grafana_port
    ip       = "127.0.0.1"
  }

  networks_advanced {
    name    = docker_network.groundtruth.name
    aliases = ["grafana"]
  }

  volumes {
    volume_name    = docker_volume.grafana_data[0].name
    container_path = "/var/lib/grafana"
  }

  volumes {
    host_path      = "${local.observability_dir}/grafana/provisioning"
    container_path = "/etc/grafana/provisioning"
    read_only      = true
  }

  volumes {
    host_path      = "${local.observability_dir}/grafana/dashboards"
    container_path = "/etc/grafana/dashboards"
    read_only      = true
  }

  depends_on = [docker_container.prometheus]
}

# --- Phase 3 : profils postgres, qdrant, langfuse, ops, backup (mêmes fichiers et versions que docker-compose) ---
# Les alias réseau reprennent les noms de services de docker-compose (postgres, qdrant, langfuse-web, ...).

# Profil postgres : Postgres + pgvector, extension `vector` activée à l'initialisation.

resource "docker_volume" "postgres_data" {
  count = local.postgres_count
  name  = "groundtruth-tf-postgres-data"
}

resource "docker_image" "postgres" {
  count        = local.postgres_count
  name         = "pgvector/pgvector:${var.postgres_image_tag}"
  keep_locally = true
}

resource "docker_container" "postgres" {
  count = local.postgres_count
  name  = "groundtruth-tf-postgres"
  image = docker_image.postgres[0].image_id

  env = [
    "POSTGRES_USER=${var.postgres_user}",
    "POSTGRES_PASSWORD=${var.postgres_password}",
    "POSTGRES_DB=${var.postgres_db}",
  ]

  ports {
    internal = 5432
    external = var.postgres_port
    ip       = "127.0.0.1"
  }

  networks_advanced {
    name    = docker_network.groundtruth.name
    aliases = ["postgres"]
  }

  volumes {
    volume_name    = docker_volume.postgres_data[0].name
    container_path = "/var/lib/postgresql/data"
  }

  volumes {
    host_path      = "${local.infra_dir}/postgres/init"
    container_path = "/docker-entrypoint-initdb.d"
    read_only      = true
  }

  healthcheck {
    test     = ["CMD-SHELL", "pg_isready -U $${POSTGRES_USER} -d $${POSTGRES_DB}"]
    interval = "5s"
    timeout  = "5s"
    retries  = 10
  }
}

# Profil qdrant : base vectorielle.

resource "docker_volume" "qdrant_data" {
  count = local.qdrant_count
  name  = "groundtruth-tf-qdrant-data"
}

resource "docker_image" "qdrant" {
  count        = local.qdrant_count
  name         = "qdrant/qdrant:${var.qdrant_image_tag}"
  keep_locally = true
}

resource "docker_container" "qdrant" {
  count = local.qdrant_count
  name  = "groundtruth-tf-qdrant"
  image = docker_image.qdrant[0].image_id

  ports {
    internal = 6333
    external = var.qdrant_port
    ip       = "127.0.0.1"
  }

  networks_advanced {
    name    = docker_network.groundtruth.name
    aliases = ["qdrant"]
  }

  volumes {
    volume_name    = docker_volume.qdrant_data[0].name
    container_path = "/qdrant/storage"
  }

  healthcheck {
    test     = ["CMD-SHELL", "bash -c ':> /dev/tcp/127.0.0.1/6333'"]
    interval = "5s"
    timeout  = "5s"
    retries  = 10
  }
}

# Profil langfuse : Langfuse v3 (web, worker) + Postgres, ClickHouse, Redis, MinIO, et collecteur OTLP vers Langfuse.

resource "docker_volume" "langfuse_postgres_data" {
  count = local.langfuse_count
  name  = "groundtruth-tf-langfuse-postgres-data"
}

resource "docker_volume" "langfuse_clickhouse_data" {
  count = local.langfuse_count
  name  = "groundtruth-tf-langfuse-clickhouse-data"
}

resource "docker_volume" "langfuse_clickhouse_logs" {
  count = local.langfuse_count
  name  = "groundtruth-tf-langfuse-clickhouse-logs"
}

resource "docker_volume" "langfuse_minio_data" {
  count = local.langfuse_count
  name  = "groundtruth-tf-langfuse-minio-data"
}

resource "docker_volume" "langfuse_redis_data" {
  count = local.langfuse_count
  name  = "groundtruth-tf-langfuse-redis-data"
}

resource "docker_image" "langfuse_web" {
  count        = local.langfuse_count
  name         = "langfuse/langfuse:${var.langfuse_image_tag}"
  keep_locally = true
}

resource "docker_image" "langfuse_worker" {
  count        = local.langfuse_count
  name         = "langfuse/langfuse-worker:${var.langfuse_image_tag}"
  keep_locally = true
}

resource "docker_image" "langfuse_postgres" {
  count        = local.langfuse_count
  name         = "postgres:${var.langfuse_postgres_image_tag}"
  keep_locally = true
}

resource "docker_image" "langfuse_clickhouse" {
  count        = local.langfuse_count
  name         = "clickhouse/clickhouse-server:${var.langfuse_clickhouse_image_tag}"
  keep_locally = true
}

# Chainguard ne publie que `latest` gratuitement : image épinglée par empreinte (comme docker-compose).
resource "docker_image" "langfuse_minio" {
  count        = local.langfuse_count
  name         = "cgr.dev/chainguard/minio:latest@sha256:8cde9032435b9e5c99e2b19a72307e42ee733c8f7e00c918752a146564acae0e"
  keep_locally = true
}

resource "docker_image" "langfuse_redis" {
  count        = local.langfuse_count
  name         = "redis:${var.langfuse_redis_image_tag}"
  keep_locally = true
}

resource "docker_image" "otel_langfuse" {
  count        = local.langfuse_count
  name         = "otel/opentelemetry-collector-contrib:${var.otel_collector_contrib_image_tag}"
  keep_locally = true
}

locals {
  # Variables communes à langfuse-web et langfuse-worker (mêmes valeurs que docker-compose.yml).
  langfuse_env = [
    "NEXTAUTH_URL=http://localhost:${var.langfuse_port}",
    "DATABASE_URL=postgresql://langfuse:${var.langfuse_postgres_password}@langfuse-postgres:5432/langfuse",
    "SALT=${var.langfuse_salt}",
    "ENCRYPTION_KEY=${var.langfuse_encryption_key}",
    "TELEMETRY_ENABLED=false",
    "CLICKHOUSE_MIGRATION_URL=clickhouse://langfuse-clickhouse:9000",
    "CLICKHOUSE_URL=http://langfuse-clickhouse:8123",
    "CLICKHOUSE_USER=clickhouse",
    "CLICKHOUSE_PASSWORD=${var.langfuse_clickhouse_password}",
    "CLICKHOUSE_CLUSTER_ENABLED=false",
    "LANGFUSE_S3_EVENT_UPLOAD_BUCKET=langfuse",
    "LANGFUSE_S3_EVENT_UPLOAD_REGION=auto",
    "LANGFUSE_S3_EVENT_UPLOAD_ACCESS_KEY_ID=minio",
    "LANGFUSE_S3_EVENT_UPLOAD_SECRET_ACCESS_KEY=${var.langfuse_minio_password}",
    "LANGFUSE_S3_EVENT_UPLOAD_ENDPOINT=http://langfuse-minio:9000",
    "LANGFUSE_S3_EVENT_UPLOAD_FORCE_PATH_STYLE=true",
    "LANGFUSE_S3_EVENT_UPLOAD_PREFIX=events/",
    "LANGFUSE_S3_MEDIA_UPLOAD_BUCKET=langfuse",
    "LANGFUSE_S3_MEDIA_UPLOAD_REGION=auto",
    "LANGFUSE_S3_MEDIA_UPLOAD_ACCESS_KEY_ID=minio",
    "LANGFUSE_S3_MEDIA_UPLOAD_SECRET_ACCESS_KEY=${var.langfuse_minio_password}",
    "LANGFUSE_S3_MEDIA_UPLOAD_ENDPOINT=http://localhost:${var.langfuse_minio_port}",
    "LANGFUSE_S3_MEDIA_UPLOAD_FORCE_PATH_STYLE=true",
    "LANGFUSE_S3_MEDIA_UPLOAD_PREFIX=media/",
    "REDIS_HOST=langfuse-redis",
    "REDIS_PORT=6379",
    "REDIS_AUTH=${var.langfuse_redis_auth}",
    "REDIS_TLS_ENABLED=false",
  ]
}

resource "docker_container" "langfuse_postgres" {
  count = local.langfuse_count
  name  = "groundtruth-tf-langfuse-postgres"
  image = docker_image.langfuse_postgres[0].image_id

  env = [
    "POSTGRES_USER=langfuse",
    "POSTGRES_PASSWORD=${var.langfuse_postgres_password}",
    "POSTGRES_DB=langfuse",
    "TZ=UTC",
    "PGTZ=UTC",
  ]

  networks_advanced {
    name    = docker_network.groundtruth.name
    aliases = ["langfuse-postgres"]
  }

  volumes {
    volume_name    = docker_volume.langfuse_postgres_data[0].name
    container_path = "/var/lib/postgresql/data"
  }

  healthcheck {
    test     = ["CMD-SHELL", "pg_isready -U $${POSTGRES_USER} -d $${POSTGRES_DB}"]
    interval = "3s"
    timeout  = "3s"
    retries  = 10
  }
}

resource "docker_container" "langfuse_clickhouse" {
  count = local.langfuse_count
  name  = "groundtruth-tf-langfuse-clickhouse"
  image = docker_image.langfuse_clickhouse[0].image_id
  user  = "101:101"

  env = [
    "CLICKHOUSE_DB=default",
    "CLICKHOUSE_USER=clickhouse",
    "CLICKHOUSE_PASSWORD=${var.langfuse_clickhouse_password}",
  ]

  networks_advanced {
    name    = docker_network.groundtruth.name
    aliases = ["langfuse-clickhouse"]
  }

  volumes {
    volume_name    = docker_volume.langfuse_clickhouse_data[0].name
    container_path = "/var/lib/clickhouse"
  }

  volumes {
    volume_name    = docker_volume.langfuse_clickhouse_logs[0].name
    container_path = "/var/log/clickhouse-server"
  }

  healthcheck {
    test     = ["CMD-SHELL", "wget --no-verbose --tries=1 --spider http://localhost:8123/ping || exit 1"]
    interval = "5s"
    timeout  = "5s"
    retries  = 10
  }
}

resource "docker_container" "langfuse_minio" {
  count      = local.langfuse_count
  name       = "groundtruth-tf-langfuse-minio"
  image      = docker_image.langfuse_minio[0].image_id
  entrypoint = ["sh"]
  command    = ["-c", "mkdir -p /data/langfuse && minio server --address \":9000\" --console-address \":9001\" /data"]

  env = [
    "MINIO_ROOT_USER=minio",
    "MINIO_ROOT_PASSWORD=${var.langfuse_minio_password}",
  ]

  ports {
    internal = 9000
    external = var.langfuse_minio_port
    ip       = "127.0.0.1"
  }

  networks_advanced {
    name    = docker_network.groundtruth.name
    aliases = ["langfuse-minio"]
  }

  volumes {
    volume_name    = docker_volume.langfuse_minio_data[0].name
    container_path = "/data"
  }

  healthcheck {
    test     = ["CMD", "mc", "ready", "local"]
    interval = "3s"
    timeout  = "5s"
    retries  = 10
  }
}

resource "docker_container" "langfuse_redis" {
  count   = local.langfuse_count
  name    = "groundtruth-tf-langfuse-redis"
  image   = docker_image.langfuse_redis[0].image_id
  command = ["redis-server", "--requirepass", var.langfuse_redis_auth, "--maxmemory-policy", "noeviction"]

  env = ["REDIS_PASSWORD=${var.langfuse_redis_auth}"]

  networks_advanced {
    name    = docker_network.groundtruth.name
    aliases = ["langfuse-redis"]
  }

  volumes {
    volume_name    = docker_volume.langfuse_redis_data[0].name
    container_path = "/data"
  }

  healthcheck {
    test     = ["CMD-SHELL", "redis-cli -a \"$${REDIS_PASSWORD}\" --no-auth-warning ping | grep -q PONG"]
    interval = "3s"
    timeout  = "10s"
    retries  = 10
  }
}

resource "docker_container" "langfuse_web" {
  count = local.langfuse_count
  name  = "groundtruth-tf-langfuse-web"
  image = docker_image.langfuse_web[0].image_id

  env = concat(local.langfuse_env, [
    "NEXTAUTH_SECRET=${var.langfuse_nextauth_secret}",
    "LANGFUSE_INIT_ORG_ID=groundtruth",
    "LANGFUSE_INIT_ORG_NAME=Groundtruth",
    "LANGFUSE_INIT_PROJECT_ID=groundtruth",
    "LANGFUSE_INIT_PROJECT_NAME=Groundtruth",
    "LANGFUSE_INIT_PROJECT_PUBLIC_KEY=${var.langfuse_public_key}",
    "LANGFUSE_INIT_PROJECT_SECRET_KEY=${var.langfuse_secret_key}",
  ])

  ports {
    internal = 3000
    external = var.langfuse_port
    ip       = "127.0.0.1"
  }

  networks_advanced {
    name    = docker_network.groundtruth.name
    aliases = ["langfuse-web"]
  }

  lifecycle {
    precondition {
      condition     = var.langfuse_nextauth_secret != "" && var.langfuse_salt != "" && length(var.langfuse_encryption_key) == 64
      error_message = "Langfuse exige langfuse_nextauth_secret, langfuse_salt et langfuse_encryption_key (64 caractères hexadécimaux) : voir infra/langfuse/generer-secrets.sh."
    }
  }

  depends_on = [
    docker_container.langfuse_postgres,
    docker_container.langfuse_clickhouse,
    docker_container.langfuse_minio,
    docker_container.langfuse_redis,
  ]
}

resource "docker_container" "langfuse_worker" {
  count = local.langfuse_count
  name  = "groundtruth-tf-langfuse-worker"
  image = docker_image.langfuse_worker[0].image_id

  env = local.langfuse_env

  networks_advanced {
    name    = docker_network.groundtruth.name
    aliases = ["langfuse-worker"]
  }

  depends_on = [
    docker_container.langfuse_postgres,
    docker_container.langfuse_clickhouse,
    docker_container.langfuse_minio,
    docker_container.langfuse_redis,
  ]
}

# Export OTLP du § 12 vers Langfuse : clés lues dans l'environnement du conteneur, jamais dans le fichier.
resource "docker_container" "otel_langfuse" {
  count   = local.langfuse_count
  name    = "groundtruth-tf-otel-langfuse"
  image   = docker_image.otel_langfuse[0].image_id
  command = ["--config=/etc/otelcol/config.yaml"]

  env = [
    "LANGFUSE_PUBLIC_KEY=${var.langfuse_public_key}",
    "LANGFUSE_SECRET_KEY=${var.langfuse_secret_key}",
    "LANGFUSE_OTLP_ENDPOINT=http://langfuse-web:3000/api/public/otel",
  ]

  ports {
    internal = 4318
    external = var.otel_langfuse_port
    ip       = "127.0.0.1"
  }

  networks_advanced {
    name    = docker_network.groundtruth.name
    aliases = ["otel-langfuse"]
  }

  volumes {
    host_path      = "${local.infra_dir}/langfuse/otel-collector-langfuse.yaml"
    container_path = "/etc/otelcol/config.yaml"
    read_only      = true
  }

  depends_on = [docker_container.langfuse_web]
}

# Profil ops : Uptime Kuma + Caddy (proxy inverse HTTPS local devant frontend, API, Grafana, Uptime Kuma).

resource "docker_volume" "uptime_kuma_data" {
  count = local.ops_count
  name  = "groundtruth-tf-uptime-kuma-data"
}

resource "docker_volume" "caddy_data" {
  count = local.ops_count
  name  = "groundtruth-tf-caddy-data"
}

resource "docker_volume" "caddy_config" {
  count = local.ops_count
  name  = "groundtruth-tf-caddy-config"
}

resource "docker_image" "uptime_kuma" {
  count        = local.ops_count
  name         = "louislam/uptime-kuma:${var.uptime_kuma_image_tag}"
  keep_locally = true
}

resource "docker_image" "caddy" {
  count        = local.ops_count
  name         = "caddy:${var.caddy_image_tag}"
  keep_locally = true
}

resource "docker_container" "uptime_kuma" {
  count   = local.ops_count
  name    = "groundtruth-tf-uptime-kuma"
  image   = docker_image.uptime_kuma[0].image_id
  restart = "unless-stopped"

  ports {
    internal = 3001
    external = var.uptime_kuma_port
    ip       = "127.0.0.1"
  }

  networks_advanced {
    name    = docker_network.groundtruth.name
    aliases = ["uptime-kuma"]
  }

  volumes {
    volume_name    = docker_volume.uptime_kuma_data[0].name
    container_path = "/app/data"
  }
}

resource "docker_container" "caddy" {
  count   = local.ops_count
  name    = "groundtruth-tf-caddy"
  image   = docker_image.caddy[0].image_id
  restart = "unless-stopped"

  env = [
    "GT_DOMAIN=${var.gt_domain}",
    "GT_PUBLIC_ORIGIN=https://${var.gt_domain}:${var.caddy_https_port}",
  ]

  ports {
    internal = 80
    external = var.caddy_http_port
    ip       = "127.0.0.1"
  }

  ports {
    internal = 443
    external = var.caddy_https_port
    ip       = "127.0.0.1"
  }

  networks_advanced {
    name    = docker_network.groundtruth.name
    aliases = ["caddy"]
  }

  volumes {
    host_path      = "${local.infra_dir}/caddy/Caddyfile"
    container_path = "/etc/caddy/Caddyfile"
    read_only      = true
  }

  volumes {
    volume_name    = docker_volume.caddy_data[0].name
    container_path = "/data"
  }

  volumes {
    volume_name    = docker_volume.caddy_config[0].name
    container_path = "/config"
  }
}

# Profil backup : image de sauvegarde Restic ; un passage au `terraform apply`, puis à la demande
# (`docker start -a groundtruth-tf-backup`). Le conteneur s'arrête après chaque passage.

resource "docker_volume" "backup_repo" {
  count = local.backup_count
  name  = "groundtruth-tf-backup-repo"
}

resource "docker_image" "backup" {
  count = local.backup_count
  name  = "groundtruth-backup:tf-local"
  build {
    context = "${local.infra_dir}/backup"
  }
}

resource "docker_container" "backup" {
  count    = local.backup_count
  name     = "groundtruth-tf-backup"
  image    = docker_image.backup[0].image_id
  must_run = false
  restart  = "no"

  env = [
    "RESTIC_REPOSITORY=/repo",
    "RESTIC_PASSWORD=${var.restic_password}",
    "GROUNDTRUTH_DATABASE_URL=${var.groundtruth_database_url}",
    "GROUNDTRUTH_DATA_DIR=/data",
  ]

  networks_advanced {
    name = docker_network.groundtruth.name
  }

  volumes {
    volume_name    = docker_volume.api_data.name
    container_path = "/data"
    read_only      = true
  }

  volumes {
    volume_name    = docker_volume.backup_repo[0].name
    container_path = "/repo"
  }

  lifecycle {
    precondition {
      condition     = var.restic_password != ""
      error_message = "backup_enabled exige restic_password (mot de passe du dépôt Restic)."
    }
  }
}
