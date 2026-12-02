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
