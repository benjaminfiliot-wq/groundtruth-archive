# Backend Groundtruth

Depuis la racine du dépôt, avec Python 3.12 et uv.

```powershell
uv sync --project backend --python 3.12 --locked
uv run --project backend --python 3.12 --locked pytest backend/tests -q
uv run --project backend --python 3.12 --locked uvicorn groundtruth.api:app --host 127.0.0.1 --port 8100
```

L'API lit les catalogues `packs/` et `targets/` à la racine. Elle exécute les campagnes et les benchmarks en arrière-plan dans son processus. Lancez une seule instance de l'API par base, avec un seul worker Uvicorn.

## Orchestration n8n

`POST /runs` accepte `trigger` (`manuel` par défaut, `n8n-nuit`, `n8n-relance`, `ci`) et `request_id`. Réutilisez le même identifiant lors d'un nouvel essai du même appel. L'API renvoie alors l'identifiant et le statut courant de la campagne avec `duplicate: true`.

Les campagnes avec au moins une cible hors stub passent une à une dans l'ordre de mise en file. Jusqu'à quatre campagnes stub/stub peuvent s'exécuter en parallèle. Au démarrage, l'API reprend les campagnes en file et marque les exécutions interrompues `error`. Leur `failure_reason` est consultable sur `GET /runs/{id}`.

Pour surveiller l'exécution, utilisez `GET /runs?status=queued,running&since=<ISO>&limit=<n>`, `GET /reviews/queue?limit=<n>` et `GET /orchestration/status`. La surveillance vérifie la disponibilité d'Ollama via `/api/tags`, sans lancer de génération.

Pour activer l'authentification des routes POST, renseignez `GROUNDTRUTH_API_TOKEN` dans l'environnement du processus ou dans `backend/.env` (ignoré par Git) et utilisez `--env-file backend/.env` au lancement. Envoyez `Authorization: Bearer <jeton>` depuis un identifiant « Header Auth » dans n8n. Si le jeton est vide, le tableau de bord peut continuer à envoyer ses POST sans en-tête d'authentification.

```powershell
uv run --project backend --locked uvicorn groundtruth.api:app --host 127.0.0.1 --port 8100 --env-file backend/.env
uv run --project backend --extra ragas pytest backend/tests -q -m "not ollama"
```

Pour inclure les tests Postgres, renseignez `GROUNDTRUTH_TEST_POSTGRES_URL` avec l'URL d'une base de test locale avant de lancer pytest.

Les exemples suivants utilisent les données fictives des tests et fonctionnent sans Ollama.

```powershell
uv run --project backend --python 3.12 --locked groundtruth validate backend/tests/fixtures/pack
uv run --project backend --python 3.12 --locked groundtruth run --pack backend/tests/fixtures/pack --target backend/tests/fixtures/baseline.yaml
uv run --project backend --python 3.12 --locked groundtruth compare --pack backend/tests/fixtures/pack --baseline git:HEAD:backend/tests/fixtures/baseline.yaml --candidate backend/tests/fixtures/candidate.yaml --out rapport.md --json verdict.json
uv run --project backend --python 3.12 --locked groundtruth benchmark --pack backend/tests/fixtures/pack --target backend/tests/fixtures/baseline.yaml
```

La comparaison d'exemple produit `BLOCK` et renvoie le code 1. Le benchmark renvoie les métriques `block` et `block_or_warn`. L'option `--include-warn` inclut les `WARN` dans le champ `detected` de chaque mutation. La mutation `drop_prompt_line` numérote les lignes à partir de 1 et s'applique au prompt système et aux gabarits de tâche.

Les contrôles sémantiques utilisent `GROUNDTRUTH_EMBED_MODEL` (par défaut `qwen3-embedding:0.6b`). Pour activer le juge dans la CLI, ajoutez `--judge ifm/k2-horizon:0.9b`. Une répétition dont tous les contrôles sont sautés réussit par absence d'échec. Le détail de chaque contrôle sauté contient `passed: null`.

Les paramètres de service sont définis dans l'environnement du processus. Le fichier `.env.example` liste les variables disponibles.

## Comparaisons, analyse et propositions

