#!/usr/bin/env bash
# Capture cohérente Groundtruth + n8n ; à lancer seulement sur créneau validé.
set -euo pipefail
export MSYS_NO_PATHCONV=1
[[ $# == 1 && "$1" == --maintenance-approuvee ]] || exit 2
image=gt-prod-infra-backup:local
repo=gt-prod-infra_backup-repo
private_env="$USERPROFILE/.groundtruth-secrets/gt-prod.env"
api=gt-prod-infra-api-1
bash infra/n8n/preflight-local.sh
[[ -z "$(docker ps -q --filter ancestor="$image")" ]]
docker volume inspect "$repo" gt-prod-infra_api-data >/dev/null
restic=(docker run --pull never --rm --network none --env-file "$private_env" -e RESTIC_REPOSITORY=/repo)
"${restic[@]}" --mount "source=$repo,target=/repo,readonly" --entrypoint restic "$image" --no-lock cat config >/dev/null

stage="$(docker volume create)"
resume() {
  local result=$?
  trap - EXIT
  docker start "$api" n8n >/dev/null || result=1
  docker volume rm "$stage" >/dev/null || result=1
  exit "$result"
}
trap resume EXIT
docker stop n8n >/dev/null
# Laisser l'API finir un éventuel travail soumis juste avant l'arrêt de n8n.
docker exec "$api" python -c 'import json,urllib.request; assert json.load(urllib.request.urlopen("http://localhost:8000/orchestration/status",timeout=5))["queue"]=={"queued":0,"running":0}'
docker stop "$api" >/dev/null
for container in "$api" n8n; do [[ "$(docker inspect --format '{{.State.Status}}' "$container")" == exited ]]; done
bash infra/backup/capture-n8n.sh n8n postgres-pgvector n8n "$stage"
docker exec gt-prod-infra-postgres-1 sh -ec 'exec pg_dump -U "${POSTGRES_USER:-postgres}" --format=custom --no-owner --no-privileges -d groundtruth' |
  docker run --pull never --rm -i --network none --mount "source=$stage,target=/bundle" \
    --entrypoint sh "$image" -ec 'umask 077; cat > /bundle/groundtruth.dump; pg_restore --list /bundle/groundtruth.dump >/dev/null'
docker run --pull never --rm --network none --mount "source=$stage,target=/bundle" \
  --mount source=gt-prod-infra_api-data,target=/api-data,readonly --entrypoint sh "$image" \
  -ec 'umask 077; tar -C /api-data -cpf /bundle/api-data.tar .; tar -tf /bundle/api-data.tar >/dev/null'
# Tous les fichiers du point sont figés ; reprendre avant la vérification Restic.
docker start "$api" n8n >/dev/null
"${restic[@]}" --mount "source=$repo,target=/repo" --mount "source=$stage,target=/bundle,readonly" \
  --entrypoint restic "$image" backup --host groundtruth --tag groundtruth-paire-complete /bundle
