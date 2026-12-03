#!/usr/bin/env bash
# Test de restauration (docs/ARCHITECTURE.md § 13.4), lancé en CI et à la main.
# Sauvegarde des données fictives dans un dépôt restic TEMPORAIRE, les restaure ailleurs et compare.
#   - toujours : dossier de données (fichiers + base SQLite si sqlite3 est présent) ;
#   - si GROUNDTRUTH_DATABASE_URL est défini (et pg_dump, pg_restore, psql présents) : base Postgres,
#     restaurée dans une base temporaire (l'URL doit se terminer par /nom_de_base, sans paramètres).
# Sans restic, le test est sauté proprement (code 0).
set -euo pipefail

log() { printf '[test-restauration] %s\n' "$*" >&2; }
fail() { log "ECHEC : $*"; exit 1; }

if ! command -v restic >/dev/null 2>&1; then
  log "SKIP : restic est absent, test sauté"
  exit 0
fi

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
work="$(mktemp -d)"
restore_db=""
admin_url="${GROUNDTRUTH_DATABASE_URL:-}"

cleanup() {
  if [ -n "$restore_db" ] && [ -n "$admin_url" ]; then
    psql "$admin_url" -q -c "DROP DATABASE IF EXISTS \"$restore_db\"" >/dev/null 2>&1 || true
  fi
  rm -rf "$work"
}
trap cleanup EXIT

export RESTIC_REPOSITORY="$work/depot"
RESTIC_PASSWORD="$(od -An -N16 -tx1 /dev/urandom | tr -d ' \n')"
export RESTIC_PASSWORD
export GROUNDTRUTH_DATA_DIR="$work/data"
export BACKUP_STAGE_DIR="$work/stage"

# --- données fictives ---
mkdir -p "$GROUNDTRUTH_DATA_DIR/reports"
printf 'Rapport fictif : décision PASS, delta 0.00\n' > "$GROUNDTRUTH_DATA_DIR/reports/rapport-demo.md"
printf '{"pack": "artisans-btp", "decision": "PASS"}\n' > "$GROUNDTRUTH_DATA_DIR/verdict-demo.json"
sqlite_checked=0
if command -v sqlite3 >/dev/null 2>&1; then
  sqlite3 "$GROUNDTRUTH_DATA_DIR/groundtruth.db" \
    "CREATE TABLE runs(id INTEGER PRIMARY KEY, pack TEXT); INSERT INTO runs(pack) VALUES ('artisans-btp'), ('clinique-esthetique');"
  sqlite_checked=1
fi

pg_checked=0
if [ -n "$admin_url" ] && command -v pg_dump >/dev/null 2>&1 && command -v pg_restore >/dev/null 2>&1 \
  && command -v psql >/dev/null 2>&1; then
  psql "$admin_url" -q -v ON_ERROR_STOP=1 <<'SQL'
CREATE EXTENSION IF NOT EXISTS vector;
DROP TABLE IF EXISTS gt_test_restauration;
CREATE TABLE gt_test_restauration (id serial PRIMARY KEY, nom text, embedding vector(3));
INSERT INTO gt_test_restauration (nom, embedding) VALUES ('cas-fictif-1', '[1,2,3]'), ('cas-fictif-2', '[4,5,6]');
SQL
  pg_checked=1
else
  log "base Postgres non testée (GROUNDTRUTH_DATABASE_URL ou outils postgres absents)"
  unset GROUNDTRUTH_DATABASE_URL BACKUP_DATABASE_URL || true
fi

# --- sauvegardes : trois passages pour vérifier aussi la rétention (forget --prune) ---
for i in 1 2 3; do
  log "passage $i"
  "$here/sauvegarde.sh"
done
count="$(restic snapshots --json | grep -o '"short_id"' | wc -l)"
# restic garde le plus ancien et le plus récent instantané d'une même journée (daily et weekly) :
# la rétention a bien joué si le troisième instantané a été supprimé.
[ "$count" -ge 1 ] && [ "$count" -lt 3 ] || fail "la rétention (forget --prune) n'a pas supprimé d'instantané : $count restants sur 3"
restic check >/dev/null || fail "restic check a échoué"

# --- restauration dans un dossier neuf ---
target="$work/restauration"
restic restore latest --target "$target" >/dev/null
restored_data="$target$BACKUP_STAGE_DIR/data"
[ -d "$restored_data" ] || fail "dossier de données absent de la restauration ($restored_data)"
# la base SQLite est copiée par `.backup` (octets différents, contenu identique) : comparée à part
diff -r -x '*.db' "$GROUNDTRUTH_DATA_DIR" "$restored_data" >/dev/null || fail "les fichiers restaurés diffèrent de l'original"
log "fichiers restaurés identiques"

if [ "$sqlite_checked" -eq 1 ]; then
  n="$(sqlite3 "$restored_data/groundtruth.db" 'SELECT count(*) FROM runs')"
  [ "$n" = "2" ] || fail "base SQLite restaurée : 2 lignes attendues, trouvé $n"
  log "base SQLite restaurée : $n lignes"
fi

if [ "$pg_checked" -eq 1 ]; then
  dump="$target$BACKUP_STAGE_DIR/postgres/groundtruth.dump"
  [ -s "$dump" ] || fail "export Postgres absent de la restauration"
  restore_db="gt_restore_$$"
  psql "$admin_url" -q -v ON_ERROR_STOP=1 -c "CREATE DATABASE \"$restore_db\" TEMPLATE template0"
  pg_restore --exit-on-error --no-owner --dbname="${admin_url%/*}/$restore_db" "$dump"
  n="$(psql "${admin_url%/*}/$restore_db" -At -c 'SELECT count(*) FROM gt_test_restauration')"
  [ "$n" = "2" ] || fail "base Postgres restaurée : 2 lignes attendues, trouvé $n"
  v="$(psql "${admin_url%/*}/$restore_db" -At -c "SELECT embedding::text FROM gt_test_restauration WHERE nom = 'cas-fictif-2'")"
  [ "$v" = "[4,5,6]" ] || fail "vecteur pgvector restauré incorrect : $v"
  log "base Postgres restaurée : $n lignes, vecteur pgvector intact"
  psql "$admin_url" -q -c "DROP TABLE IF EXISTS gt_test_restauration" >/dev/null
fi

log "OK : restauration vérifiée sur un dépôt temporaire"
