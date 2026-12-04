#!/usr/bin/env bash
# Campagne K2 froide puis chaude sur le pack court support-rag (10 cas, 1 répétition, 1 worker).
# À lancer dans le créneau Ollama. Base de cache neuve : la première passe est froide par construction.
#   bash scripts/preuve_cache_froid_chaud.sh docs/benchmarks/embeddings-cache
set -euo pipefail

OUT="${1:?dossier de sortie}"
mkdir -p "$OUT"
unset GROUNDTRUTH_DATABASE_URL GROUNDTRUTH_QDRANT_URL GROUNDTRUTH_API_TOKEN GROUNDTRUTH_VECTOR_BACKEND
CACHE_DIR="$(mktemp -d)"
# Python natif sous Windows ne comprend pas /tmp : chemin natif quand cygpath existe.
if command -v cygpath >/dev/null; then CACHE_DIR="$(cygpath -m "$CACHE_DIR")"; fi
export GROUNDTRUTH_DB="${GROUNDTRUTH_DB:-$CACHE_DIR/cache-reel.db}"
export GROUNDTRUTH_AGENTS=off GROUNDTRUTH_WEBHOOKS=
rm -f "$GROUNDTRUTH_DB"
echo "base de cache : $GROUNDTRUTH_DB"

run() {
  local name="$1"; shift
  local start end
  start=$(date +%s.%N)
  # Le code 1 de compare signale un BLOCK, pas une erreur : seul le code 2 est une panne.
  uv run --project backend --python 3.12 --locked groundtruth compare \
    --pack packs/support-rag --baseline targets/k2-v1-09b.yaml --candidate targets/k2-v2-09b.yaml \
    --repeats 1 --workers 1 --json "$OUT/$name.json" --out "$OUT/$name.md" "$@" || [ $? -eq 1 ]
  end=$(date +%s.%N)
  echo "$name : $(awk "BEGIN{printf \"%.1f\", $end - $start}") s" | tee -a "$OUT/chronos.txt"
  curl -s localhost:11434/api/ps > "$OUT/$name.ps.json"
}

: > "$OUT/chronos.txt"
run froid
run chaud
