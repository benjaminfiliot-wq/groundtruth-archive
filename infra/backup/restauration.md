# Restauration (Restic)

Contrat : `docs/ARCHITECTURE.md` § 13.4. Chaque instantané Restic (hôte `groundtruth`, étiquette `groundtruth`) contient, sous le dossier de préparation
(`/tmp/groundtruth-sauvegarde` par défaut) :

```
postgres/groundtruth.dump   export pg_dump au format custom (si Postgres était configuré)
data/                       copie du dossier de données de l'API (SQLite, rapports)
```

Les commandes ci-dessous supposent le profil `backup` (image avec restic et pg_dump 17) ; hors Docker, exporter les mêmes variables et appeler `restic`
directement. Le dépôt et le mot de passe sont lus dans l'environnement (`RESTIC_REPOSITORY`, `RESTIC_PASSWORD`) : sans mot de passe, rien n'est récupérable.

## 1. Lister les instantanés

```bash
cd infra
docker compose --profile backup run --rm --no-deps --entrypoint restic backup snapshots
```

## 2. Restaurer dans un dossier neuf

Le dépôt par défaut est le volume `backup-repo` ; monter un dossier hôte pour récupérer les fichiers :

```bash
mkdir -p restauration
docker compose --profile backup run --rm --no-deps -v "$PWD/restauration:/restore" \
  --entrypoint restic backup restore latest --target /restore          # ou un identifiant d'instantané
# résultat : restauration/tmp/groundtruth-sauvegarde/{postgres,data}
```

Vérifier avant de remplacer quoi que ce soit : `restic check`, puis lister le contenu (`ls restauration/tmp/groundtruth-sauvegarde`).

## 3. Remettre les données de l'API

Arrêter l'API (`docker compose stop api`), puis copier `data/` dans le volume `api-data` :

```bash
docker run --rm -v infra_api-data:/data -v "$PWD/restauration/tmp/groundtruth-sauvegarde/data:/src:ro" alpine:3 \
  sh -c 'cp -a /src/. /data/'
docker compose start api
```

(Le nom du volume dépend du projet compose : `docker volume ls | grep api-data`.)

## 4. Remettre la base Postgres

Dans une base **vide** (le serveur doit fournir pgvector : image du profil `postgres`) :

```bash
docker compose --profile postgres up -d --wait postgres
docker compose exec -T postgres sh -c 'psql -U "$POSTGRES_USER" -d postgres -c "DROP DATABASE IF EXISTS groundtruth" -c "CREATE DATABASE groundtruth TEMPLATE template0"'
docker compose exec -T postgres sh -c 'pg_restore --exit-on-error --no-owner -U "$POSTGRES_USER" -d groundtruth' \
  < restauration/tmp/groundtruth-sauvegarde/postgres/groundtruth.dump
```

L'export contient `CREATE EXTENSION vector` : la base cible doit donc être créée à partir de `template0` (pas de l'extension déjà présente).
Redémarrer ensuite l'API avec `GROUNDTRUTH_DATABASE_URL` pointant sur cette base.

## 5. Tester la restauration

`backup/test-restauration.sh` automatise ce parcours sur un **dépôt temporaire** et des données fictives : trois sauvegardes (pour exercer
`forget --prune`), `restic check`, restauration dans un dossier neuf, comparaison des fichiers, de la base SQLite et d'une base Postgres temporaire
(table avec colonne `vector(3)`). Il tourne en CI (job `phase3`) et à la main :

```bash
docker compose --profile postgres up -d --wait postgres
docker compose --profile backup run --rm --no-deps \
  -e GROUNDTRUTH_DATABASE_URL=postgresql://groundtruth:groundtruth@postgres:5432/groundtruth \
  --entrypoint /backup/test-restauration.sh backup
```

Refaire ce test après tout changement de version de Postgres, de Restic ou de `sauvegarde.sh`.

## Limites connues

- La copie du dossier `data/` d'une base SQLite en cours d'écriture passe par `sqlite3 .backup` ; si le volume est monté en lecture seule et que la base est en
  mode WAL, SQLite peut ne pas pouvoir l'ouvrir : le script le signale et garde la copie brute (cohérente seulement si l'API est arrêtée ou inactive).
- Le dépôt par défaut vit sur la même machine : copier régulièrement le dépôt (`restic copy`, `rclone`) vers un autre support.
- La rétention (`--keep-daily 7 --keep-weekly 4`) garde le plus ancien et le plus récent instantané d'une journée ; un seul passage par jour suffit.
