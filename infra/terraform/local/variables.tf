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
