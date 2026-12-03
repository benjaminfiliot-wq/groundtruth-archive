# Backend Groundtruth

Depuis la racine du dépôt, avec Python 3.12 et uv.

```powershell
uv sync --project backend --python 3.12 --locked
uv run --project backend --python 3.12 --locked pytest backend/tests -q
uv run --project backend --python 3.12 --locked uvicorn groundtruth.api:app --host 127.0.0.1 --port 8100
```

L'API lit les catalogues `packs/` et `targets/` à la racine et stocke les campagnes, les revues et les benchmarks dans `data/groundtruth.db`. Le serveur local exécute les campagnes et les benchmarks en arrière-plan dans son processus.

Les exemples suivants utilisent les données fictives des tests et fonctionnent sans Ollama.

```powershell
uv run --project backend --python 3.12 --locked groundtruth validate backend/tests/fixtures/pack
uv run --project backend --python 3.12 --locked groundtruth run --pack backend/tests/fixtures/pack --target backend/tests/fixtures/baseline.yaml
uv run --project backend --python 3.12 --locked groundtruth compare --pack backend/tests/fixtures/pack --baseline git:HEAD:backend/tests/fixtures/baseline.yaml --candidate backend/tests/fixtures/candidate.yaml --out rapport.md --json verdict.json
uv run --project backend --python 3.12 --locked groundtruth benchmark --pack backend/tests/fixtures/pack --target backend/tests/fixtures/baseline.yaml
```

La comparaison d'exemple produit `BLOCK` et renvoie le code 1. Le benchmark renvoie les métriques `block` et `block_or_warn`. L'option `--include-warn` inclut les `WARN` dans le champ `detected` de chaque mutation. La mutation `drop_prompt_line` numérote les lignes à partir de 1 et s'applique au prompt système et aux gabarits de tâche.

Les contrôles sémantiques utilisent `bge-m3`. Pour activer le juge dans la CLI, ajoutez `--judge ifm/k2-horizon:3.7b`. Une répétition dont tous les contrôles sont sautés réussit par absence d'échec. Le détail de chaque contrôle sauté contient `passed: null`.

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
`GROUNDTRUTH_AGENT_MODEL` (par défaut `ifm/k2-horizon:3.7b-q4_K_M`) et `bge-m3`
via Ollama. Définissez `GROUNDTRUTH_QDRANT_URL` pour utiliser Qdrant à la place
de l'index en mémoire.

## Évaluation Ragas

Installez l'option `ragas` et choisissez un modèle de juge local via
`GROUNDTRUTH_JUDGE_MODEL` ou l'option CLI `--judge`. La variable a priorité
pour Ragas. Le juge K2 Horizon et les embeddings `bge-m3` passent par
`http://localhost:11434/v1` par défaut. `OLLAMA_BASE_URL` permet de viser une
autre instance Ollama. La télémétrie de la bibliothèque Ragas est désactivée.

```powershell
uv sync --project backend --python 3.12 --locked --extra ragas
uv run --project backend --locked --extra ragas groundtruth run --pack packs/support-rag --target targets/k2-v1.yaml --judge ifm/k2-horizon:3.7b --repeats 1 --workers 1
```

Les contrôles sont sautés (`passed: null`) avec une cible stub, sans modèle de
juge configuré ou si Ollama ou le modèle requis est indisponible. `context`
contient les passages ordonnés. `{context}` insère ces passages dans le prompt.
Si le gabarit contient `{context}`, `options.top_k` limite le nombre de passages
transmis et évalués. `reference` est nécessaire à la précision du contexte.
La sortie JSON de `run` expose le score numérique des contrôles Ragas calculés.

Pour tester hors Ollama sous PowerShell, utilisez une adresse locale inactive.
Avec l'option `ragas`, les tests d'intégration de ses métriques exécutent la
bibliothèque avec des réponses HTTP simulées.

```powershell
Set-Location backend
$env:OLLAMA_BASE_URL = 'http://127.0.0.1:1'
uv run --locked --extra ragas pytest -q
```
