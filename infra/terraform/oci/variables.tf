# Identifiants API OCI : jamais de vraies valeurs dans le dépôt. Voir
# terraform.tfvars.example (à copier en terraform.tfvars, ignoré par git).

variable "tenancy_ocid" {
  description = "OCID du tenancy OCI."
  type        = string
  sensitive   = true
}

variable "user_ocid" {
  description = "OCID de l'utilisateur API OCI."
  type        = string
  sensitive   = true
}

variable "fingerprint" {
  description = "Empreinte de la clé API OCI."
  type        = string
  sensitive   = true
}

variable "private_key_path" {
  description = "Chemin local vers la clé privée API OCI (jamais commitée)."
  type        = string
  sensitive   = true
}

variable "region" {
  description = "Région OCI (ex. eu-paris-1)."
  type        = string
  default     = "eu-paris-1"
}

variable "compartment_ocid" {
  description = "OCID du compartiment cible."
  type        = string
  sensitive   = true
}

variable "availability_domain_number" {
  description = "Numéro du domaine de disponibilité (1 pour les régions à AD unique)."
  type        = number
  default     = 1
}

variable "instance_shape" {
  description = "Forme Always Free (AMD micro ou Ampere A1 flex)."
  type        = string
  default     = "VM.Standard.E2.1.Micro"
}

variable "instance_ocpus" {
  description = "Nombre d'OCPU (forme flex uniquement, ignoré sur E2.1.Micro)."
  type        = number
  default     = 1
}

variable "instance_memory_in_gbs" {
  description = "Mémoire en Go (forme flex uniquement, ignoré sur E2.1.Micro)."
  type        = number
  default     = 1
}

variable "instance_display_name" {
  description = "Nom affiché de l'instance."
  type        = string
  default     = "groundtruth-demo"
}

variable "ssh_public_key" {
  description = "Clé publique SSH autorisée sur la VM (contenu de id_ed25519.pub par ex.)."
  type        = string
  sensitive   = true
}

variable "ssh_allowed_cidr" {
  description = "CIDR autorisé à se connecter en SSH (restreindre en production)."
  type        = string
  default     = "0.0.0.0/0"
}
