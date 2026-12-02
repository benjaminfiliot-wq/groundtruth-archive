output "public_ip" {
  description = "Adresse IP publique de la VM (après apply)."
  value       = oci_core_instance.groundtruth.public_ip
}

output "instance_id" {
  description = "OCID de l'instance créée."
  value       = oci_core_instance.groundtruth.id
}

output "ssh_command" {
  description = "Commande SSH de connexion (exemple, utilisateur par défaut ubuntu)."
  value       = "ssh ubuntu@${oci_core_instance.groundtruth.public_ip}"
}
