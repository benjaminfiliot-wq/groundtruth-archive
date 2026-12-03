#!/usr/bin/env bash
# Sauvegarde Groundtruth (docs/ARCHITECTURE.md § 13.4) :
#   1. pg_dump de la base Postgres (si une URL est fournie) ;
#   2. copie du dossier de données (SQLite, rapports) ;
#   3. restic backup du tout ;
#   4. restic forget --keep-daily 7 --keep-weekly 4 --prune.
#
# Tout est lu dans l'environnement, rien n'est écrit en dur :
#   RESTIC_REPOSITORY            dépôt restic (dossier, s3:..., sftp:...) — obligatoire
#   RESTIC_PASSWORD              mot de passe du dépôt (ou RESTIC_PASSWORD_FILE / RESTIC_PASSWORD_COMMAND)
#   GROUNDTRUTH_DATABASE_URL     URL Postgres à sauvegarder (ou BACKUP_DATABASE_URL) ; vide = pas de pg_dump
#   GROUNDTRUTH_DATA_DIR         dossier de données (défaut : data)
#   BACKUP_STAGE_DIR             dossier de préparation (défaut : ${TMPDIR:-/tmp}/groundtruth-sauvegarde)
# Autres variables restic (AWS_ACCESS_KEY_ID, etc.) sont transmises telles quelles.
set -euo pipefail

log() { printf '[sauvegarde] %s\n' "$*" >&2; }
die() { log "ERREUR : $*"; exit 1; }

: "${RESTIC_REPOSITORY:?définir RESTIC_REPOSITORY (dépôt restic)}"
if [ -z "${RESTIC_PASSWORD:-}" ] && [ -z "${RESTIC_PASSWORD_FILE:-}" ] && [ -z "${RESTIC_PASSWORD_COMMAND:-}" ]; then
  die "définir RESTIC_PASSWORD, RESTIC_PASSWORD_FILE ou RESTIC_PASSWORD_COMMAND"
fi
command -v restic >/dev/null 2>&1 || die "restic est introuvable dans le PATH"

DATA_DIR="${GROUNDTRUTH_DATA_DIR:-data}"
DATABASE_URL="${BACKUP_DATABASE_URL:-${GROUNDTRUTH_DATABASE_URL:-}}"
STAGE_DIR="${BACKUP_STAGE_DIR:-${TMPDIR:-/tmp}/groundtruth-sauvegarde}"
# Hôte et chemin fixes : restic regroupe les instantanés par hôte et chemin, or le nom d'hôte
# d'un conteneur change à chaque lancement et la rétention ne s'appliquerait plus.
HOST_TAG="groundtruth"

case "$STAGE_DIR" in
  ""|"/"|".") die "BACKUP_STAGE_DIR invalide : « $STAGE_DIR »" ;;
esac
rm -rf "$STAGE_DIR"
mkdir -p "$STAGE_DIR"
trap 'rm -rf "$STAGE_DIR"' EXIT

saved=0

if [ -n "$DATABASE_URL" ]; then
  command -v pg_dump >/dev/null 2>&1 || die "pg_dump est introuvable alors qu'une URL Postgres est fournie"
  mkdir -p "$STAGE_DIR/postgres"
  log "pg_dump de la base Postgres"
  pg_dump --format=custom --no-owner --no-privileges --file="$STAGE_DIR/postgres/groundtruth.dump" "$DATABASE_URL"
  saved=1
else
  log "pas d'URL Postgres : pg_dump sauté"
fi

if [ -d "$DATA_DIR" ]; then
  log "copie du dossier de données : $DATA_DIR"
  mkdir -p "$STAGE_DIR/data"
  cp -a "$DATA_DIR/." "$STAGE_DIR/data/"
  # Une base SQLite copiée à chaud peut être incohérente : on la remplace par une copie
  # faite par SQLite lui-même quand sqlite3 est disponible (sinon la copie brute est gardée).
  if command -v sqlite3 >/dev/null 2>&1; then
    while IFS= read -r -d '' db; do
      rel="${db#"$DATA_DIR"/}"
      copy="$STAGE_DIR/data/$rel"
      if sqlite3 "$db" ".backup '$copy.tmp'" 2>/dev/null; then
        mv "$copy.tmp" "$copy"
        log "base SQLite copiée de façon cohérente : $rel"
      else
        rm -f "$copy.tmp"
        log "avertissement : copie cohérente impossible pour $rel, copie brute conservée"
      fi
    done < <(find "$DATA_DIR" -type f -name '*.db' -print0)
  fi
  saved=1
else
  log "dossier de données absent ($DATA_DIR) : copie sautée"
fi

[ "$saved" -eq 1 ] || die "rien à sauvegarder (ni base Postgres, ni dossier de données)"

if ! restic cat config >/dev/null 2>&1; then
  log "dépôt restic absent ou illisible : restic init"
  restic init
fi

log "restic backup"
restic backup --host "$HOST_TAG" --tag groundtruth "$STAGE_DIR"

log "restic forget --keep-daily 7 --keep-weekly 4 --prune"
restic forget --host "$HOST_TAG" --tag groundtruth --group-by host,tags \
  --keep-daily 7 --keep-weekly 4 --prune

log "terminé"
