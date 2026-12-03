variable "api_port" {
  description = "Port local exposé pour l'API FastAPI (127.0.0.1:api_port -> 8000)."
  type        = number
  default     = 8100
}

variable "frontend_port" {
  description = "Port local exposé pour le tableau de bord Next.js."
  type        = number
  default     = 3000
}

variable "webhook_port" {
  description = "Port local exposé pour le récepteur de webhook de test."
  type        = number
  default     = 8910
}

variable "ollama_port" {
  description = "Port local exposé pour Ollama."
  type        = number
  default     = 11434
}

variable "ollama_gpu" {
  description = "Active la réservation GPU (NVIDIA) pour le conteneur Ollama."
  type        = bool
  default     = false
}

variable "groundtruth_db" {
  description = "Chemin de la base SQLite dans le conteneur API."
  type        = string
  default     = "/data/groundtruth.db"
}

variable "ollama_image_tag" {
  description = "Version de l'image Ollama (K2 Horizon exige 0.40.4 ou plus)."
  type        = string
  default     = "0.40.19"
}

variable "observability_enabled" {
  description = "Démarre le suivi : collecteur OpenTelemetry, Prometheus et Grafana (équivalent du profil compose observability)."
  type        = bool
  default     = false
}

variable "otel_http_port" {
  description = "Port local du collecteur OpenTelemetry (OTLP HTTP), pour une API lancée hors Docker."
  type        = number
  default     = 4328
}

variable "prometheus_port" {
  description = "Port local exposé pour Prometheus."
  type        = number
  default     = 9090
}

variable "grafana_port" {
  description = "Port local exposé pour Grafana."
  type        = number
  default     = 3002
}

variable "grafana_admin_password" {
  description = "Mot de passe administrateur de Grafana (local uniquement, port lié à 127.0.0.1)."
  type        = string
  default     = "admin"
  sensitive   = true
}

variable "otel_collector_image_tag" {
  description = "Version exacte de l'image du collecteur OpenTelemetry."
  type        = string
  default     = "0.166.0"
}

variable "prometheus_image_tag" {
  description = "Version exacte de l'image Prometheus."
  type        = string
  default     = "v3.16.0"
}

variable "grafana_image_tag" {
  description = "Version exacte de l'image Grafana."
  type        = string
  default     = "13.2.7"
}

# --- Phase 3 (docs/ARCHITECTURE.md § 13.4) : une variable par profil compose, toutes à false ---

variable "postgres_enabled" {
  description = "Démarre Postgres + pgvector (équivalent du profil compose postgres)."
  type        = bool
  default     = false
}

variable "qdrant_enabled" {
  description = "Démarre Qdrant (équivalent du profil compose qdrant)."
  type        = bool
  default     = false
}

variable "langfuse_enabled" {
  description = "Démarre Langfuse v3 (web, worker, Postgres, ClickHouse, Redis, MinIO) et le collecteur OTLP vers Langfuse (profil compose langfuse). Gourmand en mémoire."
  type        = bool
  default     = false
}

variable "ops_enabled" {
  description = "Démarre Uptime Kuma et Caddy, proxy inverse HTTPS local (équivalent du profil compose ops)."
  type        = bool
  default     = false
}

variable "backup_enabled" {
  description = "Construit l'image de sauvegarde Restic et lance un passage de sauvegarde (équivalent du profil compose backup). Exige restic_password."
  type        = bool
  default     = false
}

variable "groundtruth_database_url" {
  description = "GROUNDTRUTH_DATABASE_URL transmis à l'API (ex. postgresql://groundtruth:<mot de passe>@postgres:5432/groundtruth) et à la sauvegarde. Vide = SQLite."
  type        = string
  default     = ""
  sensitive   = true
}

variable "groundtruth_qdrant_url" {
  description = "GROUNDTRUTH_QDRANT_URL transmis à l'API (ex. http://qdrant:6333). Vide = index mémoire ou pgvector."
  type        = string
  default     = ""
}

variable "otel_exporter_otlp_endpoint" {
  description = "Point de terminaison OTLP de l'API. Vide = collecteur de suivi si observability_enabled, sinon collecteur Langfuse si langfuse_enabled, sinon rien."
  type        = string
  default     = ""
}

variable "postgres_port" {
  description = "Port local exposé pour Postgres."
  type        = number
  default     = 5433
}

variable "postgres_user" {
  description = "Utilisateur Postgres (super-utilisateur du conteneur)."
  type        = string
  default     = "groundtruth"
}

variable "postgres_password" {
  description = "Mot de passe Postgres (démonstration locale, port lié à 127.0.0.1)."
  type        = string
  default     = "groundtruth"
  sensitive   = true
}

