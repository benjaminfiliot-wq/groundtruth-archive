#!/usr/bin/env bash
# Depuis la racine du dépôt. Images locales uniquement, aucun conteneur de production modifié.
set -euo pipefail

prefix="gt-n8n-recette-$(date +%s)-$$"
network="$prefix-net"
n8n="$prefix-n8n"
api="$prefix-api"
pg="$prefix-pg"
n8n_data="$prefix-n8n-data"
stage="$prefix-stage"
repo="$prefix-repo"
restored="$prefix-restored"
restored_data="$prefix-restored-data"
backup_image="${GT_BACKUP_IMAGE:-gt-prod-infra-backup:local}"
api_image="${GT_PROOF_API_IMAGE:-gt-prod-infra-api:local}"
n8n_image=docker.n8n.io/n8nio/n8n:2.45.6
token=preuve-jeton-fictif
endpoint=http://n8n:5678/webhook/groundtruth-alerte
root="$(pwd -P)"
case "$(uname -s)" in MINGW*|MSYS*) root="$(pwd -W)"; export MSYS_NO_PATHCONV=1 ;; esac

resolve_webhook() {
  GT_N8N_WEBHOOK_URL="$1" GROUNDTRUTH_DATABASE_URL=postgresql://fixture.invalid/fixture \
    GROUNDTRUTH_API_TOKEN="$token" KUMA_DOCKER_NETWORK=reseau-fictif \
    docker compose -p "$prefix" --env-file infra/.env.example -f infra/docker-compose.yml \
      -f infra/compose.production.yml config --format json |
    python -c 'import json,sys; print(json.load(sys.stdin)["services"]["api"]["environment"]["GROUNDTRUTH_WEBHOOKS"])'
}
[[ "$(resolve_webhook '')" == '' ]]
resolved="$(resolve_webhook "$endpoint")"
[[ "$resolved" == "$endpoint" ]]

docker network create --internal "$network" >/dev/null
cleanup() {
  docker rm -fv "$api" "$n8n" "$pg" >/dev/null 2>&1 || true
  docker volume rm "$n8n_data" "$stage" "$repo" "$restored" "$restored_data" >/dev/null 2>&1 || true
  docker network rm "$network" >/dev/null
}
trap cleanup EXIT

for volume in "$n8n_data" "$stage" "$repo" "$restored" "$restored_data"; do docker volume create "$volume" >/dev/null; done
docker run -d --pull never --name "$pg" --network "$network" --network-alias db-n8n \
  -e POSTGRES_PASSWORD="$token" -e POSTGRES_DB=n8n pgvector/pgvector:0.8.7-pg17 >/dev/null
docker exec "$pg" sh -ec 'for i in $(seq 1 30); do if pg_isready -h 127.0.0.1 -U postgres -d n8n >/dev/null; then exit 0; fi; sleep 1; done; exit 1'

start_n8n() {
  docker run -d --pull never --name "$n8n" --network "$network" --network-alias n8n \
    --mount "source=$1,target=/home/node/.n8n" \
    -e DB_TYPE=postgresdb -e DB_POSTGRESDB_HOST=db-n8n -e DB_POSTGRESDB_DATABASE="$2" \
    -e DB_POSTGRESDB_USER=postgres -e DB_POSTGRESDB_PASSWORD="$token" \
    -e N8N_SECURE_COOKIE=false -e N8N_DIAGNOSTICS_ENABLED=false -e N8N_VERSION_NOTIFICATIONS_ENABLED=false \
    -e N8N_TEMPLATES_ENABLED=false -e EXECUTIONS_DATA_SAVE_ON_SUCCESS=all "$n8n_image" >/dev/null
}
start_n8n "$n8n_data" n8n
docker run -d --pull never --name "$api" --network "$network" --network-alias api --workdir /fixture \
  --mount "type=bind,source=$root/backend/tests/fixtures/pack,target=/fixture/packs/fictif,readonly" \
  --mount "type=bind,source=$root/backend/tests/fixtures,target=/fixture/targets,readonly" \
  -e GROUNDTRUTH_DB=/tmp/fictif.db -e GROUNDTRUTH_API_TOKEN="$token" -e GROUNDTRUTH_WEBHOOKS="$resolved" \
  -e GROUNDTRUTH_AGENTS=off -e OLLAMA_BASE_URL=http://127.0.0.1:1 \
  "$api_image" /app/.venv/bin/uvicorn groundtruth.api:app --host 0.0.0.0 --port 8000 >/dev/null

ready() { docker exec "$n8n" node -e '
  const urls = ["http://127.0.0.1:5678/healthz/readiness", "http://api:8000/packs"];
  (async () => {
    for (let i = 0; i < 45; i++) {
      if ((await Promise.all(urls.map(url => fetch(url, {signal: AbortSignal.timeout(1000)}).then(r => r.ok, () => false)))).every(Boolean)) return;
      await new Promise(resolve => setTimeout(resolve, 1000));
    }
    throw Error("n8n ou API de recette indisponible");
  })();'; }
copy_recipe() {
docker cp infra/n8n "$n8n:/tmp/recette"
docker exec -u 0 "$n8n" chown -R node:node /tmp/recette
docker exec "$n8n" sh -ec '
  p=$(find /usr/local/lib/node_modules/n8n -path "*/@n8n/workflow-sdk/package.json" -print -quit)
  test -n "$p"
  mkdir -p /tmp/recette/node_modules/@n8n
  ln -s "${p%/package.json}" /tmp/recette/node_modules/@n8n/workflow-sdk'
}
ready
copy_recipe
docker exec -e GT_PROOF_TOKEN="$token" "$n8n" node /tmp/recette/recette-locale.mjs

docker stop "$n8n" >/dev/null
bash infra/backup/capture-n8n.sh "$n8n" "$pg" n8n "$stage"
docker run --pull never --rm --network none \
  --mount "source=$stage,target=/bundle,readonly" --mount "source=$repo,target=/repo" \
  --mount "source=$restored,target=/restore" -e RESTIC_REPOSITORY=/repo -e RESTIC_PASSWORD="$token" \
  --entrypoint sh "$backup_image" -ec '
    restic init; restic backup --tag groundtruth-n8n /bundle; restic check --read-data;
    restic restore latest --tag groundtruth-n8n --target /restore --verify'
docker exec "$pg" createdb -U postgres --template=template0 n8n_restored
docker run --pull never --rm --network none --mount "source=$restored,target=/restore,readonly" \
  --entrypoint sh "$backup_image" -ec 'cat /restore/bundle/n8n.dump' |
  docker exec -i "$pg" pg_restore --exit-on-error --no-owner --no-privileges -U postgres -d n8n_restored
docker rm "$n8n" >/dev/null
docker run --pull never --rm --network none --mount "source=$restored,target=/restore,readonly" \
  --mount "source=$restored_data,target=/n8n" --entrypoint sh "$backup_image" \
  -ec 'test -z "$(ls -A /n8n)"; tar -C /n8n -xpf /restore/bundle/n8n-data.tar'
start_n8n "$restored_data" n8n_restored
ready
copy_recipe
docker exec -e GT_PROOF_TOKEN="$token" "$n8n" node /tmp/recette/recette-locale.mjs restauration
