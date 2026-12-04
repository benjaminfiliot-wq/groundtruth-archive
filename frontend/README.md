# Frontend Groundtruth

Tableau de bord en français (Next.js App Router, TypeScript strict, Tailwind v4). Contrat : `docs/ARCHITECTURE.md` (§4.1, §6, §7).

## Lancer

```bash
cd frontend
npm install
cp .env.example .env.local      # facultatif : NEXT_PUBLIC_GROUNDTRUTH_API (défaut http://127.0.0.1:8100)
                                #              NEXT_PUBLIC_GRAFANA_URL (défaut http://localhost:3001)
npm run dev                     # http://localhost:3000
```

Par défaut, une erreur de l'API reste visible. Pour autoriser le repli sur les données fictives, définissez explicitement `NEXT_PUBLIC_GROUNDTRUTH_DEMO=true` dans `.env.local` avant de lancer Next.js. Le bandeau indique que le repli est autorisé et les vues qui l'utilisent signalent les données de démonstration. La valeur est figée au build de production.

## Servir le build derrière Caddy

Depuis la racine du dépôt, sur un poste où Caddy et l'API locale sont disponibles. L'API écoute sur `127.0.0.1:8100`. L'adresse `/gt-api` permet au navigateur de joindre l'API sur la même origine HTTPS que l'interface.

```powershell
npm.cmd --prefix frontend ci
$env:NEXT_PUBLIC_GROUNDTRUTH_API = '/gt-api'
$env:NEXT_PUBLIC_GROUNDTRUTH_DEMO = 'false'
npm.cmd --prefix frontend run build
npm.cmd --prefix frontend start -- --hostname 127.0.0.1
```

Dans un second terminal, configurez le nom local et lancez Caddy. Ce fichier couvre le déploiement autonome du frontend. Pour la pile Compose, consultez le §13.4 de l'architecture.

```powershell
$env:GT_FRONTEND_SITE = 'localhost:17443'
caddy validate --config frontend/Caddyfile --adapter caddyfile
caddy run --config frontend/Caddyfile --adapter caddyfile
```

