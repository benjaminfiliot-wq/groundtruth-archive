# Déploiement local de la pile Groundtruth avec le fournisseur Docker
# (kreuzwerker/docker), équivalent de docker-compose.yml en Terraform.
# Démo : `terraform apply` ; jamais exécuté automatiquement en CI (seuls
# `fmt -check` et `validate` tournent dans .github/workflows/ci.yml).

locals {
  repo_root = abspath("${path.module}/../../..")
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

# --- Conteneurs ---

resource "docker_container" "api" {
  name  = "groundtruth-tf-api"
  image = docker_image.api.image_id

  env = [
    "GROUNDTRUTH_DB=${var.groundtruth_db}",
    "OLLAMA_BASE_URL=http://groundtruth-tf-ollama:11434",
    "GROUNDTRUTH_WEBHOOKS=http://groundtruth-tf-webhook:8910/webhook",
  ]

  ports {
    internal = 8000
    external = var.api_port
    ip       = "127.0.0.1"
  }

  networks_advanced {
    name = docker_network.groundtruth.name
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
