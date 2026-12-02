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
