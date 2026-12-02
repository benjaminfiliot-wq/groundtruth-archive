# Frontend Groundtruth

Tableau de bord en français (Next.js App Router, TypeScript strict, Tailwind v4). Contrat : `docs/ARCHITECTURE.md` (§4.1, §6, §7).

## Lancer

```bash
cd frontend
npm install
cp .env.example .env.local      # facultatif : NEXT_PUBLIC_GROUNDTRUTH_API (défaut http://127.0.0.1:8100)
npm run dev                     # http://localhost:3000
```

Sans API, le bandeau « mode démo » s'affiche et des données **fictives** sont servies (`src/lib/demo.ts`). Avec l'API (`uv run --project backend ...`), les mêmes pages lisent les vraies données ; CORS est autorisé par l'API pour `http://localhost:3000`.

## Tester

```bash
npm test            # Vitest : client d'API, repli démo, calculs d'affichage du verdict
npm run lint        # ESLint (config Next.js, core-web-vitals + TypeScript)
npm run typecheck   # tsc --noEmit
npm run build       # build de production
```

## Pages

| Route | Contenu | Appels d'API |
|---|---|---|
| `/` | dernières campagnes, décision PASS/WARN/BLOCK colorée, delta du taux de réussite | `GET /runs` |
| `/runs/{id}` | verdict, raisons, métriques, tableau des cas (filtres régressé / flaky / critique), sortie de la candidate | `GET /runs/{id}`, lien vers `/runs/{id}/report.md` |
| `/packs`, `/packs/{id}` | liste des packs, seuils, tâches, cas | `GET /packs`, `GET /packs/{id}` |
| `/reviews` | file des cas à revoir (sorties avant/après, motif), boutons ok/ko + note, revues déjà enregistrées | `GET /reviews/queue`, `GET /reviews`, `POST /reviews` |
| `/benchmark` | formulaire « Lancer le banc » (pack, cible, répétitions), historique, métriques BLOCK seul et BLOCK ou WARN, mutations (ignorées marquées), actualisation automatique tant que le banc tourne | `GET /benchmarks`, `GET /benchmarks/{id}`, `POST /benchmarks`, `GET /packs`, `GET /targets` |

L'en-tête affiche le badge « modèle local : ifm/k2-horizon:3.7b » quand `GET /health` renvoie `ollama: true` (démonstration officielle, §0 du contrat), et « Ollama hors ligne » sinon ; rien si l'API est absente.

## Données de démonstration

`src/lib/demo.ts` fournit campagnes, revues et bancs **illustratifs** (jamais des mesures). Les packs (`src/lib/demo-packs.ts`) sont générés depuis les vrais packs du dépôt :

```bash
pip install pyyaml
python scripts/gen-demo-packs.py     # depuis frontend/ ; réécrit src/lib/demo-packs.ts
```

Cibles de démo : `stub-v1` (CI) et `k2-v1` (K2 Horizon local, via Ollama).

## Hypothèses là où le contrat est muet

- **Sortie avant/après dans le détail d'une campagne** : le verdict (§4.1) ne contient qu'un `sample_output` par cas (celui de la candidate) ; « avant » y montre le taux de réussite de la baseline. La file de revue, elle, a les deux sorties (`baseline_output`, `candidate_output`).
- **Pack complet** (`GET /packs/{id}`) : lu comme `pack.yaml` + `cases` (liste des cas fusionnés). Un champ absent est toléré.
- **`target` de `POST /benchmarks`** : le champ `file` renvoyé par `GET /targets` (ex. `targets/k2-v1.yaml`), que le backend accepte aussi bien avec ou sans préfixe.
- **Variantes du banc** : « détectée » = décision `BLOCK` (variante `block`) ou `BLOCK`/`WARN` (variante `block_or_warn`), lu sur le champ `decision` de chaque mutation.
