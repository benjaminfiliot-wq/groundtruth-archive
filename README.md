# Groundtruth

Groundtruth détecte les régressions d’un système IA local quand son modèle, son prompt ou sa configuration change. Il rejoue les mêmes cas sur une référence et une candidate, explique les écarts et rend un verdict **PASS**, **WARN** ou **BLOCK**.

**Candidature à l’ASUS Agent Computer Challenge.** Lors de la campagne locale sur trois métiers fictifs, le passage de K2 Horizon 3.7B q4 à 0.9B a déclenché deux BLOCK et un WARN. Les deux blocages correspondent à des régressions critiques. Une mesure distincte sur le mini-PC sans GPU dédié a relevé 25,5 tokens/s pour le 0.9B. [Voir les conditions, les verdicts et les chiffres détaillés](docs/BENCHMARKS.md).

## État vérifié le 6 décembre 2026

- **Tests** — 321 réussites backend hors Ollama et hors PostgreSQL, 8 réussites PostgreSQL et 111 réussites frontend. TypeScript, lint, build et atelier jury verts. Le contrôle automatique des données fictives a analysé 131 cas et signalé zéro donnée personnelle, doublon ou fuite entre jeux.
- **Production locale** — Le 6 décembre, après remise en service de la pile, une nouvelle campagne K2 a donné BLOCK sur le pack support (80 % → 70 %, deux régressions critiques), avec rapport, alerte n8n et rejeu idempotent. Les services applicatifs ont nécessité une remise en route manuelle après redémarrage de la machine.
- **Limites mesurées** — Le garde-fou Qwen3 avec règles atteint 100 % de précision et de rappel sur 16 cas d’entrée et 32 cas de sortie. Au seuil diagnostique de 3, le juge K2 obtient 83,3 % en précision et en rappel, sous le minimum de 85 %. Au seuil de campagne de 3,5, le recalcul donne 54,5 % de précision et 100 % de rappel. La revue humaine reste nécessaire. La recherche hybride n’a montré aucun gain sur les vecteurs seuls. Ragas reste un signal hors ligne.

