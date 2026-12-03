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

## Phase 3 : un interrupteur par profil compose

Toutes les variables valent `false` par défaut ; sans elles, le plan reste celui d'avant (12 ressources).

| Variable | Profil compose | Ajoute |
|---|---|---|
| `postgres_enabled` | `postgres` | Postgres 17 + pgvector, extension `vector` activée à l'initialisation (`infra/postgres/init`) |
| `qdrant_enabled` | `qdrant` | Qdrant |
| `langfuse_enabled` | `langfuse` | Langfuse v3 (web, worker), Postgres, ClickHouse, Redis, MinIO, collecteur OTLP vers `/api/public/otel` |
| `ops_enabled` | `ops` | Uptime Kuma + Caddy (`infra/caddy/Caddyfile`, `tls internal`) |
| `backup_enabled` | `backup` | image Restic + un passage de sauvegarde (le conteneur s'arrête ; relancer avec `docker start -a groundtruth-tf-backup`) |

Les secrets ne sont jamais dans un fichier du dépôt : `TF_VAR_restic_password`, `TF_VAR_langfuse_nextauth_secret`, `TF_VAR_langfuse_salt`,
`TF_VAR_langfuse_encryption_key` (64 hexadécimaux), `TF_VAR_langfuse_public_key`, `TF_VAR_langfuse_secret_key` (voir `infra/langfuse/generer-secrets.sh`).
`langfuse_enabled` sans les trois secrets obligatoires, ou `backup_enabled` sans `restic_password`, échoue au plan (précondition).

```bash
cd infra/terraform/local
export TF_VAR_restic_password=...      # mot de passe du dépôt Restic
terraform apply -var postgres_enabled=true -var qdrant_enabled=true -var ops_enabled=true -var backup_enabled=true
```

Brancher l'API : `-var groundtruth_database_url=postgresql://groundtruth:groundtruth@postgres:5432/groundtruth`, `-var groundtruth_qdrant_url=http://qdrant:6333`.
Point de terminaison OTLP de l'API : `otel_exporter_otlp_endpoint` s'il est donné, sinon le collecteur de suivi (`observability_enabled`), sinon le collecteur
Langfuse (`langfuse_enabled`), sinon aucun. Les alias réseau (`frontend`, `api`, `grafana`, `postgres`, `qdrant`, `langfuse-web`, ...) reprennent ceux de compose,
ce qui permet de réutiliser les mêmes fichiers de configuration. Les images sont épinglées comme dans compose (variables `*_image_tag`).

La CI (`.github/workflows/ci.yml`) exécute uniquement `terraform fmt -check`
et `terraform validate` sur ce module — jamais `apply`.
