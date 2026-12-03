output "api_url" {
  description = "URL locale de l'API FastAPI."
  value       = "http://127.0.0.1:${var.api_port}"
}

output "frontend_url" {
  description = "URL locale du tableau de bord Next.js."
  value       = "http://127.0.0.1:${var.frontend_port}"
}

output "webhook_url" {
  description = "URL locale du récepteur de webhook de test."
  value       = "http://127.0.0.1:${var.webhook_port}/webhook"
}

output "ollama_url" {
  description = "URL locale d'Ollama."
  value       = "http://127.0.0.1:${var.ollama_port}"
}

output "network_name" {
  description = "Nom du réseau Docker créé."
  value       = docker_network.groundtruth.name
}

output "grafana_url" {
  description = "URL locale de Grafana (tableau Groundtruth - K2 local), vide si le suivi est désactivé."
  value       = var.observability_enabled ? "http://127.0.0.1:${var.grafana_port}" : ""
}

output "prometheus_url" {
  description = "URL locale de Prometheus, vide si le suivi est désactivé."
  value       = var.observability_enabled ? "http://127.0.0.1:${var.prometheus_port}" : ""
}

output "postgres_url" {
  description = "Hôte et port locaux de Postgres (sans identifiants), vide si postgres_enabled est faux."
  value       = var.postgres_enabled ? "postgresql://127.0.0.1:${var.postgres_port}/${var.postgres_db}" : ""
}

output "qdrant_url" {
  description = "URL locale de Qdrant, vide si qdrant_enabled est faux."
  value       = var.qdrant_enabled ? "http://127.0.0.1:${var.qdrant_port}" : ""
}

output "langfuse_url" {
  description = "URL locale de Langfuse, vide si langfuse_enabled est faux."
  value       = var.langfuse_enabled ? "http://127.0.0.1:${var.langfuse_port}" : ""
}

output "uptime_kuma_url" {
  description = "URL locale d'Uptime Kuma, vide si ops_enabled est faux."
  value       = var.ops_enabled ? "http://127.0.0.1:${var.uptime_kuma_port}" : ""
}

output "caddy_url" {
  description = "URL HTTPS locale du frontend derrière Caddy, vide si ops_enabled est faux."
  value       = var.ops_enabled ? "https://${var.gt_domain}:${var.caddy_https_port}" : ""
}
