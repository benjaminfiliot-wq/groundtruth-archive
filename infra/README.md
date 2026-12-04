# Infra Groundtruth

Contrat : `docs/ARCHITECTURE.md` § 8 (socle), § 12 (suivi) et § 13.4 (phase 3). Tout est **optionnel et désactivé par défaut** :
sans profil, `docker compose up` lance seulement l'API, le frontend, le webhook de test et (selon le profil `cpu`, `gpu`, `rocm`) Ollama.
Données fictives, aucune API payante, tous les ports publiés sur `127.0.0.1`, toutes les images épinglées à une version exacte.

## Profils compose

| Profil | Contenu | Ports locaux (variable) | Détails |
|---|---|---|---|
| `cpu` / `gpu` / `rocm` | Ollama (un seul à la fois) | 11434 | § 8 |
| `observability` | collecteur OpenTelemetry, Prometheus, Grafana | 4328, 9090, 3002 | `observability/README.md` |
| `postgres` | `pgvector/pgvector` 0.8.7 (Postgres 17), extension `vector` activée à l'initialisation (`postgres/init/`) | 5433 (`POSTGRES_PORT`) | ci-dessous |
| `qdrant` | Qdrant v1.20.3 | 6343 (`QDRANT_PORT`) | ci-dessous |
| `langfuse` | Langfuse v3.227.1 (web, worker) avec **ses propres** Postgres, ClickHouse, Redis, MinIO, et un collecteur OTLP vers `/api/public/otel` | 3010 (`LANGFUSE_PORT`), 4329 (`OTEL_LANGFUSE_PORT`), 9092 (`LANGFUSE_MINIO_PORT`) | `langfuse/README.md` |
| `ops` | Uptime Kuma 2.5.13 + Caddy 2.11.9 (proxy inverse HTTPS local, `tls internal`) | 3011, 8080, 8443 | ci-dessous |
| `backup` | Restic 0.18.1 + `pg_dump` 17 (`backup/`) | – | `backup/restauration.md` |

Les profils se cumulent : `COMPOSE_PROFILES=rocm,observability,postgres,qdrant,ops` dans `infra/.env` (copie de `.env.example`), puis
`docker compose up -d --build`. Les noms de ports par défaut évitent ceux d'une pile déjà présente sur la machine (Postgres 5432, Qdrant 6333, Caddy 80).

`GROUNDTRUTH_EMBED_MODEL` dans `infra/.env` ou l'environnement de Compose
sélectionne le modèle d'embedding transmis à l'API. Il doit être installé sur
l'instance Ollama configurée. Le défaut est `qwen3-embedding:0.6b`.

> **RAM** : le profil `langfuse` démarre sept conteneurs dont ClickHouse : environ 3,3 Gio mesurés (`docker stats`, voir `docs/EXPLOITATION.md`). Vérifier au moins 4 Gio libres avant de le lancer, et l'arrêter sous ce seuil.
> `postgres` et `qdrant` sont légers.

### Brancher l'API sur Postgres et Qdrant

Dans `infra/.env`, puis `docker compose up -d api` :

```bash
GROUNDTRUTH_DATABASE_URL=postgresql://groundtruth:groundtruth@postgres:5432/groundtruth   # § 13.1 : campagnes + cache + pgvector
GROUNDTRUTH_QDRANT_URL=http://qdrant:6333                                                  # § 11 : prioritaire sur pgvector
```

Vides, l'API garde SQLite et l'index mémoire. Les mots de passe par défaut (`groundtruth`) sont des valeurs de démonstration pour une
machine locale : les changer dans `.env` dès que la pile sort de la machine.

### ops : Caddy et Uptime Kuma

Caddy sert, avec le certificat de son autorité interne (`tls internal`), quatre noms en `*.localhost` (résolus vers 127.0.0.1 par les navigateurs) :