```powershell
uv run --project backend --locked groundtruth compare --pack backend/tests/fixtures/pack --baseline backend/tests/fixtures/baseline.yaml --candidate backend/tests/fixtures/candidate.yaml --no-cache --analyze --out rapport.md --json verdict.json
uv run --project backend --locked groundtruth agents analyze --run <ID>
uv run --project backend --locked groundtruth agents design --pack packs/artisans-btp --n 5
uv run --project backend --locked pytest backend/tests -q -m ollama
```

Le CLI affiche l'identifiant de campagne sur stderr. Les verdicts WARN et BLOCK
sont analysés automatiquement par l'API et sur demande dans le CLI. Pour le
concepteur, `--logs` accepte un fichier YAML ou JSON de journaux déjà anonymisés.
Les propositions attendent une revue dans `packs/<id>/proposals/`. Lancez l'API
avec un répertoire `packs/` accessible en écriture pour utiliser le POST.

Les générations hors stub alimentent le cache Warmstart. `--no-cache` force le
recalcul et laisse le cache intact. Le test d'intégration utilise
`GROUNDTRUTH_AGENT_MODEL` (par défaut `ifm/k2-horizon:0.9b`) et le modèle d'embedding configuré
via Ollama. Définissez `GROUNDTRUTH_QDRANT_URL` pour utiliser Qdrant à la place
de l'index en mémoire.

## Évaluation Ragas

L'API de production utilise l'installation de base, comme l'image
`infra/docker/backend.Dockerfile`. Réservez l'extra `ragas` aux évaluations
locales dans un environnement Python séparé. Ragas 0.4.4 installe
`diskcache 5.6.3`, visé par l'avis `PYSEC-2026-2447` sans version corrigée
proposée par l'audit du 04/12/2026. Cet environnement d'évaluation doit
rester local, avec des données fictives et des caches de confiance.

Installez l'option `ragas` et choisissez un modèle de juge local via
`GROUNDTRUTH_JUDGE_MODEL` ou l'option CLI `--judge`. La variable a priorité
pour Ragas. Le juge K2 Horizon et le modèle d'embedding configuré passent par
`http://localhost:11434/v1` par défaut. `OLLAMA_BASE_URL` permet de viser une
autre instance Ollama. La télémétrie de la bibliothèque Ragas est désactivée.

Dans un terminal dédié, depuis la racine du dépôt :

```powershell
$env:UV_PROJECT_ENVIRONMENT = Join-Path $env:TEMP ('groundtruth-ragas-' + [guid]::NewGuid())
uv run --project backend --python 3.12 --locked --extra ragas groundtruth run --pack packs/support-rag --target targets/k2-v1-09b.yaml --judge ifm/k2-horizon:0.9b --repeats 1 --workers 1
```

Les contrôles sont sautés (`passed: null`) avec une cible stub, sans modèle de
juge configuré ou si Ollama ou le modèle requis est indisponible. `context`
contient les passages ordonnés. `{context}` insère ces passages dans le prompt.
Si le gabarit contient `{context}`, `options.context_top_k` limite le nombre de passages
transmis et évalués. `reference` est nécessaire à la précision du contexte.
La sortie JSON de `run` expose le score numérique des contrôles Ragas calculés.

Pour tester hors Ollama sous PowerShell, utilisez le même environnement
isolé et une adresse locale inactive.
Avec l'option `ragas`, les tests d'intégration de ses métriques exécutent la
bibliothèque avec des réponses HTTP simulées.

```powershell
Set-Location backend
$env:OLLAMA_BASE_URL = 'http://127.0.0.1:1'
uv run --locked --extra ragas pytest -q
```

## Stockage et recherche

SQLite conserve par défaut les campagnes, revues, benchmarks et le cache dans
`data/groundtruth.db`. Pour utiliser Postgres, définissez
`GROUNDTRUTH_DATABASE_URL` avec l'URL de votre base locale dans l'environnement
du processus. Groundtruth crée ses tables au premier usage. Le choix du moteur
ouvre une autre base sans transférer les données existantes.

`GROUNDTRUTH_VECTOR_BACKEND` accepte `memory`, `qdrant` ou `pgvector`.
Par défaut, Groundtruth choisit Qdrant si `GROUNDTRUTH_QDRANT_URL` est définie,
puis pgvector si `GROUNDTRUTH_DATABASE_URL` est définie, puis la mémoire.
Qdrant et pgvector utilisent les URL correspondantes. Pour pgvector, installez
l'extension `vector` sur le serveur et activez-la dans la base ou autorisez
le compte applicatif à la créer. Le schéma utilise 1 024 dimensions et un
index HNSW cosinus.