Le détail, avec les commandes et les chiffres : [synthèse de l'architecture](docs/ARCHITECTURE.md#14-état), [mesures](docs/BENCHMARKS.md), [exploitation](docs/EXPLOITATION.md).

## Essayer sur une machine sans GPU

Prérequis sous Windows PowerShell : une copie locale du dépôt, Python 3.12, uv et Node.js avec npm (Node 26 utilisé pour la vérification). Exécutez les cinq lignes depuis la racine du dépôt. Le premier lancement télécharge les dépendances. Les scénarios utilisent des réponses déterministes et des données fictives. Ce parcours fonctionne sans Ollama ni compte de service.

Dans un **premier terminal dédié**, exécutez ces trois lignes. La première désactive les webhooks et les connexions configurées pour un autre environnement, puis réserve une nouvelle base SQLite dans le dossier temporaire du système. La comparaison et l’API utilisent cette même base. La comparaison affiche un rapport Markdown avec un verdict **BLOCK** pour une régression critique simulée et renvoie le code attendu **1**. La troisième ligne démarre l’API locale.

```powershell
Remove-Item Env:GROUNDTRUTH_WEBHOOKS, Env:GROUNDTRUTH_DATABASE_URL, Env:GROUNDTRUTH_QDRANT_URL, Env:GROUNDTRUTH_API_TOKEN, Env:GROUNDTRUTH_CORS_ORIGINS, Env:OTEL_EXPORTER_OTLP_ENDPOINT -ErrorAction SilentlyContinue; $env:OLLAMA_BASE_URL = 'http://127.0.0.1:1'; $demoDir = Join-Path ([IO.Path]::GetTempPath()) ("groundtruth-demo-" + [guid]::NewGuid()); New-Item -ItemType Directory -Path $demoDir -ErrorAction Stop | Out-Null; $env:GROUNDTRUTH_DB = Join-Path $demoDir 'groundtruth.db'
uv run --project backend --python 3.12 --locked groundtruth compare --pack backend/tests/fixtures/pack --baseline backend/tests/fixtures/baseline.yaml --candidate backend/tests/fixtures/candidate.yaml --repeats 1 --workers 1
uv run --project backend --python 3.12 --locked uvicorn groundtruth.api:app --host 127.0.0.1 --port 18100
```

Dans un **second terminal**, installez puis lancez le tableau de bord.

```powershell
npm.cmd --prefix frontend ci
$env:NEXT_PUBLIC_GROUNDTRUTH_API = 'http://127.0.0.1:18100'; npm.cmd --prefix frontend run dev -- --hostname 127.0.0.1
```

Ouvrez [le tableau de bord](http://127.0.0.1:3000) pendant que les deux terminaux tournent. La comparaison CLI écrit son rapport dans le terminal. Le tableau de bord affiche les campagnes lancées via l’API. Après la démo, arrêtez les deux serveurs, supprimez le dossier temporaire indiqué par `$demoDir` et fermez les terminaux.

## Démo en ligne

[Ouvrir la démo Vercel](https://groundtruth-demo-asus.vercel.app/demo)

L’[atelier jury local](docs/demo-vercel/atelier-local.md) lance une nouvelle campagne
avec stub. La démo publique permet de rejouer le BLOCK K2 enregistré et de lire
les preuves. [Décision et résultats de recette](docs/demo-vercel/recette-finale.md).

L’interface Next.js peut présenter en lecture seule les campagnes enregistrées
sur le mini-PC ASUS le 4 décembre 2026. L’accueil ouvre en un clic le BLOCK
`support-rag` mesuré avec K2 Horizon 0.9B et donne accès aux mesures en texte.
La campagne PASS a été exécutée avec le fournisseur déterministe `stub`.
La page « Architecture et preuves » retrace le parcours d’une campagne et
documente les treize briques de la pile locale, avec leurs preuves et limites.
Le bouton « Tester la démo guidée » permet d’ouvrir les cas critiques et
d’examiner leurs réponses avant de consulter le verdict complet.
Les scénarios métier sont fictifs. L’état de K2 et des services correspond au
relevé d’export. La recherche hybride, les lancements et les validations de
revue restent disponibles sur la machine locale.

Pour préparer un nouvel instantané **à relire**, depuis la racine avec Python
3.12 et l’accès en lecture au Caddy local, copier son certificat racine public
puis exporter vers un nouveau dossier hors dépôt.

```powershell
docker cp gt-prod-infra-caddy-1:/data/caddy/pki/authorities/local/root.crt "$env:TEMP/groundtruth-ca.crt"
$reviewDir = Join-Path $env:TEMP ('groundtruth-revue-' + [guid]::NewGuid())
python scripts/exporter-demo.py --ca-file "$env:TEMP/groundtruth-ca.crt" --output-dir $reviewDir
python scripts/exporter-demo.py --check
```

Le script lit uniquement des routes GET, sans jeton, et ne modifie aucun
fichier du dépôt. Une liste de campagnes, packs et champs limite le contenu.
Les notes de revue, propositions et bancs réels ne sont pas collectés. Les
trois preuves texte sont des synthèses maintenues séparément. Relire chaque
artefact avant de copier la version approuvée ; `--check` contrôle l’inventaire
et les chaînes reconnaissables, mais ne remplace pas cette revue.
[Inventaire et procédure de mise en ligne](docs/demo-vercel/livraison-lecture-seule.md).

Pour vérifier le build destiné à Vercel, utiliser `frontend/` comme répertoire
racine du projet Next.js et définir `NEXT_PUBLIC_GROUNDTRUTH_DEMO=true` au build.
Les commandes suivantes se lancent depuis la racine du dépôt avec Chromium
Playwright installé.

```powershell
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend exec -- playwright install chromium
npm.cmd --prefix frontend test
npm.cmd --prefix frontend run typecheck
npm.cmd --prefix frontend run lint
$env:NEXT_PUBLIC_GROUNDTRUTH_DEMO = 'true'
$env:NEXT_PUBLIC_GROUNDTRUTH_JURY = 'false'
$env:NEXT_PUBLIC_GROUNDTRUTH_API = 'http://127.0.0.1:1'
npm.cmd --prefix frontend run build
node frontend/e2e/demo-snapshot.mjs --jury-proof
```

Le test ouvre les pages avec Chromium headless, sert les rapports depuis
l’instantané et refuse toute requête du navigateur hors du frontend. Les
captures sont écrites dans `frontend/test-results/demo/`.
Pour vérifier une instance hébergée, définir `GROUNDTRUTH_DEMO_URL` à son
URL HTTPS et suivre la recette (le test strict signale les écarts de l’instance).
[Voir le relevé de vérification](docs/demo-vercel/README.md).

## Parcours de la démonstration locale

K2 Horizon 0.9B (IFM, Apache-2.0) est le modèle par défaut des rôles K2, dont le système testé et le juge. Ollama sert Qwen3-Embedding 0.6B par défaut pour les embeddings.

La démonstration ASUS compare deux configurations de K2 0.9B avec la réflexion coupée. Avec Ollama local et K2 0.9B déjà installé, lancez la comparaison depuis la racine dans un terminal dédié au modèle local.

```powershell
uv run --project backend --locked groundtruth compare --pack packs/artisans-btp --baseline targets/k2-v1-09b.yaml --candidate targets/k2-v2-09b.yaml --repeats 1 --workers 1 --judge ifm/k2-horizon:0.9b
```

Sur le mini-PC Ryzen 5 7430U avec 31 Go de RAM et sans GPU dédié, la bande passante DDR4 limite la vitesse de génération des modèles plus lourds.

- **Choisir un métier** parmi les packs fournis, dont artisans/BTP, clinique esthétique et industrie/logistique.
- **Comparer deux versions** avec des contrôles déterministes, des évaluations locales configurables et un test de McNemar sur les cas appariés.
- **Inspecter les écarts** dans le tableau de bord, revoir les cas ambigus et transmettre les alertes par webhook.
- **Évaluer le détecteur** avec des mutations étiquetées. Le banc mesure la précision, le rappel, les faux positifs et le temps de détection.

[Architecture et contrats](docs/ARCHITECTURE.md) · [Changelog](CHANGELOG.md) · [Contribuer](CONTRIBUTING.md) · [Signaler une vulnérabilité](SECURITY.md)
