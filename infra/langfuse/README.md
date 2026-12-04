# Langfuse v3 auto-hébergé et export OTLP

Contrat : `docs/ARCHITECTURE.md` § 12 (suivi) et § 13.4. Profil compose `langfuse` : Langfuse web et worker (v3.227.1) avec leurs propres
Postgres 17, ClickHouse, Redis et MinIO (volumes `langfuse-*`), et le collecteur `otel-langfuse` qui transmet les traces de l'API à Langfuse.
Tout reste local ; la télémétrie de Langfuse est coupée (`TELEMETRY_ENABLED=false`).

> **RAM** : sept conteneurs, ClickHouse et Langfuse web en tête : environ 3,3 Gio mesurés (`docker stats`). Vérifier au moins 4 Gio libres avant le démarrage
> et pendant l'usage. **Démarré et prouvé le 4 décembre 2026** : démarrage, initialisation sans utilisateur, export OTLP d'une API de test, 20 appels K2 réels
> retrouvés dans l'API publique de Langfuse. Procédure d'exploitation, mesures et preuves : [`docs/EXPLOITATION.md`](../../docs/EXPLOITATION.md) § Langfuse.

## 1. Secrets et clés (dans l'environnement, jamais dans le dépôt)

```bash
bash infra/langfuse/generer-secrets.sh >> infra/.env     # affiche des secrets aléatoires ; n'écrit rien lui-même
```

Variables lues par le profil (voir `infra/.env.example`) :

| Variable | Rôle |
|---|---|
| `NEXTAUTH_SECRET`, `LANGFUSE_SALT`, `LANGFUSE_ENCRYPTION_KEY` (64 hexadécimaux) | obligatoires : vides, Langfuse refuse de démarrer |
| `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` | clés du projet : créées au premier démarrage (`LANGFUSE_INIT_PROJECT_*`) **et** utilisées par l'export OTLP |
| `LANGFUSE_INIT_ORG_ID`, `LANGFUSE_INIT_PROJECT_ID` | identifiants de l'organisation et du projet créés au premier démarrage (`groundtruth` par défaut) |
| `LANGFUSE_INIT_USER_EMAIL`, `_NAME`, `_PASSWORD` | **laisser vides** : initialisation sans utilisateur, le compte se crée dans l'interface. Les renseigner crée un compte administrateur au premier démarrage |
| `LANGFUSE_DEFAULT_ORG_ROLE`, `LANGFUSE_DEFAULT_PROJECT_ROLE` (défaut `OWNER`) | rôle d'un compte qui s'inscrit : il est rattaché à l'organisation et au projet ci-dessus (`LANGFUSE_DEFAULT_*_ID` reprennent les `INIT`) |
| `LANGFUSE_DISABLE_SIGNUP` (défaut `false`) | `true` ferme l'inscription une fois le compte créé (recréer `langfuse-web`) |
| `LANGFUSE_POSTGRES_PASSWORD`, `LANGFUSE_CLICKHOUSE_PASSWORD`, `LANGFUSE_REDIS_AUTH`, `LANGFUSE_MINIO_PASSWORD` | bases internes (démonstration locale par défaut, non publiées hors du réseau Docker) |

Les valeurs `LANGFUSE_INIT_*` ne s'appliquent qu'à la **première** initialisation de la base de Langfuse. Pour changer de clés ensuite : les créer dans
l'interface (Settings > API Keys) ou supprimer les volumes `langfuse-*`.

## 2. Démarrer

```bash
cd infra
COMPOSE_PROFILES=langfuse docker compose up -d      # ou ajouter langfuse à COMPOSE_PROFILES dans .env
# interface : http://127.0.0.1:3010 (LANGFUSE_PORT)
```

Pour une pile qui cohabite avec d'autres (nom de projet distinct, réseau propre, secrets hors du dépôt, uniquement les services Langfuse),
voir `docs/EXPLOITATION.md` § Langfuse : `-f docker-compose.yml -f compose.langfuse-isolation.yml --env-file <fichier hors dépôt>`.
Sans `compose.langfuse-isolation.yml`, le réseau porte le nom fixe `groundtruth` et se partage avec toute autre pile qui l'utilise.

## 3. Export OTLP du § 12 vers Langfuse

Langfuse reçoit les traces OpenTelemetry sur `/api/public/otel` (HTTP/protobuf), avec l'en-tête `Authorization: Basic base64(clé publique:clé secrète)`.

**Voie du profil (recommandée)** : l'API envoie à `otel-langfuse`, qui ajoute l'authentification. Les clés sont lues dans l'environnement du collecteur
(`${env:LANGFUSE_PUBLIC_KEY}`, `${env:LANGFUSE_SECRET_KEY}` dans `otel-collector-langfuse.yaml`, extension `basicauth` de l'image « contrib »).

```bash
# infra/.env
OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-langfuse:4318
LANGFUSE_PUBLIC_KEY=pk-lf-...
LANGFUSE_SECRET_KEY=sk-lf-...
docker compose up -d api
```

API hors Docker : `OTEL_EXPORTER_OTLP_ENDPOINT=http://127.0.0.1:4329` (`OTEL_LANGFUSE_PORT`).

**Voie directe, sans collecteur** (l'exportateur Python lit les variables OpenTelemetry standard) :

```bash
export OTEL_EXPORTER_OTLP_ENDPOINT=http://127.0.0.1:3010/api/public/otel
export OTEL_EXPORTER_OTLP_HEADERS="Authorization=Basic $(printf '%s:%s' "$LANGFUSE_PUBLIC_KEY" "$LANGFUSE_SECRET_KEY" | base64 -w0)"
```

(`base64 -w0` sous Linux ; sous macOS : `base64 | tr -d '\n'`.) Sans `OTEL_EXPORTER_OTLP_ENDPOINT`, rien n'est envoyé.
Pour garder aussi Grafana/Prometheus, lancer `observability` en plus : l'API n'a qu'un point de terminaison OTLP, le collecteur de suivi
(`observability/otel-collector.yaml`) peut être étendu avec un exportateur `otlphttp` vers `otel-langfuse:4318` si les deux sont voulus.

## 4. Vérifier sans démarrer

```bash
docker run --rm -e LANGFUSE_PUBLIC_KEY=x -e LANGFUSE_SECRET_KEY=y \
  -v "$PWD/infra/langfuse/otel-collector-langfuse.yaml:/c.yaml:ro" \
  otel/opentelemetry-collector-contrib:0.166.0 validate --config=/c.yaml
docker compose -f infra/docker-compose.yml --profile langfuse config --quiet
```

## Images épinglées

`langfuse/langfuse` et `langfuse/langfuse-worker` 3.227.1 (dernière 3.x), `postgres` 17.12-alpine3.24, `clickhouse/clickhouse-server` 26.3.77.6,
`redis` 7.4.12-alpine, collecteur contrib 0.166.0. MinIO : Docker Hub ne le met plus à jour et Chainguard ne publie gratuitement que `latest` ;
l'image est donc épinglée par empreinte (`cgr.dev/chainguard/minio:latest@sha256:8cde90...`).
