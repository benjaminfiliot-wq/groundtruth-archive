#!/usr/bin/env bash
# Contrôle sans écritures ni recréation, pour ce déploiement Docker Desktop.
set -euo pipefail
export MSYS_NO_PATHCONV=1
[[ "$(docker context show)" == desktop-linux ]]
infra=C:/Users/benja/dev/groundtruth/infra
overlay="$(pwd -W)/infra/compose.production.yml"
private_env="$USERPROFILE/.groundtruth-secrets/gt-prod.env"
candidate=groundtruth-api@sha256:24ea45d43dada6769bacbbf6d2c84bd17c56de4f1d7eecaddc4bf8234be4998e
revision=c14420d08ab9950267d67db04e04b03e856515c4
rollback=groundtruth-api:rollback-7b2b87e84abd
previous=sha256:7b2b87e84abd34de52eb5e526aa68cf72c414edb0df1af19fe2549f5142d0566
old_url=http://caddy:8081/disabled
url=http://n8n:5678/webhook/groundtruth-alerte
base=(docker compose --project-directory "$infra" -p gt-prod-infra --env-file "$private_env" -f "$infra/docker-compose.yml")
[[ "$(docker inspect --format '{{.Image}}' gt-prod-infra-api-1)" == "$previous" ]]
[[ "$(docker image inspect --format '{{.Id}}' "$rollback")" == "$previous" ]]
[[ "$(docker image inspect --format '{{index .Config.Labels "org.opencontainers.image.revision"}}' "$candidate")" == "$revision" ]]
git -C "$infra/.." diff --quiet "$revision" -- packs targets
[[ -z "$(git -C "$infra/.." ls-files --others --exclude-standard -- packs targets)" ]]

audit() {
  python -c '
import sys, json
cfg=json.load(sys.stdin)
api=cfg["services"]["api"]
assert api["image"] == sys.argv[1], "image"
assert api["environment"]["GROUNDTRUTH_WEBHOOKS"] == sys.argv[2], "webhook"
assert not api.get("ports"), "ports API"
assert cfg["networks"]["groundtruth"]["name"] == "gt-prod-infra_groundtruth", "réseau"
mounts = {m["target"]: m for m in api["volumes"]}
assert mounts["/data"]["source"] == "api-data", "volume"
for path in ("packs", "targets"):
    mount = mounts[f"/app/{path}"]
    assert mount["read_only"] and mount["source"].replace(chr(92), "/").lower() == f"c:/users/benja/dev/groundtruth/{path}", path
print("Compose vérifié : image",sys.argv[1],"; webhook",sys.argv[2],"; montages stables et réseau inchangés")' "$1" "$2"
}

GT_API_IMAGE="$candidate" GT_N8N_WEBHOOK_URL="$url" "${base[@]}" -f "$overlay" config --format json | audit "$candidate" "$url"
GT_API_IMAGE="$rollback" GT_N8N_WEBHOOK_URL="$old_url" "${base[@]}" -f "$overlay" config --format json | audit "$rollback" "$old_url"
docker exec gt-prod-infra-api-1 python -c 'import json,urllib.request; q=json.load(urllib.request.urlopen("http://localhost:8000/orchestration/status",timeout=5))["queue"]; assert q=={"queued":0,"running":0}, q; print("File vide")'
docker exec n8n node -e 'fetch("http://api:8000/orchestration/status",{signal:AbortSignal.timeout(5000)}).then(r=>{if(!r.ok)throw Error(r.status);console.log("GET interne n8n → API",r.status)})'
docker exec gt-prod-infra-api-1 python -c 'import urllib.request; r=urllib.request.urlopen("http://n8n:5678/healthz/readiness",timeout=5); print("Readiness interne API → n8n",r.status)'
