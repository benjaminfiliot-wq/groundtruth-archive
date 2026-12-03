# Règles pour les agents (Claude Code, Codex, Hermes, T3 Code, K2 Horizon)

Lis d'abord `README.md` puis `docs/ARCHITECTURE.md` : c'est le contrat. Ne change pas un contrat (schéma de pack, API, format de verdict) sans le mettre à jour dans `docs/ARCHITECTURE.md` dans le même commit.

## Périmètre
- Travaille uniquement dans le dossier qui t'est attribué (`backend/`, `frontend/`, `infra/`, `packs/`). Ne modifie pas le travail des autres.
- Données : **uniquement fictives**. Aucun vrai nom, téléphone, e-mail, adresse ni donnée client. Aucun secret dans le dépôt (`.env` ignoré, fournir `.env.example`).
- Local d'abord : les modèles passent par Ollama (`http://localhost:11434`), modèle `ifm/k2-horizon:0.9b`, embeddings `bge-m3`. Pas d'API payante.
- Tout doit fonctionner **sans** Ollama en CI : prévoir le fournisseur `stub` et sauter proprement (pas d'échec) les contrôles qui demandent un service absent.

## Qualité
- Python 3.12, `uv`, `pytest` ; TypeScript strict pour le frontend. Tests à côté du code, verts avant chaque commit.
- Commits petits, messages clairs en français, au présent (« ajoute le contrôle json_valid »).
- `set -o pipefail` dans les scripts qui enchaînent des commandes ; vérifier que l'index Git n'est pas vide avant de commiter ; ne jamais ajouter de gros fichiers (modèles, images lourdes, `node_modules`, `.venv`).
- Langue : documentation et messages utilisateur en français ; identifiants de code en anglais.

## Fin de tâche
- Mettre à jour `docs/ARCHITECTURE.md` (section « État ») avec ce qui est fait et vérifié.
- Indiquer les commandes exactes pour lancer et tester ce que tu as livré.