variable "postgres_db" {
  description = "Nom de la base Groundtruth."
  type        = string
  default     = "groundtruth"
}

variable "qdrant_port" {
  description = "Port local exposé pour l'API HTTP de Qdrant."
  type        = number
  default     = 6343
}

variable "langfuse_port" {
  description = "Port local exposé pour l'interface Langfuse."
  type        = number
  default     = 3010
}

variable "langfuse_minio_port" {
  description = "Port local exposé pour MinIO (téléversement des médias Langfuse)."
  type        = number
  default     = 9092
}

variable "otel_langfuse_port" {
  description = "Port local du collecteur OTLP vers Langfuse, pour une API lancée hors Docker."
  type        = number
  default     = 4329
}

variable "langfuse_public_key" {
  description = "Clé publique du projet Langfuse (créée au premier démarrage, utilisée par l'export OTLP)."
  type        = string
  default     = ""
}

variable "langfuse_secret_key" {
  description = "Clé secrète du projet Langfuse. Générer avec infra/langfuse/generer-secrets.sh."
  type        = string
  default     = ""
  sensitive   = true
}

variable "langfuse_nextauth_secret" {
  description = "NEXTAUTH_SECRET de Langfuse (openssl rand -hex 32)."
  type        = string
  default     = ""
  sensitive   = true
}

variable "langfuse_salt" {
  description = "SALT de Langfuse (openssl rand -hex 32)."
  type        = string
  default     = ""
  sensitive   = true
}

variable "langfuse_encryption_key" {
  description = "ENCRYPTION_KEY de Langfuse : 64 caractères hexadécimaux (openssl rand -hex 32)."
  type        = string
  default     = ""
  sensitive   = true
}

variable "langfuse_postgres_password" {
  description = "Mot de passe du Postgres de Langfuse (démonstration locale)."
  type        = string
  default     = "langfuse"
  sensitive   = true
}

variable "langfuse_clickhouse_password" {
  description = "Mot de passe de ClickHouse (démonstration locale)."
  type        = string
  default     = "clickhouse"
  sensitive   = true
}

variable "langfuse_redis_auth" {
  description = "Mot de passe de Redis (démonstration locale)."
  type        = string
  default     = "myredissecret"
  sensitive   = true
}

variable "langfuse_minio_password" {
  description = "Mot de passe racine de MinIO (démonstration locale)."
  type        = string
  default     = "miniosecret"
  sensitive   = true
}

variable "uptime_kuma_port" {
  description = "Port local exposé pour Uptime Kuma."
  type        = number
  default     = 3011
}

variable "caddy_http_port" {
  description = "Port local HTTP de Caddy."
  type        = number
  default     = 8080
}

variable "caddy_https_port" {
  description = "Port local HTTPS de Caddy (tls internal)."
  type        = number
  default     = 8443
}

variable "gt_domain" {
  description = "Domaine de base servi par Caddy (*.localhost se résout vers 127.0.0.1 dans les navigateurs)."
  type        = string
  default     = "groundtruth.localhost"
}

variable "restic_password" {
  description = "Mot de passe du dépôt Restic (obligatoire si backup_enabled)."
  type        = string
  default     = ""
  sensitive   = true
}

variable "postgres_image_tag" {
  description = "Version exacte de l'image pgvector/pgvector."
  type        = string
  default     = "0.8.7-pg17"
}

variable "qdrant_image_tag" {
  description = "Version exacte de l'image Qdrant."
  type        = string
  default     = "v1.20.3"
}

variable "langfuse_image_tag" {
  description = "Version exacte de Langfuse v3 (web et worker)."
  type        = string
  default     = "3.227.1"
}

variable "langfuse_postgres_image_tag" {
  description = "Version exacte de l'image Postgres de Langfuse."
  type        = string
  default     = "17.12-alpine3.24"
}

variable "langfuse_clickhouse_image_tag" {
  description = "Version exacte de l'image ClickHouse."
  type        = string
  default     = "26.3.77.6"
}

variable "langfuse_redis_image_tag" {
  description = "Version exacte de l'image Redis de Langfuse."
  type        = string
  default     = "7.4.12-alpine"
}

variable "otel_collector_contrib_image_tag" {
  description = "Version exacte de l'image du collecteur OpenTelemetry « contrib » (export vers Langfuse)."
  type        = string
  default     = "0.166.0"
}

variable "uptime_kuma_image_tag" {
  description = "Version exacte de l'image Uptime Kuma."
  type        = string
  default     = "2.5.13"
}

variable "caddy_image_tag" {
  description = "Version exacte de l'image Caddy."
  type        = string
  default     = "2.11.9-alpine"
}
