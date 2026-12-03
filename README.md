# Groundtruth

**A model regression detection system that tests your AI whenever a prompt or model changes, catches quality drops, and alerts your team when something breaks.**

Système local de détection de régressions pour l'IA : à chaque changement de prompt, de modèle, d'embeddings ou de configuration, Groundtruth rejoue un jeu de tests figé, compare au comportement de référence, **bloque le changement** si la qualité baisse et **alerte l'équipe**. Neutre : chaque métier (niche) est un *Domain Pack* YAML, le cœur ne connaît aucun métier.

> **Tourne avec un modèle local**. K2 Horizon 0.9B (IFM, Apache-2.0) est le défaut de tous les rôles K2, dont le système testé et le juge. Ollama sert aussi Qwen3-Embedding 0.6B. Le mode `stub` sert aux tests et à la CI sans GPU.
>
> Projet candidat à l'**ASUS Agent Computer Challenge** (#ASUSAgentComputer #AgenticAI #LocalAI). Tout tourne en local : modèles via Ollama (K2 Horizon, Qwen3-Embedding), aucune donnée ne quitte la machine.

## Ce qu'il fait

1. **Domain Packs** : une niche = un dossier YAML (tâches, cas de test, contrôles, seuils, règles de données personnelles). Packs fournis : artisans/BTP, clinique esthétique, industrie/logistique.
2. **Campagne** : exécute la version de référence et la version candidate du système testé sur tous les cas, plusieurs fois (le bruit des modèles est mesuré, pas ignoré).
3. **Jury** : contrôles déterministes + similarité d'embeddings (Qwen3-Embedding) + juge LLM local (K2 Horizon), calibré sur des notes humaines.
4. **Statistiques** : test de McNemar exact sur les cas appariés, détection des cas instables (flaky), seuils par pack.
5. **Verdict** : `PASS`, `WARN` ou `BLOCK`, rapport Markdown/JSON, commentaire de pull request, alerte n8n/webhook.
6. **Agents** (LangGraph) : concepteur de tests, analyste de causes, garde-fou anti-injection.
7. **Le détecteur est lui-même mesuré** : Groundtruth injecte des régressions connues (mutations de prompts, changement de modèle, contexte tronqué) et des changements neutres, puis mesure sa précision, son rappel, ses faux positifs et son temps de détection.

## Architecture

```
frontend/   Tableau de bord Next.js (campagnes, cas régressés, revue humaine, avant/après)
backend/    Moteur Python + API FastAPI + CLI `groundtruth` + agents LangGraph
packs/      Domain Packs YAML (un dossier par niche)
targets/    Versions du système testé (modèle + prompts) : baseline vs candidate
infra/      Terraform (déploiement local Docker + module cloud optionnel), docker-compose
docs/       ARCHITECTURE.md (contrat entre les modules), décisions, métriques
```

Détails et contrats : [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). Règles pour les agents qui codent dans ce dépôt : [AGENTS.md](AGENTS.md).

Avec Ollama local et K2 0.9B déjà installé, lancer la comparaison de démonstration depuis la racine.

```powershell
uv run --project backend --locked groundtruth compare --pack packs/artisans-btp --baseline targets/k2-v1-09b.yaml --candidate targets/k2-v2-09b.yaml --repeats 1 --workers 1 --judge ifm/k2-horizon:0.9b
```

## Matériel

Sur le mini-PC Ryzen 5 7430U avec 31 Go de RAM et sans GPU dédié, la bande passante DDR4 limite la vitesse de génération des modèles plus lourds. Un GPU dédié doté de mémoire vidéo plus rapide permettrait de tester des campagnes avec des modèles plus lourds.

La démonstration compare deux configurations de K2 0.9B avec la réflexion coupée.

## Résultats

- Le 03/12, une campagne historique de changement de modèle vers K2 0.9B a donné deux BLOCK et un WARN sur trois packs fictifs.
- Les deux blocages viennent chacun d'une régression critique.
- Le 0.9B atteint 25,5 tok/s en génération lors de la mesure distincte sur le mini-PC.

[Voir les verdicts et les mesures détaillées](docs/BENCHMARKS.md).

## Démo en 5 minutes

Depuis la racine du dépôt, avec Python 3.12 et uv. Le premier lancement installe les dépendances.

Pour voir un blocage immédiatement, comparez les deux cibles fictives des tests. La commande affiche un rapport Markdown et renvoie le code 1 pour le verdict BLOCK.

```powershell
uv run --project backend --python 3.12 --locked groundtruth compare --pack backend/tests/fixtures/pack --baseline backend/tests/fixtures/baseline.yaml --candidate backend/tests/fixtures/candidate.yaml --repeats 1 --workers 1
```

Pour exécuter le modèle de la démo, préparez Ollama en local avec `ifm/k2-horizon:0.9b`. La commande joue une répétition par cas sur le pack artisans/BTP et affiche les résultats en JSON. Le temps de calcul dépend de la machine.

```powershell
uv run --project backend --python 3.12 --locked groundtruth run --pack packs/artisans-btp --target targets/k2-v1-09b.yaml --repeats 1 --workers 1
```

Pour ouvrir le tableau de bord, lancez l'API puis le frontend dans deux terminaux depuis la racine du dépôt. Ouvrez ensuite `http://localhost:3000`.

```powershell
uv run --project backend --python 3.12 --locked uvicorn groundtruth.api:app --host 127.0.0.1 --port 8100
```

```powershell
npm --prefix frontend ci
npm --prefix frontend run dev
```

## Statut

En construction (décembre 2026). Voir [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) pour le plan.
