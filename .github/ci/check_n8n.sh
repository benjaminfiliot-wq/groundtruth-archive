#!/usr/bin/env bash
set -euo pipefail

shopt -s nullglob
workflows=(infra/n8n/gt-*.workflow.ts)
if (( ${#workflows[@]} < 9 )); then
  echo 'Les neuf sources SDK Groundtruth sont requises.' >&2
  exit 1
fi

for workflow in "${workflows[@]}"; do
  node --check "$workflow"
  if [[ -f infra/n8n/render-workflow.mjs || -f infra/n8n/gt-config.ts ]]; then
    GROUNDTRUTH_N8N_API_URL=http://fixture.invalid:8000 node infra/n8n/render-workflow.mjs "$workflow" |
      node --input-type=module --check
  fi
done
printf '%s sources n8n vérifiées, sans les exécuter.\n' "${#workflows[@]}"
