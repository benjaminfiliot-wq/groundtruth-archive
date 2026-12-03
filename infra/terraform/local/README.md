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

## Suivi (OpenTelemetry, Prometheus, Grafana)

Désactivé par défaut. `terraform apply -var observability_enabled=true` ajoute le collecteur, Prometheus et Grafana
(mêmes fichiers et mêmes versions que le profil compose `observability`, voir `infra/observability/README.md`)
et active l'export OTLP de l'API. Grafana : `grafana_url` (port `grafana_port`, 3002 par défaut).

La CI (`.github/workflows/ci.yml`) exécute uniquement `terraform fmt -check`
et `terraform validate` sur ce module — jamais `apply`.
