#!/usr/bin/env bash
# Construit les deux images locales depuis les seuls fichiers suivis du commit choisi.
set -euo pipefail

usage() { printf 'Usage: %s <commit> <URL publique API>\n' "$0" >&2; exit 2; }
[[ $# == 2 && "$2" == https://* ]] || usage
revision="$(git rev-parse --verify "$1^{commit}")"
origin="$2"

for service in api frontend; do
  case "$service" in api) dockerfile=backend ;; frontend) dockerfile=frontend ;; esac
  image="groundtruth-$service:git-$revision"
  args=(--build-arg "GT_SOURCE_REVISION=$revision")
  if [[ "$service" == frontend ]]; then
    args+=(--build-arg "NEXT_PUBLIC_GROUNDTRUTH_API=$origin")
  fi
  # Docker lit le contexte tar ; pas de .env, de venv ou d'artefacts du worktree.
  git archive --format=tar "$revision" | docker build "${args[@]}" \
    --file "infra/docker/$dockerfile.Dockerfile" --tag "$image" - >&2
  label="$(docker image inspect --format '{{index .Config.Labels "org.opencontainers.image.revision"}}' "$image")"
  [[ "$label" == "$revision" ]]
  printf '%s ' "$image"
  docker image inspect --format 'revision={{index .Config.Labels "org.opencontainers.image.revision"}} image_id={{.Id}} repo_digests={{json .RepoDigests}}' "$image"
done
