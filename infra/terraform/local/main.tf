# Déploiement local de la pile Groundtruth avec le fournisseur Docker
# (kreuzwerker/docker), équivalent de docker-compose.yml en Terraform.
# Démo : `terraform apply` ; jamais exécuté automatiquement en CI (seuls
# `fmt -check` et `validate` tournent dans .github/workflows/ci.yml).

locals {
  repo_root = abspath("${path.module}/../../..")

  # Suivi (profil observability de docker-compose) : activé par var.observability_enabled.
  observability_count = var.observability_enabled ? 1 : 0
  observability_dir   = "${local.repo_root}/infra/observability"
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
    # Traces OTLP uniquement avec le suivi activé ; sinon rien n'est envoyé.
    var.observability_enabled ? ["OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4318"] : [],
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
    name = docker_network.groundtruth.name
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
    name = docker_network.groundtruth.name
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
