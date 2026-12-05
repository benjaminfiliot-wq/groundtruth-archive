#!/usr/bin/env bash
# Sauvegarde logique à chaud, sans arrêter la pile. Ni volume n8n ni clé de chiffrement.
set -euo pipefail
export MSYS_NO_PATHCONV=1
image=gt-prod-infra-backup:local
repo=gt-prod-infra_backup-repo
private_env="$USERPROFILE/.groundtruth-secrets/gt-prod.env"
target=desktop-linux
[[ "$(docker context show)" == "$target" ]]
docker volume inspect "$repo" >/dev/null
[[ -z "$(docker ps -q --filter ancestor="$image")" ]]
tag=groundtruth-n8n-point-logique
restic=(docker run --pull never --rm --network none --env-file "$private_env" -e RESTIC_REPOSITORY=/repo)
# Pas de prune, ni init : le dépôt existant doit pouvoir être ouvert.
docker run --pull never --rm --network none --env-file "$private_env" -e RESTIC_REPOSITORY=/repo \
  --mount "source=$repo,target=/repo,readonly" --entrypoint restic "$image" --no-lock cat config >/dev/null

stage="$(docker volume create)"
trap 'docker volume rm "$stage" >/dev/null' EXIT
for pair in gt-prod-infra-postgres-1:groundtruth postgres-pgvector:n8n; do
  db="${pair#*:}"
  docker exec "${pair%:*}" sh -ec 'exec pg_dump -U "${POSTGRES_USER:-postgres}" --format=custom --no-owner --no-privileges --dbname="$1"' -- "$db" |
    docker run --pull never --rm -i --network none --mount "source=$stage,target=/bundle" \
      --entrypoint sh "$image" -ec 'umask 077; cat > "/bundle/$1.dump"; pg_restore --list "/bundle/$1.dump" >/dev/null' -- "$db"
done
"${restic[@]}" --mount "source=$repo,target=/repo" --mount "source=$stage,target=/bundle,readonly" \
  --entrypoint restic "$image" backup --host groundtruth --tag "$tag" /bundle