Installez l'autorité locale de Caddy sur les postes autorisés pour ouvrir `https://localhost:17443`. Caddy écoute par défaut sur `127.0.0.1` dans cette configuration. Changez l'interface avec `GT_FRONTEND_BIND` et les destinations avec `GT_FRONTEND_UPSTREAM` et `GT_API_UPSTREAM`. Les réglages `NEXT_PUBLIC_*` sont publics et réservés aux URL et au mode démo. Pour les écritures derrière Caddy, renseignez `GROUNDTRUTH_WRITE_ORIGIN=https://localhost:17443` dans l'environnement du serveur Next. Il utilise `GROUNDTRUTH_API_INTERNAL_URL` (par défaut `http://127.0.0.1:8100`) et, si FastAPI l'exige, le même `GROUNDTRUTH_API_TOKEN` que le backend. Ce jeton est lu au démarrage côté serveur. Voir [le guide d'exploitation](../docs/EXPLOITATION.md#démarrer) pour la pile protégée.

Next applique une CSP avec un nonce par page dans le build de production. Ce rendu dynamique permet l'hydratation et la navigation. Caddy transmet cette politique et ajoute HSTS, la politique de référent et les en-têtes de protection du navigateur.

Vérification Chromium derrière Caddy, incluant axe et les captures dans `frontend/test-results/` :

```powershell
npm.cmd --prefix frontend exec -- playwright install chromium
$env:GROUNDTRUTH_PROD_URL = 'https://localhost:17443'
npm.cmd --prefix frontend run e2e:production
```

Pour la panne réelle, arrêtez uniquement le processus de l'API isolée de validation, puis relancez avec `GROUNDTRUTH_PROD_OUTAGE=true`. Pour vérifier l'opt-in de démo, construisez et redémarrez un build de validation avec `NEXT_PUBLIC_GROUNDTRUTH_DEMO=true`, puis relancez avec `GROUNDTRUTH_PROD_DEMO=true`. Effacez le marqueur de test quand vous changez de scénario. Pour mesurer un serveur de validation doté de l'autorité Caddy locale :

```powershell
npm.cmd exec --yes --package=lighthouse@13.7.0 -- lighthouse https://localhost:17443/ --quiet '--chrome-flags=--headless --ignore-certificate-errors' '--only-categories=accessibility,performance' --output=json --output-path=lighthouse-accueil.json
```

## Tester

```bash
npm test            # Vitest : client d'API, repli démo, calculs d'affichage, rendu des blocs de la phase 3
npm run lint        # ESLint (config Next.js, core-web-vitals + TypeScript)
npm run typecheck   # tsc --noEmit
npm run build       # build de production
```

## Pages

| Route | Contenu | Appels d'API |
|---|---|---|
| `/` | dernières campagnes, décision PASS/WARN/BLOCK colorée, delta du taux de réussite | `GET /runs` |
| `/runs/{id}` | verdict, badge cache (hits / misses), raisons, métriques, analyse des causes (groupes, lignes du diff, explication, correctif), tableau des cas (filtres régressé / flaky / critique) avec sorties baseline et candidate côte à côte (cas régressés ouverts d'emblée) et scores Ragas | `GET /runs/{id}`, `GET /runs/{id}/analysis` si le verdict WARN/BLOCK n'a pas encore d'analyse, lien vers `/runs/{id}/report.md` |
| `/packs`, `/packs/{id}` | liste des packs, seuils, tâches, cas | `GET /packs`, `GET /packs/{id}` |
| `/packs/{id}/proposals` | cas proposés par le concepteur de tests, lecture seule, « revue humaine requise » | `GET /packs/{id}/proposals` |
| `/search` | recherche hybride (requête, collection, nombre de résultats), annulable ; état « indisponible » si la route répond 404 ; pas de données de démo | `GET /search?q=&collection=&k=` |
| `/k2` | K2 Horizon : état d'Ollama (`/api/tags`, `/api/ps`), une carte par variante (installation, chargement, contexte chargé, débit de référence, débits observés avec effectif), réglages et statut de calibration par rôle, bouton « Rafraîchir ». « inconnu » = `null`, « absent » = `false`, « aucune mesure » = 0 échantillon | `GET /k2` (contrat §15.3) |
| `/reviews` | file des cas à revoir (sorties avant/après, motif), boutons ok/ko + note, revues déjà enregistrées | `GET /reviews/queue`, `GET /reviews`, `POST /reviews` |
| `/benchmark` | formulaire « Lancer le banc » (pack, cible, répétitions), historique, métriques BLOCK seul et BLOCK ou WARN, mutations (ignorées marquées), actualisation automatique tant que le banc tourne | `GET /benchmarks`, `GET /benchmarks/{id}`, `POST /benchmarks`, `GET /packs`, `GET /targets` |

L'en-tête propose aussi les liens **Grafana** (`NEXT_PUBLIC_GRAFANA_URL`, figé au build ; le profil compose `observability` publie Grafana sur le port **3002**, à indiquer dans ce cas) et **Métriques** (`GET /metrics`).

L'en-tête affiche le badge « modèle local : ifm/k2-horizon:0.9b » quand `GET /health` renvoie `ollama: true` (démonstration officielle, §0 du contrat), et « Ollama hors ligne » sinon ; rien si l'API est absente.

## Essai contre l'API réelle sans Ollama

Depuis la racine du dépôt, avec Node.js 22, Python 3.12 et uv :

```bash
uv sync --project backend --locked
cd frontend
npm ci
npx playwright install chromium
npm run e2e
```

Sur Linux, utiliser `npx playwright install --with-deps chromium` pour installer aussi les bibliothèques système. Le test démarre FastAPI sur le port 18100 et Next.js en mode production sur le port 13000. Il utilise un catalogue temporaire limité à `artisans-btp` et `stub-v1`, une base SQLite jetable et une URL Ollama sur un port fermé.

Le parcours lance la campagne via `POST /runs` après l'ouverture de l'accueil, puis vérifie le verdict, le téléchargement de `report.md` dans Chromium, la file de revue vide, la recherche et la page K2. Le test vérifie le nom et le contenu du fichier sauvegardé. En cas d'échec, la capture et la trace sont disponibles dans `frontend/test-results/` et dans l'artefact GitHub Actions `demo-playwright`.

### Essai manuel

Depuis la racine du dépôt (PowerShell). `OLLAMA_BASE_URL` pointe volontairement vers un port fermé : les agents passent en version déterministe et aucune campagne K2 en cours n'est gênée.

```powershell
$env:OLLAMA_BASE_URL = "http://127.0.0.1:9"
uv run --project backend uvicorn groundtruth.api:app --port 8100
# autre terminal
cd frontend; npm run build; npm start     # http://localhost:3000 (seule origine autorisée par l'API)
# autre terminal : une campagne stub
Invoke-RestMethod -Method Post http://127.0.0.1:8100/runs -ContentType application/json `
  -Body '{"pack":"artisans-btp","baseline":"stub-v1.yaml","candidate":"stub-v1.yaml","repeats":3}'
```

Cette paire donne `PASS`. Pour voir une analyse des causes, copier `targets/stub-v1.yaml` en une candidate temporaire à laquelle on retire une règle de `stub_rules.triage_urgence`.

## Données de démonstration

`src/lib/demo.ts` fournit campagnes, revues et bancs **illustratifs** (jamais des mesures). Les packs (`src/lib/demo-packs.ts`) sont générés depuis les vrais packs du dépôt :

```bash
pip install pyyaml
python scripts/gen-demo-packs.py     # depuis frontend/ ; réécrit src/lib/demo-packs.ts
```

Cibles de démo : `stub-v1` (CI) et `k2-v1-09b` / `k2-v2-09b` (deux configurations de K2 Horizon 0.9B, via Ollama).

## Hypothèses là où le contrat est muet

- **Anciennes campagnes** : `baseline_output` peut valoir `null` ; la colonne « avant » le dit.
- **Réponse de `GET /search` et scores Ragas** : formes tolérées décrites au §13.5 de `docs/ARCHITECTURE.md` (`src/lib/search.ts`, `src/lib/ragas.ts`).
- **Pack complet** (`GET /packs/{id}`) : lu comme `pack.yaml` + `cases` (liste des cas fusionnés). Un champ absent est toléré.
- **`target` de `POST /benchmarks`** : le champ `file` renvoyé par `GET /targets` (ex. `targets/k2-v1-09b.yaml`), que le backend accepte aussi bien avec ou sans préfixe.
- **Variantes du banc** : « détectée » = décision `BLOCK` (variante `block`) ou `BLOCK`/`WARN` (variante `block_or_warn`), lu sur le champ `decision` de chaque mutation.
- **`GET /k2`** : le repli explicite en mode démo couvre les pannes réseau. Une erreur HTTP (dont 404) ou une réponse d'une autre forme que le §15.3 affiche un message.
