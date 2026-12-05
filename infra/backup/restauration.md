# Restauration (Restic)

## Point de reprise Groundtruth + n8n

**Avant un créneau, sans interruption :** `bash infra/backup/point-logique-local.sh` ajoute au dépôt existant un instantané tagué `groundtruth-n8n-point-logique` des deux bases (dump PostgreSQL cohérent **par base**, pas de point atomique inter-bases). Il n'arrête rien, ne purge rien et n'initialise aucun dépôt. Le point `8058a1d1` du 05/12 15:52 UTC a été restauré dans deux bases temporaires : BLOCK K2 `af8484ed10334c4587e9ed20b7f26bf5`, 11 workflows, deux identifiants chiffrés. Le volume, les fichiers API et la clé n8n n'y figurent pas ; ne pas le présenter comme sauvegarde complète. Utiliser un ID ou le tag voulu, jamais `latest` sans filtre dans le dépôt partagé.

Le dépôt Groundtruth historique ne couvre **pas** n8n. Pour une sauvegarde cohérente des deux services, le responsable prépare un créneau approuvé, arrête les producteurs externes, met les écritures UI et les planifications en pause, vide la file Groundtruth et termine les exécutions n8n en cours. Depuis la racine du worktree révisé, `bash infra/backup/point-complet-local.sh --maintenance-approuvee` arrête **n8n et l'API** (pas les serveurs Postgres), fige les dumps et les archives des deux volumes, redémarre les deux conteneurs d'origine et scelle les quatre fichiers dans un seul instantané tagué `groundtruth-paire-complete`, sans purge. Le précontrôle épingle l'ancienne image ; après la bascule, revalider explicitement les références cibles avant un nouveau créneau. Sans créneau, faire au plus le dump logique des bases et le déclarer partiel.

Le 05/12, `481430f3` a passé `restic check --read-data` et `restic restore 481430f3 --target /restore --verify`. Dans le conteneur de restauration isolé, extraire `/restore/bundle/{api-data,n8n-data}.tar` dans deux destinations vides (`tar -C <destination> -xpf <archive>`) et restaurer `/restore/bundle/{groundtruth,n8n}.dump` dans deux bases neuves avec `pg_restore --exit-on-error --no-owner --no-privileges`. Le BLOCK K2 historique, 11 workflows, deux identifiants chiffrés et six enregistrements webhook ont été retrouvés. Ne pas démarrer un n8n restauré avec les services de production accessibles. Cette vérification ne déchiffre pas les identifiants de production et ne sauvegarde pas les autres services ; conserver la configuration et la clé externe n8n séparément dans le coffre.

Dans Bash Git depuis la racine du dépôt, après arrêt autorisé, avec le dépôt Restic local existant et sa configuration privée. Identifier les noms avec `docker compose ls` et `docker inspect` en ne demandant que les champs non secrets. Ne pas utiliser `set -x`.

```bash
set -euo pipefail
export MSYS_NO_PATHCONV=1
secret_env="$USERPROFILE/.groundtruth-secrets/gt-prod.env"
gt=(docker compose -p gt-prod-infra --env-file "$secret_env" -f infra/docker-compose.yml -f infra/compose.production.yml)
stage="gt-n8n-capture-$(date -u +%Y%m%dT%H%M%SZ)"
docker volume create "$stage"
# Sources inspectées : n8n arrêté, stack-local_n8n_data et base n8n sur postgres-pgvector.
bash infra/backup/capture-n8n.sh n8n postgres-pgvector n8n "$stage"
docker run --pull never --rm --network none --env-file "$secret_env" -e RESTIC_REPOSITORY=/repo \
  --mount "source=$stage,target=/bundle,readonly" \
  --mount source=gt-prod-infra_backup-repo,target=/repo --entrypoint restic gt-prod-infra-backup:local \
  backup --host groundtruth --tag groundtruth-n8n /bundle
"${gt[@]}" --profile backup run --rm --no-deps backup
"${gt[@]}" --profile backup run --rm --no-deps --entrypoint restic backup check --read-data
"${gt[@]}" --profile backup run --rm --no-deps --entrypoint restic backup snapshots
```

