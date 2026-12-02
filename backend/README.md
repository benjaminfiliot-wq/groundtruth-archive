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
