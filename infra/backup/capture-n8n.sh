#!/usr/bin/env bash
# Capture un n8n PostgreSQL déjà arrêté ; ne démarre ni n'arrête le service.
set -euo pipefail

if [[ $# != 4 ]]; then
  printf 'Usage : %s <conteneur n8n arrêté> <conteneur Postgres> <base n8n> <volume de préparation vide>\n' "$0" >&2
  exit 2
fi
n8n="$1" pg="$2" database="$3" stage="$4"
image="${GT_BACKUP_IMAGE:-gt-prod-infra-backup:local}"
export MSYS_NO_PATHCONV=1

[[ "$(docker inspect --type container --format '{{.State.Status}}' "$n8n")" == exited ]]
source="$(docker inspect --type container --format '{{range .Mounts}}{{if and (eq .Destination "/home/node/.n8n") (eq .Type "volume")}}{{.Name}}{{end}}{{end}}' "$n8n")"
[[ -n "$source" && "$source" != "$stage" ]]
docker volume inspect "$stage" >/dev/null
mount="source=$stage,target=/bundle"
docker run --pull never --rm --network none --mount "$mount" --entrypoint sh "$image" \
  -ec 'test -z "$(ls -A /bundle)" && chmod 700 /bundle'

docker exec "$pg" sh -ec 'exec pg_dump -U "${POSTGRES_USER:-postgres}" --format=custom --no-owner --no-privileges --dbname="$1"' -- "$database" |
  docker run --pull never --rm -i --network none --mount "$mount" --entrypoint sh "$image" \
    -ec 'umask 077; cat > /bundle/n8n.dump; pg_restore --list /bundle/n8n.dump >/dev/null'
docker run --pull never --rm --network none --mount "$mount" --mount "source=$source,target=/n8n,readonly" \
  --entrypoint sh "$image" -ec 'umask 077; tar -C /n8n -cpf /bundle/n8n-data.tar .; tar -tf /bundle/n8n-data.tar >/dev/null'
[[ "$(docker inspect --type container --format '{{.State.Status}}' "$n8n")" == exited ]]
printf 'Capture n8n complète : dump PostgreSQL et archive du volume (aucun secret affiché).\n'
