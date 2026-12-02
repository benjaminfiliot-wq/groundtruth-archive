# Groundtruth

**A model regression detection system that tests your AI whenever a prompt or model changes, catches quality drops, and alerts your team when something breaks.**

Système local de détection de régressions pour l'IA : à chaque changement de prompt, de modèle, d'embeddings ou de configuration, Groundtruth rejoue un jeu de tests figé, compare au comportement de référence, **bloque le changement** si la qualité baisse et **alerte l'équipe**. Neutre : chaque métier (niche) est un *Domain Pack* YAML, le cœur ne connaît aucun métier.

> **Tourne avec un modèle local** : K2 Horizon 3.7B (IFM, Apache-2.0) via Ollama, pour le système testé comme pour le juge, plus les embeddings bge-m3. Le mode `stub` ne sert qu'à la CI sans GPU.
>
> Projet candidat à l'**ASUS Agent Computer Challenge** (#ASUSAgentComputer #AgenticAI #LocalAI). Tout tourne en local : modèles via Ollama (K2 Horizon, bge-m3), aucune donnée ne quitte la machine.

## Ce qu'il fait

1. **Domain Packs** : une niche = un dossier YAML (tâches, cas de test, contrôles, seuils, règles de données personnelles). Packs fournis : artisans/BTP, clinique esthétique, industrie/logistique.
2. **Campagne** : exécute la version de référence et la version candidate du système testé sur tous les cas, plusieurs fois (le bruit des modèles est mesuré, pas ignoré).
3. **Jury** : contrôles déterministes + similarité d'embeddings (bge-m3) + juge LLM local (K2 Horizon), calibré sur des notes humaines.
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

## Matériel

Mesure de départ (mini-PC, Ryzen 5 7430U, **sans GPU dédié**, 31 Go de RAM) : K2 Horizon 3.7B tourne à **7,1 tokens/s**, soit environ **2 min 38 s par cas** (le modèle raisonne toujours avant de répondre). Une campagne réaliste (300 cas × 3 répétitions × 2 versions + jury) dépasse plusieurs jours de calcul sur CPU. Un GPU 16-32 Go permet de paralléliser le jury et de passer au modèle K2 Horizon 36B (MoE, 4B actifs).

## Statut

En construction (décembre 2026). Voir [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) pour le plan.
