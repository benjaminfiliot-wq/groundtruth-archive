# 🧪 Groundtruth

**Détectez les régressions de qualité d’un RAG agentique avant leur livraison.**

Changement de prompt ou de modèle → rejouer les cas métier → détecter → expliquer → filtrer la PR → alerter

[![CI](https://github.com/benjaminfiliot-wq/groundtruth/actions/workflows/ci.yml/badge.svg)](.github/workflows/ci.yml)
[![Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.12-blue)](backend/pyproject.toml)
[![Node](https://img.shields.io/badge/Node-22-green)](frontend/package.json)

[Démo en ligne](https://groundtruth-demo-asus.vercel.app/demo) · [Vidéo](#video) · [Démarrage rapide](#quickstart) · [Architecture](docs/ARCHITECTURE.md) · [English](README.md)

<a id="video"></a>

> Emplacement de la vidéo de démonstration.

## Pourquoi

Un prompt raccourci peut transformer une réponse de support exacte, « 30 jours », en « La documentation fournie ne permet pas de répondre ». L’assistant répond toujours et peut passer un test de disponibilité. Groundtruth rejoue les mêmes cas sur la référence et la candidate, ce qui donne au relecteur les écarts et un verdict avant livraison.


## Comparatif

> Règle suivie : on indique seulement ce pour quoi chaque outil est **conçu** d'après sa documentation publique, et ce que Groundtruth **ajoute ou fait autrement**. On n'affirme jamais qu'un outil « ne sait pas » faire quelque chose. Plusieurs de ces outils sont complémentaires : Groundtruth utilise lui-même **Ragas** hors ligne et envoie ses traces à **Langfuse**.

### Les outils d'évaluation répondent à « cette sortie est-elle bonne ? ». Groundtruth répond à « ce changement a-t-il dégradé mon RAG agentique, et la PR doit-elle passer ? »

| Outil | Conçu pour (d'après sa doc) | Ce que Groundtruth fait autrement |
|---|---|---|
| [Promptfoo](https://www.promptfoo.dev/docs/intro/) | Matrices de tests de prompts et de modèles avec assertions, red-teaming, CLI et CI | **Référence contre candidate** appariées sur les mêmes cas métier, répétitions, **test exact de McNemar** + **criticité** métier → PASS / WARN / BLOCK, et non un taux de réussite par assertion |
| [DeepEval](https://deepeval.com/docs/getting-started) | Tests unitaires de LLM façon pytest, métriques par LLM juge | Le juge LLM est **mesuré** (83,3 % sur un jeu figé) ; sous le seuil de 85 %, il **ne bloque jamais seul** : contrôles déterministes et statistiques décident, le juge part en revue humaine |
| [Ragas](https://docs.ragas.io/) | Métriques de qualité RAG (fidélité, pertinence, précision du contexte…) | Utilisé **dans** Groundtruth comme signal hors ligne non bloquant ; la porte repose sur des statistiques appariées, car les petits juges locaux sont trop bruités pour bloquer |
| [Langfuse](https://langfuse.com/docs) / [LangSmith](https://docs.smith.langchain.com/) | Traces, jeux de données, évaluations, gestion des prompts | Groundtruth **envoie ses traces à Langfuse** (OTel) et ajoute la suite : verdict, agents d'analyse de cause, porte CI, alerte |
| [Tracely](https://github.com/jwuthri-cloud/Tracely-ai) | Transformer les échecs vus en production en tests de régression, porte CI, alertes | Même philosophie de boucle ; Groundtruth agit **avant la production** à partir de packs métier, ajoute le verdict statistique apparié et un **veilleur** qui suit l'empreinte du prompt et du digest du modèle |
| [reg-suit](https://github.com/reg-viz/reg-suit) | Tests de régression visuelle sur captures, rapports en CI | Même idée (comparer avant/après, rapporter en CI), appliquée aux **réponses d'un LLM** plutôt qu'aux pixels |

### Ce qu'on trouve rarement réuni

1. **Un verdict avec une p-value, pas une impression.** Test exact de McNemar apparié sur des répétitions ; un cas critique qui régresse bloque quelle que soit la p-value.
2. **Une analyse agentique.** Des agents LangGraph (garde-fou → juge → analyste → concepteur de tests → rapporteur) expliquent *pourquoi* ça a régressé, grâce à un RAG sur l'historique des échecs, et proposent de nouveaux cas.
3. **Un déclenchement automatique.** Le veilleur repère une consigne modifiée ou un nouveau digest de modèle et lance la campagne tout seul.
4. **100 % local, sur CPU.** K2 Horizon 0.9B et Qwen3-Embedding 0.6B via Ollama ; aucune clé d'API, aucune donnée ne sort de la machine. Le fournisseur `stub` rend la CI déterministe et gratuite.
5. **Honnête sur lui-même.** Le détecteur est mesuré avec des régressions injectées (rappel, précision, faux positifs, temps de détection), et ses limites sont publiées.

## La boucle en cinq étapes

1. **Définir les cas métier.** Le pack associe questions, sources, contrôles et criticité. [`support-rag`](packs/support-rag/README.md)
2. **Rejouer les deux versions.** Comparer les sorties et les contrôles par cas, avec des répétitions.
3. **Lire le verdict.** Le test exact de McNemar mesure la baisse appariée. Une régression critique peut bloquer à elle seule. **PASS / WARN / BLOCK**
4. **Examiner la cause.** LangGraph orchestre les rôles d’assistance. L’analyste peut consulter l’historique des échecs et proposer des pistes à vérifier.
5. **Appliquer le verdict.** La porte CI bloque la PR sur BLOCK. Le routage n8n signale WARN ou BLOCK quand il est configuré.

## Architecture

Le système testé peut choisir une source, reformuler une requête, retenter la récupération ou s’abstenir. Le pack support mesure la réponse et l’abstention sur des passages documentaires, y compris les contradictions et les pièces manquantes.

```mermaid
flowchart LR
  subgraph RAG[RAG agentique]
    Query --> Router --> Retrieval --> Evidence{Evidence?}
    Evidence -- Retry --> Router
    Evidence --> Answer[Réponse ou abstention]
  end
  subgraph GT[Groundtruth]
    API[FastAPI] --> Compare[Évaluation appariée]
    Compare --> DB[(SQLite / Postgres)]
    Compare --> Graph[LangGraph agents]
    Graph --> History[(Qdrant + Qwen3-Embedding)]
    Graph --> K2[K2 Horizon 0.9B / Ollama]
    Compare --> CI[Porte CI]
    Compare --> N8N[Alertes n8n]
    Graph --> OTel[OpenTelemetry / Langfuse]
    API --> Metrics[Prometheus / Grafana]
    Caddy --> API
    Kuma --> Caddy
    DB --> Restic
  end
  Compare --> Query
```

[Contrat d’architecture](docs/ARCHITECTURE.md)


## Résultats avant et après

> Chaque chiffre provient d'une exécution enregistrée de ce dépôt. Les packs sont fictifs et il n'y a aucune donnée personnelle. Les essais sur modèle réel utilisent **K2 Horizon 0.9B** via Ollama, sur CPU uniquement.

### Le problème, mesuré

La colonne « Sans Groundtruth » illustre le risque sans porte de régression. La colonne « Avec Groundtruth » contient les mesures.

| Changement livré à l'assistant RAG agentique | Sans Groundtruth | Avec Groundtruth | Source |
|---|---|---|---|
| Consigne système raccourcie (`k2-v1-09b` → `k2-v2-09b`, pack `support-rag`) | Livré. L'appli répond toujours ; la réponse critique « 30 jours » devient en silence « La documentation fournie ne permet pas de répondre. » | **BLOCK** en **80,6 s** : 80 % → 70 %, **2 cas critiques régressés** (`archive`, `hors-ligne`), l'agent analyste désigne la consigne raccourcie | [Essai à froid](docs/BENCHMARKS.md#cache-warmstart-sur-k2-réel) · [Campagne `9fc2e78c`](docs/ARCHITECTURE.md#14-état) |
| Changement de modèle K2 3.7B q4 → 0.9B (`artisans-btp`) | Livré ; le modèle plus rapide semble correct sur un essai rapide | **BLOCK** : 87,5 % → 62,5 %, 6 cas régressés dont le critique `rep-prospect-pii` | `docs/BENCHMARKS.md` ligne 71 |
| K2 3.7B q4 → 0.9B (`industrie-logistique`) | Livré | **BLOCK** : 77,8 % → 55,6 %, critique `email-reclamation` régressé | ligne 73 |
| K2 3.7B q4 → 0.9B (`clinique-esthetique`) | Livré | **WARN** : 90 % → 60 %, aucun cas critique ; McNemar p = 0,125 → revue humaine, pas de blocage | ligne 72 |
| Consigne modifiée sur disque, personne ne lance les tests | Personne ne s'en aperçoit | Le **veilleur** calcule toutes les 5 min une empreinte (consigne + digest du modèle Ollama) et a lancé seul la campagne `bf2814a8` (47 s, PASS, 25 observations Langfuse) | `CHANGELOG.md`, PR #59 |

### Qualité du détecteur

| Mesure | Banc de régressions injectées, stub, 4 packs | Banc, **K2 0.9B réel**, `support-rag` |
|---|---:|---:|
| Régressions injectées / changements neutres | 10 / 5 | 3 / 1 |
| **Rappel de détection** | **100 %** (10/10 : 9 BLOCK, 1 WARN) | **66,7 %** (2/3 : `contexte-ignore` et `reponse-sans-source` détectés ; `top-k-reduit` passe) |
| **Précision de détection** | **100 %** | **100 %** |
| **Faux positifs** | **0** (5/5 neutres en PASS) | **0** (`espace-final` en PASS) |
| **Erreurs critiques** | toute régression critique injectée → BLOCK | 2 BLOCK, cas critiques nommés |
| **Temps de détection** | quelques secondes (sans modèle) | **40,6 s** en moyenne par mutation (206,8 s pour tout le banc) |
| Source | [Banc hors ligne](docs/benchmarks/evaluations-finales/CLOTURE.md#vérification-hors-ligne) | [Banc K2](docs/benchmarks/evaluations-finales/CLOTURE.md#banc-de-mutations-k2-réel--2-régressions-détectées-sur-3) · [Résultats bruts](docs/benchmarks/evaluations-finales/cloture-bruts/mutations-k2.json) |

### Vitesse et honnêteté

| Mesure | Avant | Après | Source |
|---|---:|---:|---|
| Relancer une campagne inchangée (cache Warmstart, K2 réel) | 80,6 s | **3,5 s** (résultats par cas et décision identiques, compteurs de cache modifiés) | [Mesures du cache Warmstart](docs/BENCHMARKS.md#cache-warmstart-sur-k2-réel) |
| Garde-fou (règles + Qwen3-Embedding), jeu de validation | — | précision **100 %**, rappel **100 %** (16 entrées, 32 sorties ; petit jeu) | `docs/ARCHITECTURE.md` ligne 531 |
| Juge LLM K2 0.9B (température 0) | — | précision **83,3 %**, rappel **83,3 %** : **sous le seuil de 85 %, donc revue humaine systématique** | `CLOTURE.md` ligne 7 |

**Limites, dites d'emblée.** Le banc sur modèle réel est petit (un pack, 3 régressions) : un rappel de 66,7 % n'est pas une estimation générale. Le juge 0.9B n'est pas qualifié et ne bloque donc jamais seul. Ragas ne tourne que hors ligne (2 BLOCK sur 4 étaient des faux positifs avec le juge 0.9B).

## Les briques du projet

| Brique | Rôle |
|---|---|
| [FastAPI / CLI](backend/src/groundtruth) | Campagnes, contrôles appariés, rapports et revue |
| [Next.js](frontend) | Tableau de bord, campagnes, revue et banc |
| [Packs et cibles](packs) · [Targets](targets) | Cas métier fictifs et versions à comparer |
| [LangGraph](backend/src/groundtruth/agents.py) · [Qdrant](backend/src/groundtruth/retrieval.py) | Analyse et recherche d’échecs antérieurs |
| [n8n](infra/n8n) · [OpenTelemetry](backend/src/groundtruth/telemetry.py) · [Observability](infra/observability) | Alertes, traces et métriques |
| [Compose](infra/docker-compose.yml) · [Caddy](infra/caddy) · [Restic](infra/backup) | Services locaux, TLS, surveillance et sauvegarde |

<a id="quickstart"></a>

## Démarrage rapide

### Démo autonome

Depuis la racine d’un clone, avec Docker et Compose v2 :

```console
docker compose --profile demo up -d --build --wait
```

Ouvrez le tableau de bord. Les campagnes PASS, WARN et BLOCK sont déjà présentes, avec une revue enregistrée, un cas critique à revoir et un banc terminé. L’API expose ses routes dans Swagger. Aucun GPU, serveur Ollama ou secret requis. [Tableau de bord](http://127.0.0.1:13000/) · [API](http://127.0.0.1:18100/docs)

Arrêter la démo en conservant ses données fictives :

```console
docker compose --profile demo down
```

### CLI déterministe

Installez uv et Python 3.12. Cette comparaison stub identique renvoie PASS et imprime son rapport.

```console
uv run --project backend --python 3.12 --locked groundtruth compare --pack packs/support-rag --baseline targets/stub-v1.yaml --candidate targets/stub-v1.yaml --repeats 1
```

### Modèle local Ollama

Avec les mêmes prérequis, démarrez Ollama sur son adresse par défaut et comparez deux prompts sur K2 Horizon 0.9B. Le rapport est affiché dans le terminal. Un verdict BLOCK renvoie le code 1.

```console
ollama pull ifm/k2-horizon:0.9b
uv run --project backend --python 3.12 --locked groundtruth compare --pack packs/support-rag --baseline targets/k2-v1-09b.yaml --candidate targets/k2-v2-09b.yaml --repeats 1 --workers 1
```

## Porte de régression sur les PR

Extrait du workflow de régression. Le job compare les cibles stub de la base et de la PR avec les packs de la fusion. Un BLOCK ou une erreur fait échouer le contrôle GitHub. [Workflow](.github/workflows/regression-gate.yml)

```yaml
        env:
          BASE_SHA: ${{ github.event.pull_request.base.sha }}
        run: uv run --project backend --locked python .github/ci/regression_gate.py "$BASE_SHA"
```

## Déclenchement automatique et alertes

Le veilleur compare l’empreinte du prompt et le digest Ollama, puis soumet une campagne idempotente en cas de changement. n8n journalise PASS, signale WARN pour revue et route BLOCK en priorité haute selon les workflows configurés. [Veilleur](backend/src/groundtruth/veilleur.py) · [Routage](infra/n8n/gt-routage.workflow.ts)

## Traces, métriques et décisions

OpenTelemetry suit les campagnes et appels de modèles. Prometheus expose les compteurs de verdict, de file et de latence. [Trace fictive](docs/examples/) · [ADR](docs/decisions/) · [Changelog](CHANGELOG.md)

## Carte du dépôt et configuration

Le moteur et l’API résident dans `backend/`, le tableau de bord dans `frontend/`, les cas métier dans `packs/`, les cibles dans `targets/`, et le déploiement dans `infra/`.

| Variable | Valeur ou rôle |
|---|---|
| `GROUNDTRUTH_DEMO_WEB_PORT` / `GROUNDTRUTH_DEMO_API_PORT` | `13000` / `18100` |
| `OLLAMA_BASE_URL` | `http://localhost:11434` |
| `GROUNDTRUTH_DB` | Chemin de la base SQLite |
| `GROUNDTRUTH_DATABASE_URL` / `GROUNDTRUTH_QDRANT_URL` | Services Postgres et Qdrant facultatifs |
| `GROUNDTRUTH_EMBED_MODEL` | `qwen3-embedding:0.6b` |
| `GROUNDTRUTH_API_TOKEN` / `GROUNDTRUTH_WEBHOOKS` | Authentification en écriture et destinations d’alerte, selon le déploiement |

[Configuration d’infrastructure](infra/.env.example)

## Tests

Les tests ci-dessous utilisent des données fictives et tournent sans Ollama ni Postgres. Installez aussi Node.js 22 avec npm.

Sur clone neuf, 342 tests backend réussis et un sauté, ainsi que 111 tests frontend réussis.

Dans Windows PowerShell, utilisez le lanceur `npm.cmd` ci-dessous. Sous Linux et macOS, utilisez `npm`.

```console
uv run --project backend --python 3.12 --locked --extra ragas pytest backend/tests -q -m "not ollama and not postgres"
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend test
```

[CI](.github/workflows/ci.yml) · [Contribuer](CONTRIBUTING.md) · [Sécurité](SECURITY.md) · [Apache-2.0](LICENSE) · [Notice](NOTICE)
