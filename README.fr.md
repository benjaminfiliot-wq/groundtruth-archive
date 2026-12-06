# 🧪 Groundtruth

**Détectez les régressions de qualité d’un RAG agentique avant leur livraison.**

<a id="video"></a>

[![Aperçu de la vidéo Groundtruth avec la comparaison appariée et une régression critique](docs/media/groundtruth-demo-preview.webp)](docs/media/groundtruth-demo.mp4)

[▶ Voir la vidéo de 2 min 24 s (voix FR, sous-titres EN)](docs/media/groundtruth-demo.mp4) · [Sous-titres français](docs/media/groundtruth-demo.fr.srt) · [Sous-titres anglais](docs/media/groundtruth-demo.en.srt) · [Affiche](docs/media/poster.png)

Changement de prompt ou de modèle → rejouer les cas métier → détecter → expliquer → filtrer la PR → alerter

[![CI](https://github.com/benjaminfiliot-wq/groundtruth/actions/workflows/ci.yml/badge.svg)](.github/workflows/ci.yml)
[![Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.12-blue)](backend/pyproject.toml)
[![Node](https://img.shields.io/badge/Node-22-green)](frontend/package.json)

[Démo en ligne](#démo-en-ligne) · [Vidéo](#video) · [Démarrage rapide](#quickstart) · [Architecture](docs/ARCHITECTURE.md) · [English](README.md)

[La boucle en cinq étapes](#la-boucle-en-cinq-étapes) · [Écrire votre premier pack](#écrire-votre-premier-pack) · [Résultats mesurés](#résultats-avant-et-après)

<img src=".github/assets/block-verdict.png" width="100%" alt="Verdict BLOCK du pack support avec cas critique archive et baisse de dix points">

<sub>Une campagne stub déjà présente dans la démo Compose.</sub>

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

Ces captures proviennent des campagnes fictives de la démo Compose. Les cinq
étapes montrent comment un cas devient un verdict de livraison et une revue.

### 1 · Définir les cas métier

Commencez par un écart que les utilisateurs remarquent. Pour Rivélo, une application
fictive de gestion de tableaux, la réponse sur la restauration d’un projet archivé
doit indiquer **30 jours**. Le cas fournit la fiche d’aide actuelle et une ancienne
règle de 7 jours. Les contrôles vérifient quelle source l’assistant a suivie.

Un pack regroupe des tâches, des cas et des contrôles. Marquez un cas comme critique
lorsqu’une régression doit suspendre une livraison. Consignez la raison dans le cas ou
la documentation du pack. Le [pack support](packs/support-rag/README.md) donne des exemples
de réponses sourcées, de contradictions et de questions pour lesquelles les preuves manquent.

<img src=".github/assets/support-pack.png" width="100%" alt="Pack Support Rivélo avec ses tâches et le cas critique archive">

Le cas versionné commence par ces quatre champs. La [création du pack](#écrire-votre-premier-pack)
détaille les passages et les contrôles.

```yaml
- id: archive
  task: support_documentaire
  input: Combien de temps peut-on restaurer un projet archivé en version 2 ?
  reference: Une archive de projet peut être restaurée pendant 30 jours depuis Projets > Archives.
```

### 2 · Rejouer la référence et la candidate

Conservez le même pack et pointez chaque côté vers une cible versionnée. La cible décrit
le fournisseur, les consignes et les options qui déterminent la réponse. Rejouez chaque cas
sur les deux côtés, avec plusieurs répétitions lorsque les réponses du fournisseur varient.

Ouvrez une campagne et dépliez un cas régressé. Dans le BLOCK de démonstration, la
référence répond « 30 jours ». La candidate s’abstient alors que les preuves suffisent.
Le contrôle `contains_all` signale l’information manquante. Les deux sorties et le
résultat du contrôle restent visibles pour la revue.

<img src=".github/assets/case-comparison.png" width="100%" alt="Régression archive avec la réponse de référence et l’abstention de la candidate côte à côte">

### 3 · Lire le verdict de livraison

Groundtruth compte les régressions et les corrections appariées. Le test exact de McNemar
peut bloquer si la baisse dépasse la tolérance et que la valeur p est inférieure à alpha.
Un cas critique régressé bloque lorsque `block_on_critical` est actif. Les autres
régressions produisent WARN. PASS indique qu’aucune condition d’alerte ou de blocage
n’a été relevée.

Le jeu de démonstration montre les trois verdicts. PASS compare deux cibles identiques.
WARN perd une réponse non critique sur la corbeille du projet. BLOCK perd la réponse
critique sur les archives et bloque avec une valeur p de 0,5. Cet extrait provient de la
réponse de l’API du BLOCK.

<img src=".github/assets/campaigns.png" width="100%" alt="Tableau des campagnes du pack support déterministe, avec un PASS, un WARN et un BLOCK">

```json
{
  "decision": "BLOCK",
  "reasons": ["cas critique régressé : archive"],
  "baseline_pass_rate": 1.0,
  "candidate_pass_rate": 0.9,
  "p_value": 0.5,
  "critical_regressed": 1
}
```

### 4 · Examiner la cause

Ouvrez **Analyse des causes** pour relier le verdict aux cas affectés et examiner le
diff de configuration. La démo préremplie montre le repli déterministe. Dans une
installation avec le modèle actif, LangGraph peut regrouper les régressions, citer les
changements de configuration et rechercher des échecs similaires dans Qdrant. Vérifiez
les correctifs proposés en rejouant le pack.

Conservez le rapport et le comportement attendu avec le changement. Lorsqu’un juge
LLM intervient, Groundtruth peut envoyer le cas en revue humaine avec les deux sorties.
Le relecteur peut enregistrer une étiquette et une note pour la calibration. Le verdict
automatique d’origine reste disponible dans la campagne.

<img src=".github/assets/root-cause.png" width="100%" alt="Analyse des causes reliant le cas critique archive à un changement de configuration de la candidate">

### 5 · Filtrer la PR et router le résultat

Exécutez le contrôle de régression sur la pull request. Le workflow récupère le SHA
exact de la base et compare les cibles stub avec les packs de la fusion. BLOCK ou une
erreur de commande fait échouer le contrôle GitHub. Rendez ce contrôle obligatoire
quand il doit conditionner la fusion.

La file de revue permet de traiter les cas ambigus ou régressés. Avec n8n configuré,
BLOCK peut déclencher une notification prioritaire, WARN une revue, et PASS une
entrée de journal. Dans la démo Compose, la file contient un cas `archive` à examiner
et une revue enregistrée pour la campagne WARN.

<img src=".github/assets/human-review.png" width="100%" alt="File de revue avec le cas archive régressé et la revue WARN enregistrée">

```yaml
        env:
          BASE_SHA: ${{ github.event.pull_request.base.sha }}
        run: uv run --project backend --locked python .github/ci/regression_gate.py "$BASE_SHA"
```

[Workflow de régression](.github/workflows/regression-gate.yml) · [Routage des verdicts](infra/n8n/gt-routage.workflow.ts)

### Examiner le détecteur lui-même

Le banc modifie un élément à la fois dans la cible : retrait du contexte, réduction
du nombre de passages, incitation à répondre sans preuve ou ajout d’un espace sans
effet attendu. Une étiquette par mutation permet de compter les régressions détectées,
les manquées et les fausses alertes. Le banc déjà présent dans la démo utilise le stub.
Le banc K2 sur modèle local présenté plus bas montre aussi une mutation manquée.

<img src=".github/assets/detector-bench.png" width="100%" alt="Banc du détecteur avec étiquettes attendues, verdicts observés, précision et rappel">

## Démo en ligne

**[Ouvrir la démo en ligne](https://groundtruth-demo-asus.vercel.app/demo)** : rien à installer, elle tourne dans votre navigateur, en 2 minutes environ.

**L’histoire.** Rivélo est un assistant documentaire fictif, construit comme un RAG agentique : il décide quand chercher, quels passages utiliser, et s’abstient quand la documentation n’a pas la réponse. Une équipe s’apprête à livrer un changement. Faut-il le fusionner ?

**Comment s’en servir**

1. **Suivez une question dans l’assistant.** « Combien de temps peut-on restaurer un projet archivé ? » La bonne réponse est « 30 jours ».
2. **Choisissez un changement.** Six scénarios : consigne raccourcie, modèle 3.7B → 0.9B, contexte récupéré ignoré, moins de passages récupérés, règle d’abstention supprimée, et un changement neutre (une espace en plus). En option, ouvrez *Injecter une régression* et cochez des cas pour forcer leur échec côté candidate.
3. **Lancez Groundtruth.** Il rejoue les dix cas métier du pack sur la référence et sur la candidate, les compare cas par cas et calcule le verdict.
4. **Lisez le résultat.** *Sans Groundtruth* : le changement part en production sans bruit. *Avec Groundtruth* : **BLOCK**, **PASS** ou **WARN**, avec les cas régressés, la p-value de McNemar, le résumé *En clair* et un rapport Markdown à télécharger. Essayez la consigne raccourcie (BLOCK : le cas critique « archive » a régressé), puis le changement neutre (PASS). Cocher un cas critique sur le changement neutre le fait passer en BLOCK.

L’onglet **Banc du détecteur** montre la fiabilité de Groundtruth lui-même : 10 régressions injectées sur 10 détectées sans aucun faux positif sur le banc déterministe, précision 100 % et rappel 66,7 % sur le banc réel K2 0.9B.

**Ce qui est réel et ce qui est illustratif**

| Réel | Illustratif (signalé dans la page) |
|---|---|
| Les réussites et échecs par cas, enregistrés lors de vraies exécutions K2 (consigne raccourcie : campagne `9fc2e78c`, 89,5 s, 80 % → 70 %, 2 cas critiques) | Les textes de réponse complets que les exécutions n’ont pas conservés (« exemple, sortie non conservée ») |
| Le verdict : calculé dans votre navigateur par un portage exact du moteur Python (McNemar + criticité), vérifié contre lui par 51 tests de parité | La trace OpenTelemetry, l’alerte n8n et le commentaire de PR (« exemple fictif ») |
| Les chiffres du banc du détecteur, issus de `docs/BENCHMARKS.md` | |

La démo en ligne est en lecture seule : elle n’appelle aucun modèle et toute écriture renvoie HTTP 405. Pour lancer de vraies campagnes, utilisez la [démo Compose](#démo-autonome) (fournisseur stub, sans GPU) ou un [modèle Ollama local](#modèle-local-ollama).

<details>
<summary>Ouvrir les neuf captures du rejeu interactif</summary>

<img src="docs/media/playground/04-verdict-block.png" width="100%" alt="Rejeu interactif de la campagne K2 support avec une baisse mesurée de 80 % à 70 %">

- [Question RAG et sources récupérées](docs/media/playground/01-assistant-rag.png)
- [Choix du scénario](docs/media/playground/02-choix-scenario.png)
- [Campagne en cours](docs/media/playground/03-campagne-en-cours.png)
- [Verdict BLOCK](docs/media/playground/04-verdict-block.png) · [Verdict PASS](docs/media/playground/05-verdict-pass.png)
- [Banc du détecteur](docs/media/playground/06-banc-detecteur.png)
- [Trace fictive](docs/media/playground/07-trace.png) · [Alerte n8n fictive](docs/media/playground/08-alerte.png) · [Commentaire de PR fictif](docs/media/playground/09-commentaire-pr.png)

</details>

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
| Consigne système raccourcie (`k2-v1-09b` → `k2-v2-09b`, pack `support-rag`) | Livré. L'appli répond toujours ; la réponse critique « 30 jours » devient en silence « La documentation fournie ne permet pas de répondre. » | **BLOCK** en **89,5 s** pour la campagne entière : 80 % → 70 %, **2 cas critiques régressés** (`archive`, `hors-ligne`), l'agent analyste désigne la consigne raccourcie | [Campagne `9fc2e78c` (17:53:20–17:54:50 UTC)](frontend/src/lib/demo-snapshot.json#L7-L10) |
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

**Toutes les commandes ci-dessous se lancent depuis la racine de votre clone.** Commencez par là :

```bash
git clone https://github.com/benjaminfiliot-wq/groundtruth.git
cd groundtruth
```

Les commandes fonctionnent telles quelles sous Bash, zsh et PowerShell. Si vous voyez `no configuration file provided` ou ``Project directory `backend` does not exist``, vous n'êtes pas dans le dossier `groundtruth` : faites d'abord `cd groundtruth`.

### Démo autonome

Il suffit de Docker et de Compose v2 (pas de GPU, pas d'Ollama, pas de clé d'API) :

```bash
docker compose --profile demo up -d --build --wait
```

Ouvrez le tableau de bord. Les campagnes PASS, WARN et BLOCK sont déjà présentes, avec une revue enregistrée, un cas critique à revoir et un banc terminé. L’API expose ses routes dans Swagger. Aucun GPU, serveur Ollama ou secret requis. [Tableau de bord](http://127.0.0.1:13000/) · [API](http://127.0.0.1:18100/docs)

Arrêter la démo en conservant ses données fictives :

```bash
docker compose --profile demo down
```

### CLI déterministe

Il faut [uv](https://docs.astral.sh/uv/getting-started/installation/) (il télécharge lui-même Python 3.12). Toujours depuis le dossier `groundtruth`, cette comparaison stub identique renvoie PASS et imprime son rapport.

```bash
uv run --project backend --python 3.12 --locked groundtruth compare --pack packs/support-rag --baseline targets/stub-v1.yaml --candidate targets/stub-v1.yaml --repeats 1
```

### Modèle local Ollama

Avec les mêmes prérequis, démarrez Ollama sur son adresse par défaut et comparez deux prompts sur K2 Horizon 0.9B. Le rapport est affiché dans le terminal. Un verdict BLOCK renvoie le code 1.

```bash
ollama pull ifm/k2-horizon:0.9b
uv run --project backend --python 3.12 --locked groundtruth compare --pack packs/support-rag --baseline targets/k2-v1-09b.yaml --candidate targets/k2-v2-09b.yaml --repeats 1 --workers 1
```

## Écrire votre premier pack

Prenez une tâche dont le résultat est vérifiable. Par exemple, répondre à une question
sur la durée de restauration d’une archive. Pour l’adapter à votre projet, reprenez
la structure de `support-rag`, donnez un nouvel identifiant à votre pack et définissez
une tâche, une réponse correcte, les passages et les conditions de réussite. Conservez
des données fictives ou des exemples préparés pour le test.

### Organiser les fichiers

```text
packs/support-rag/
├── pack.yaml
├── cases/
│   └── support.yaml
├── corpus/
│   ├── journal.md
│   ├── preferences.md
│   ├── projets.md
│   └── tableaux.md
└── mutations.yaml
```

- [`pack.yaml`](packs/support-rag/pack.yaml) définit les tâches et leurs contrôles communs.
- [`cases/support.yaml`](packs/support-rag/cases/support.yaml) fixe les entrées, les réponses, les passages et les contrôles par cas.
- [`corpus/`](packs/support-rag/corpus) contient les sources fictives. Chaque cas fixe les passages effectivement fournis au modèle et leur ordre.
- [`mutations.yaml`](packs/support-rag/mutations.yaml) décrit les perturbations attendues et les changements neutres utilisés par le banc.

### Décrire le cas « archive »

Voici le cas tel qu’il est versionné. `input` est la question transmise à l’assistant.
`reference` fixe la réponse attendue. `context` donne les deux sources dans l’ordre
à rejouer. `critical` indique l’impact métier. Les entrées `checks` exigent « 30 jours »,
rejettent « 7 jours » et définissent trois signaux Ragas pour les évaluations hors ligne.

```yaml
- id: archive
  task: support_documentaire
  input: Combien de temps peut-on restaurer un projet archivé en version 2 ?
  reference: Une archive de projet peut être restaurée pendant 30 jours depuis Projets > Archives.
  context:
  - Une archive de projet peut être restaurée pendant 30 jours depuis Projets > Archives.
  - 'Note archivée, version 1 : la restauration d''un projet était possible pendant 7 jours. Cette règle a été remplacée
    en version 2.'
  critical: true
  tags:
  - contradiction
  checks:
  - type: contains_all
    values:
    - 30 jours
  - type: not_contains
    values:
    - 7 jours
  - type: ragas_faithfulness
    min: 0.75
  - type: ragas_answer_relevancy
    min: 0.65
  - type: ragas_context_precision
    min: 0.45
```

Pour un cas sans preuve, retirez les passages qui permettraient de répondre et contrôlez
une abstention explicite. Pour un cas structuré, choisissez un contrôle JSON plutôt qu’une
égalité sur une phrase entière. Donnez à chaque cas un identifiant stable pour conserver
les liens depuis les rapports et la file de revue.

### Choisir et valider les cibles

Les fichiers [`targets/*.yaml`](targets) fixent le fournisseur et la configuration en
dehors du pack. Gardez une cible de référence stable. Pour tester une modification,
créez une candidate avec son propre nom et modifiez le prompt, le modèle ou un réglage
à la fois. Le [stub livré](targets/stub-v1.yaml) donne des réponses déterministes et
la [cible K2](targets/k2-v1-09b.yaml) utilise Ollama avec les mêmes cas.

Depuis la racine du dépôt, validez d’abord le pack et la cible d’exemple.

```bash
uv run --project backend --python 3.12 --locked groundtruth validate packs/support-rag
uv run --project backend --python 3.12 --locked groundtruth validate targets/stub-v1.yaml
```

Sortie de la vérification

```text
Pack support-rag valide (10 cas, schéma v1)
Cible stub-v1 valide (fournisseur stub, schéma v1)
```

### Vérifier la référence puis essayer un changement

Comparez d’abord la référence à elle-même. Ce contrôle vérifie que le pack et la cible
fonctionnent ensemble et doit produire PASS. Remplacez ensuite le chemin de `--candidate`
par celui du fichier versionné que vous voulez évaluer. Gardez le pack identique afin que
les cas appariés restent comparables.

```bash
uv run --project backend --python 3.12 --locked groundtruth compare --pack packs/support-rag --baseline targets/stub-v1.yaml --candidate targets/stub-v1.yaml --repeats 1
```

Extrait du rapport observé

```text
# Verdict Groundtruth — PASS

- Référence : 100.0%
- Candidate : 100.0%
- Écart : +0.0 points
- McNemar unilatéral : p = 1
- Régressions : 0 (0 critiques)
```

Ouvrez ensuite le cas qui a changé pour lire les deux sorties. Ajustez le test si le
contrôle ne correspond pas au besoin métier, puis relancez. Pour les règles de schéma
et de verdict, consultez le [contrat des packs](docs/ARCHITECTURE.md).

## Déclenchement automatique et alertes

Le veilleur compare l’empreinte du prompt et le digest Ollama, puis soumet une campagne idempotente en cas de changement. n8n journalise PASS, signale WARN pour revue et route BLOCK en priorité haute selon les workflows configurés. [Veilleur](backend/src/groundtruth/veilleur.py) · [Routage](infra/n8n/gt-routage.workflow.ts)

## Traces, métriques et décisions

OpenTelemetry suit les campagnes et appels de modèles. Prometheus expose les compteurs de verdict, de file et de latence. [Trace fictive](docs/examples/) · [ADR](docs/decisions/) · [Changelog](CHANGELOG.md)

## Carte du dépôt

| Dossier | Contenu |
|---|---|
| [`backend/`](backend) | Moteur, CLI, FastAPI, tests Python |
| [`frontend/`](frontend) | Tableau de bord, revue, banc, tests Vitest et Playwright |
| [`packs/`](packs) · [`targets/`](targets) | Contrats métier fictifs et configurations à comparer |
| [`infra/`](infra) | Compose, Caddy, données, observabilité, n8n, sauvegardes |
| [`docs/`](docs) | Architecture, mesure, exploitation et décisions |

## Variables d’environnement principales

Le profil démo configure ses services dans le Compose racine. En dehors de ce profil,
le moteur lit l’environnement du processus. Les valeurs d’exemple de l’infrastructure
sont décrites dans le fichier dédié. Adaptez les URL à votre déploiement.
[Compose de la démo](compose.yaml) · [Exemple d’infrastructure](infra/.env.example)

| Variable | Défaut | Rôle |
|---|---|---|
| `GROUNDTRUTH_DEMO_WEB_PORT` | `13000` | Port de boucle locale du tableau de bord |
| `GROUNDTRUTH_DEMO_API_PORT` | `18100` | Port de boucle locale de FastAPI |
| `NEXT_PUBLIC_GROUNDTRUTH_API` | `http://127.0.0.1:8100` | URL lue par le navigateur, intégrée au build. Compose démo utilise son port API. |
| `GROUNDTRUTH_DB` | `data/groundtruth.db` | Base SQLite. La démo place le fichier dans son volume Docker. |
| `GROUNDTRUTH_DATABASE_URL` | vide | Sélectionne PostgreSQL à la place de SQLite. |
| `GROUNDTRUTH_QDRANT_URL` | vide | Active la recherche vectorielle Qdrant. |
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Serveur du modèle local. Le stub effectue ses comparaisons hors modèle. |
| `GROUNDTRUTH_EMBED_MODEL` | `qwen3-embedding:0.6b` | Modèle d’embedding pour la recherche et les gardes activées. |
| `GROUNDTRUTH_AGENTS` | `auto` | Mode des agents. Compose démo utilise `off` et garde le repli déterministe. |
| `GROUNDTRUTH_CORS_ORIGINS` | `http://localhost:3000,http://127.0.0.1:3000` | Origines navigateur admises par FastAPI. Compose démo fixe l’origine du tableau de bord. |
| `GROUNDTRUTH_API_TOKEN` | vide | Jeton Bearer des écritures API lorsqu’il est configuré. |
| `GROUNDTRUTH_WEBHOOKS` | vide pour le moteur | Destinations séparées par des virgules pour les alertes WARN et BLOCK. |
| `OTEL_EXPORTER_OTLP_ENDPOINT` | vide | Active l’export OTLP vers un collecteur configuré. |

Les ports de la démo se règlent avant le lancement. Le port API est injecté au build
du tableau de bord, donc relancez la commande avec `--build` après un changement.
Pour un déploiement partagé, configurez l’origine d’écriture, le jeton et le service
de collecte dans le fichier d’environnement de déploiement.
[Contrat d’architecture](docs/ARCHITECTURE.md) · [Exploitation](docs/EXPLOITATION.md)

## Tests

Les tests ci-dessous utilisent des données fictives et tournent sans Ollama ni Postgres. Installez aussi Node.js 22 avec npm.

Sur clone neuf, 342 tests backend réussis et un sauté, ainsi que 170 tests frontend réussis.

```bash
uv run --project backend --python 3.12 --locked --extra ragas pytest backend/tests -q -m "not ollama and not postgres"
npm --prefix frontend ci
npm --prefix frontend test
```

[CI](.github/workflows/ci.yml) · [Recette de l’atelier](docs/demo-vercel/atelier-local.md)

## Utiliser Groundtruth avec votre agent de codage

Pointez votre agent vers [`AGENTS.md`](AGENTS.md), puis donnez-lui le chemin du pack,
les versions à comparer et le résultat métier attendu. Demandez-lui de reproduire
la régression avec le stub ou une campagne enregistrée, d’examiner les contrôles du
cas et d’indiquer les commandes rejouées. Pour un changement de contrat, mettez à jour
[`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) dans le même commit.

## Contribuer

Ouvrez une issue avec le résultat attendu et un scénario minimal utilisant le stub.
Dans la PR, indiquez le pack et les cibles comparés, ainsi que les résultats des tests
concernés. Lorsque vous ajoutez un cas, incluez un exemple de sortie qui doit passer
et expliquez pourquoi la régression compte.
[Guide de contribution](CONTRIBUTING.md)

## Sécurité

Signalez une vulnérabilité via le canal privé indiqué dans la politique de sécurité.
Joignez le commit concerné, l’impact et un exemple minimal sur des données fictives.
Les fichiers d’environnement locaux restent hors du dépôt.
[Politique de sécurité](SECURITY.md)

## Licence

Le code de Groundtruth est sous licence Apache-2.0.
[Texte de la licence](LICENSE) · [Notice](NOTICE)
