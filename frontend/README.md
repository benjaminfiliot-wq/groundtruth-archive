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

Sans API, le bandeau « mode démo » s'affiche et des données **fictives** sont servies (`src/lib/demo.ts`). Avec l'API (`uv run --project backend ...`), les mêmes pages lisent les vraies données ; CORS est autorisé par l'API pour `http://localhost:3000`.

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
- **`GET /k2`** : seule une API injoignable affiche les données de démonstration. Une erreur HTTP (dont 404) ou une réponse d'une autre forme que le §15.3 affiche un message, qui nomme le champ en cause : un inventaire fictif passerait pour l'état de la machine.