```powershell
uv run --project backend --locked groundtruth search --collection gt_cases --q "effraction" --k 5
uv run --project backend --locked groundtruth search --collection gt_failures --q "voyant" --k 5
Invoke-RestMethod 'http://127.0.0.1:8100/search?q=voyant&collection=gt_failures&k=5'
```

`gt_cases` cherche dans les entrées des packs. `gt_failures` cherche dans les
cas régressés des campagnes WARN ou BLOCK, y compris les verdicts déjà
enregistrés. L'analyste et le concepteur consultent les échecs du même pack.
Qdrant et pgvector indexent les nouvelles régressions à l'enregistrement du
verdict quand le modèle d'embedding est disponible. La recherche complète les vecteurs
manquants à la demande. En mémoire, l'index vectoriel est reconstruit à la demande
depuis les mêmes données persistées.

BM25 et la similarité vectorielle sont fusionnés par RRF. Les 20 premiers résultats
peuvent être reclassés par K2 Horizon via Ollama. `GROUNDTRUTH_RERANKER=none`
conserve le classement RRF. Sans embeddings, BM25 prend le relais. Une
réponse K2 invalide déclenche une note déterministe par recouvrement lexical.
Le résultat est une liste d'objets `{id, text, payload, rrf_score, rerank_score}`.

Pour la suite hors ligne, dirigez Ollama vers un port local inutilisé. Pour
tester Postgres, fournissez aussi `GROUNDTRUTH_TEST_POSTGRES_URL` dans
l'environnement vers une base de test avec pgvector et les droits de création
de schéma. Les tests marqués `postgres` sont ignorés si le service est absent.

```powershell
cd backend
$env:OLLAMA_BASE_URL = 'http://127.0.0.1:1'
uv run pytest -q
uv run pytest -q -m postgres
```

## Banc de raisonnement K2

Depuis la racine du dépôt, sur un créneau Ollama exclusif, fixer la réflexion
à `false`. Le banc émet une requête à la fois. Utiliser un fichier de rapport
par variante et par partition pour conserver les erreurs et les latences.

```powershell
$env:OLLAMA_BASE_URL = 'http://127.0.0.1:11434'
$env:GROUNDTRUTH_AGENT_THINK = 'false'
Remove-Item Env:GROUNDTRUTH_MODEL_TIMEOUT -ErrorAction SilentlyContinue
uv run --project backend --python 3.12 --locked groundtruth k2 calibrate --role all --variant 0.9b --experiment schema --split calibration --repeats 3 --out reports/k2/raisonnement/cal-schema.json
uv run --project backend --python 3.12 --locked groundtruth k2 calibrate --role all --variant 0.9b --experiment schema --split validation --repeats 3 --thresholds-from reports/k2/raisonnement/cal-schema.json --out reports/k2/raisonnement/val-schema.json
uv run --project backend --python 3.12 --locked groundtruth k2 embed-guard --profile reports/embed-guard/profile.json --out reports/embed-guard/schema.json --compare-k2 --k2-schema
```

Comparer `reference` à `schema`, puis tester `short`, `examples`, `scale`
(avec `--role judge`), `context`, `tokens` et `timeout` contre `schema`.
Choisir les réglages sur la partition de calibration. Le verdict du banc
repose sur trois répétitions des deux partitions et sur les seuils du
[contrat](../docs/ARCHITECTURE.md#152-mesurer-et-calibrer-avant-de-choisir).
Le banc utilise toujours les mêmes annotations et lie le seuil choisi pour le
juge à l’empreinte des annotations, au modèle et aux réglages de l’expérience.

En production, le garde-fou K2 provisoire cède aux règles déterministes et, si
un profil compatible est configuré, aux phases qualifiées du garde-fou par
embeddings. Pour une campagne qui exige des décisions déterministes, omettre
`--judge` et laisser `GROUNDTRUTH_K2_JUDGE_MODEL` vide. Utiliser la revue
humaine pour les cas dont l’appréciation dépend du barème. Un contrôle de juge
sauté figure avec `passed: null`.

Vérification hors Ollama depuis la racine.

```powershell
$env:OLLAMA_BASE_URL = 'http://127.0.0.1:1'
uv run --project backend --python 3.12 --locked --extra ragas pytest backend/tests -q -m 'not ollama'
```
