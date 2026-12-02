# infra/terraform/local — déploiement local de démonstration

Reproduit `docker-compose.yml` avec le fournisseur Docker Terraform
(`kreuzwerker/docker`) : réseau, volumes, images construites depuis
`infra/docker/*.Dockerfile`, conteneurs api/frontend/webhook/ollama.

## Utiliser ce module

```bash
cd infra/terraform/local
cp terraform.tfvars.example terraform.tfvars   # ajuster les ports/GPU si besoin
terraform init
terraform plan
terraform apply       # démo locale uniquement, jamais lancé par la CI
terraform destroy     # nettoyage
```

La CI (`.github/workflows/ci.yml`) exécute uniquement `terraform fmt -check`
et `terraform validate` sur ce module — jamais `apply`.