| URL | Cible |
|---|---|
| `https://groundtruth.localhost:8443` | frontend |
| `https://api.groundtruth.localhost:8443` | API (CORS ouvert à l'origine du frontend par Caddy) |
| `https://grafana.groundtruth.localhost:8443` | Grafana (profil `observability`) |
| `https://status.groundtruth.localhost:8443` | Uptime Kuma (aussi sur `http://127.0.0.1:3011`) |

- Faire confiance à l'autorité : `docker compose cp caddy:/data/caddy/pki/authorities/local/root.crt .` puis l'importer dans le navigateur ou le système.
- Pour que le frontend appelle l'API par Caddy, reconstruire l'image avec `NEXT_PUBLIC_GROUNDTRUTH_API=https://api.groundtruth.localhost:8443` (valeur lue au **build** par Next.js), `docker compose build frontend`.
- Uptime Kuma : créer le compte au premier accès, puis ajouter des moniteurs HTTP (`http://api:8000/health`, `http://frontend:3000`, `http://grafana:3000/api/health`) — adresses internes au réseau Docker.
- Autres ports ou domaine : `CADDY_HTTP_PORT`, `CADDY_HTTPS_PORT`, `GT_DOMAIN`, `GT_PUBLIC_ORIGIN`.

### backup : sauvegardes Restic

```bash
cd infra
# dans .env : RESTIC_PASSWORD=<mot de passe du dépôt> (obligatoire), GROUNDTRUTH_DATABASE_URL si Postgres
docker compose --profile backup run --rm backup            # un passage ; à planifier (cron, planificateur de tâches)
```

`backup/sauvegarde.sh` fait un `pg_dump` (si l'URL Postgres est définie), copie le dossier `data/` (volume de l'API ; les bases SQLite sont copiées
avec `sqlite3 .backup`), lance `restic backup`, puis `restic forget --keep-daily 7 --keep-weekly 4 --prune`. Dépôt par défaut : le volume `backup-repo`
(`RESTIC_REPOSITORY=/repo`) ; un dépôt distant (`s3:`, `sftp:`) se règle par les variables restic standard. Un volume sur la même machine ne protège pas
d'une perte du disque : prévoir une copie du dépôt ailleurs. **Restauration : `backup/restauration.md`.**

Le script s'utilise aussi hors Docker (`RESTIC_REPOSITORY=... RESTIC_PASSWORD=... GROUNDTRUTH_DATA_DIR=data bash infra/backup/sauvegarde.sh`, avec restic et
`pg_dump` installés).

## Terraform local

`infra/terraform/local` reproduit la pile avec le fournisseur Docker. Une variable booléenne par profil, toutes à `false` :
`observability_enabled`, `postgres_enabled`, `qdrant_enabled`, `langfuse_enabled`, `ops_enabled`, `backup_enabled`.
Les secrets (`restic_password`, `langfuse_*`) passent par `TF_VAR_<nom>`, jamais par un fichier du dépôt. Détails : `terraform/local/README.md`.

## Vérifier sans démarrer la pile

```bash
cd infra
for p in cpu gpu rocm observability postgres qdrant langfuse ops backup; do docker compose --profile "$p" config --quiet; done
docker run --rm -v "$PWD/caddy/Caddyfile:/etc/caddy/Caddyfile:ro" caddy:2.11.9-alpine caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile
docker run --rm -e LANGFUSE_PUBLIC_KEY=x -e LANGFUSE_SECRET_KEY=y -v "$PWD/langfuse/otel-collector-langfuse.yaml:/c.yaml:ro" otel/opentelemetry-collector-contrib:0.166.0 validate --config=/c.yaml
shellcheck backup/*.sh langfuse/*.sh                                                       # ou koalaman/shellcheck
(cd terraform/local && terraform fmt -check -recursive . && terraform init -backend=false && terraform validate)
uv run --project ../backend pytest ../backend/tests/test_infra_phase3.py ../backend/tests/test_observability_infra.py
```

Test de restauration (dépôt Restic temporaire, Postgres + pgvector réels, quelques secondes) :

```bash
cd infra
docker compose --profile postgres up -d --wait postgres
docker compose --profile backup build backup
docker compose --profile backup run --rm --no-deps \
  -e GROUNDTRUTH_DATABASE_URL=postgresql://groundtruth:groundtruth@postgres:5432/groundtruth \
  --entrypoint /backup/test-restauration.sh backup
docker compose --profile postgres --profile backup down -v
```

Sans restic, `backup/test-restauration.sh` se saute proprement (code 0) ; sans URL Postgres il ne teste que les fichiers et SQLite.
La CI (`.github/workflows/ci.yml`, job `phase3`) enchaîne : `docker compose config` par profil, `caddy validate`, validation du collecteur Langfuse,
shellcheck, test de restauration.

## Fins de ligne

`infra/.gitattributes` force LF pour les scripts, Caddyfile, SQL et YAML : un script en CRLF casserait dans le conteneur.
