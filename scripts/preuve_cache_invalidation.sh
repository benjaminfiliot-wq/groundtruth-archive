#!/usr/bin/env bash
# Invalidation réelle du cache sur K2 (une répétition, un cas) : suite de preuve_cache_froid_chaud.sh.
# Réutilise la base de cache de la campagne froide/chaude (GROUNDTRUTH_DB), dans le créneau Ollama.
#   GROUNDTRUTH_DB=<base> bash scripts/preuve_cache_invalidation.sh <dossier-travail> <dossier-sortie>
# Le dossier de travail contient mini/ (pack d'un cas), edit/ (même cas, entrée modifiée) et
# k2-v1-modifie.yaml (prompt système modifié).
set -euo pipefail

WORK="${1:?dossier de travail}"
OUT="${2:?dossier de sortie}"
: "${GROUNDTRUTH_DB:?base de cache de la campagne froide/chaude}"
unset GROUNDTRUTH_DATABASE_URL GROUNDTRUTH_QDRANT_URL GROUNDTRUTH_API_TOKEN GROUNDTRUTH_VECTOR_BACKEND
export GROUNDTRUTH_AGENTS=off GROUNDTRUTH_WEBHOOKS=
mkdir -p "$OUT"

step() {
  local name="$1" pack="$2" candidate="$3" start end
  start=$(date +%s)
  uv run --project backend --python 3.12 --locked groundtruth compare \
    --pack "$pack" --baseline targets/k2-v1-09b.yaml --candidate "$candidate" \
    --repeats 1 --workers 1 --json "$OUT/inval-$name.json" >/dev/null || [ $? -eq 1 ]
  end=$(date +%s)
  echo "$name : $(python3 -c "import json,sys;print(json.load(open(sys.argv[1]))['cache'])" "$OUT/inval-$name.json") en $((end - start)) s" \
    | tee -a "$OUT/invalidation.txt"
}

: > "$OUT/invalidation.txt"
step meme-cas-autre-dossier "$WORK/mini" targets/k2-v1-09b.yaml
step prompt-systeme-modifie "$WORK/mini" "$WORK/k2-v1-modifie.yaml"
step entree-modifiee "$WORK/edit" targets/k2-v1-09b.yaml