Consigner les **deux** IDs du créneau, images et versions Postgres/n8n, version active de `GT — API` et heure du gel, sans afficher ni recopier de jeton. Garder `N8N_ENCRYPTION_KEY` dans le coffre de récupération : elle n'est pas injectée par Restic et les `credentials_entity` chiffrés en dépendent. Si n8n utilisait une clé générée dans le volume, elle fait partie de l'archive sensible. Le volume de préparation contient des données **en clair** ; ne pas le monter ou copier sur l'hôte. Après vérification du snapshot n8n, `docker volume rm "$stage"` retire la préparation. Après succès ou incident, le responsable décide de reprendre avec les mêmes conteneurs (`docker start n8n`, `"${gt[@]}" start api`) et recontrôle disponibilité et planifications ; ne pas laisser les services arrêtés pour une restauration de test. La rétention existante ne filtre que le tag `groundtruth` ; définir séparément une rétention pour `groundtruth-n8n` et préserver les paires avant toute purge. Copier le dépôt et conserver la clé Restic hors machine dans deux emplacements distincts.

### Restauration n8n sans toucher à la production

1. Préparer un réseau Docker **interne sans port publié**, un Postgres de même version majeure et un volume vide. Ne raccorder ni au réseau n8n existant ni au réseau Groundtruth de production. Laisser les connecteurs tiers injoignables pendant le test (y compris les applications locales).
2. Restaurer l'ID n8n noté, pas simplement `latest` : `restic restore <ID_N8N> --target /restore --verify` (monter le dépôt Restic en lecture seule et utiliser `--no-lock` seulement si aucun autre processus ne sauvegarde ou ne purge). On obtient `/restore/bundle/n8n.dump` et `/restore/bundle/n8n-data.tar`.
3. Créer une base cible **neuve** (`createdb -T template0 n8n_restauree`). Rediriger `n8n.dump` en binaire sur `pg_restore --exit-on-error --no-owner --no-privileges -U <rôle-cible> -d n8n_restauree`, par exemple via `docker exec -i <postgres-isolé> pg_restore …` ; ne jamais remplacer la base `n8n` en place. Extraire `n8n-data.tar` avec `tar -C /n8n -xpf /restore/bundle/n8n-data.tar` dans le nouveau volume (root, conserver propriétaires/modes).
4. Démarrer l'image n8n exacte dans le réseau isolé, `DB_TYPE=postgresdb`, `DB_POSTGRESDB_HOST` non ambigu, `DB_POSTGRESDB_DATABASE=n8n_restauree`, volume restauré à `/home/node/.n8n` et même `N8N_ENCRYPTION_KEY` depuis le coffre si fournie par l'environnement. Lire `/healthz/readiness`, comparer versions publiées, compte des workflows, identifiants et lignes d'alertes avec l'inventaire de capture. Tester le déchiffrement via Header Auth sur une API fictive contrôlée, pas via un export de credentials en clair. Rétablir en production seulement après approbation séparée, avec l'ancienne base et l'ancien volume intacts pour le retour arrière.

`bash infra/n8n/recette-locale.sh` vérifie cette mécanique avec données et clé fictives sur un réseau interne : PostgreSQL n8n, archive du volume, dépôt Restic temporaire, nouvelle base et nouveau volume, puis appel du workflow restauré vers l'API isolée. L'API fictive reste disponible pour vérifier le rejeu de la même clé ; la restauration de Groundtruth est exercée séparément par `test-restauration.sh`.

## Restauration Groundtruth seule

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
  --entrypoint restic backup restore latest --tag groundtruth --target /restore  # ou un ID vérifié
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
docker compose exec -T postgres sh -c 'createdb -U "$POSTGRES_USER" --template=template0 groundtruth_restauree'
docker compose exec -T postgres sh -c 'pg_restore --exit-on-error --no-owner -U "$POSTGRES_USER" -d groundtruth_restauree' \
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
