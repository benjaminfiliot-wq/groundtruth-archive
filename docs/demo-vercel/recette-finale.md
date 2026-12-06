# Recette indépendante ASUS — 4–5 décembre 2026

## Rejeu public du 6 décembre

Vercel sert la version corrigée. Le parcours de 20 points passe. La vérification
axe des cinq écrans ciblés à 390 px ne relève aucune violation. Les six réponses
texte correspondent à leurs références et aucune n’a déclenché le contrôle de
motifs téléphoniques. Les deux rapports portent l’empreinte de l’instantané et
les trois routes d’écriture renvoient 405. L’atelier local sur ports jetables a
validé une nouvelle campagne stub, son rapport et le replay K2.

Le parcours élargi a parcouru 19 pages et activé 55 commandes à chacune des
largeurs de 1440 et 390 px. Les 26 liens internes contrôlés répondent. À 390 px,
axe relève cinq tableaux à défilement horizontal inaccessibles au clavier,
sur K2 et les quatre fiches de pack. Le correctif ajoute le focus et un nom
accessible à ces zones. Il est vérifié sur le build local.

Les résultats qui suivent décrivent la recette historique, avant la promotion
du correctif Vercel.

## Décision jury

- **GO atelier local** : calcul stub réel dans une base neuve, rapport téléchargeable, puis replay distinct du BLOCK K2 enregistré. C’est le parcours à présenter maintenant. Le replay n’est pas une nouvelle génération K2.
- **NO-GO pour diffuser l’URL publique en l’état** : le parcours fonctionne, mais un document public contient une chaîne au format de numéro français dont le caractère fictif n’est pas établi. Le détail BLOCK présente aussi deux écarts sérieux axe. Les correctifs sont validés sur le build local ; ils ne sont pas sur Vercel. Faire approuver un déploiement corrigé puis rejouer la recette publique avant diffusion. Si la chaîne peut être réelle, faire également traiter les anciennes versions et caches publics par le responsable du déploiement.
- Ne pas présenter les notifications n8n pour le dernier BLOCK K2, ni la qualification du juge, comme prouvées. Le juge reste provisoire ; sa mesure de validation de 83,3 % de précision et de rappel au seuil diagnostique de 3 est sous le minimum de 85 %.

## Résultats

| Contrôle | URL Vercel | Build/atelier local |
|---|---|---|
| Chromium, parcours productif | 20 captures/points de passage : accueil, guide, 13 briques d’architecture, BLOCK et PASS, quatre packs et leurs propositions, revues, banc, recherche, K2, orchestration. Aucun compte, aucune erreur console ni requête hors origine pendant le parcours. | Les mêmes 20 contrôles passent sur le build lecture seule sans API ; le Chromium avec FastAPI valide séparément le parcours historique `artisans-btp` et l’atelier `support-rag`. |
| Instantané | Export du 04/12 à 20:41:47 UTC. BLOCK réel `9fc2e78c9399463ba7fc8d578b7e8ffb` (17:53:20 UTC, K2 0.9B, 80 % → 70 %, `archive` et `hors-ligne` critiques, zéro paire en erreur) ; PASS `feccb44e641146fe879c3f7fcd4aa8a7` produit par stub. Quatre packs, deux revues en attente, aucun banc ni proposition dans l’export. | Identifiants, verdicts et rapports identiques, sauf le masquage dans le document des mesures. |
| Preuves et écritures | Trois documents texte et deux rapports HTTP 200. Cinq contenus identiques avant correction, quatre après masquage local, hors fins de ligne. Les trois routes d’écriture (`runs`, `reviews`, `benchmarks`) renvoient 405. | Les cinq contenus corrigés correspondent à la branche, les trois écritures renvoient 405 en mode lecture seule. Dans l’atelier le relais refuse les revues/bancs (405), une campagne sans origine (403) ou sans identifiant (400). |
| Accessibilité | À 390 px : cinq écrans sans débordement page, cas `archive` ouvert par Entrée et lisible. Deux règles axe sérieuses sur le détail BLOCK : `definition-list` et `scrollable-region-focusable`. L’accueil présente aussi deux H1, constat hors des erreurs axe. | Statistiques sous `dd`, zones de diff et de sortie accessibles au clavier, un H1 par écran. Zéro violation axe sur les cinq écrans corrigés et sur le détail de la campagne stub. Pas d’audit WCAG exhaustif, ni de test avec lecteur d’écran. |
| Confidentialité | Une chaîne ressemblant à un téléphone dans `/demo/BENCHMARKS.txt`, exemple du garde-fou, sans preuve qu’elle soit fictive. Elle n’est pas reproduite dans ce rapport. | Masquée dans la preuve et à la régénération (formes nationales et `+33`). JSON décodé et trois documents après masquage : aucun nouveau résultat avec les motifs de l’exporteur ; deux exemples fictifs testent le filtre. L’audit des données donne 131 cas, 30 fichiers, zéro PII, doublon et fuite. Les scans par motifs ne garantissent pas l’absence de données personnelles ; relire tout nouvel export. |

Le vrai lanceur a aussi été testé sur une base vide en 18123/13023 : création au clavier, statut `queued`, campagne `ba515eb63d3446e0b98738bf871c427c` relue via FastAPI, **PASS** sur dix paires, Ollama indisponible par construction. Les ports de l’atelier se ferment après Ctrl+C. Le test Playwright étendu, sur 18121/13021, a obtenu `46d6e12fadeb4c31b733e10619cc8bb5`, PASS à 100 % de part et d’autre, sorties et rapport valides puis replay K2. Le lanceur refuse les ports par défaut occupés sans prendre possession des services présents.

La preuve antérieure `af8484ed10334c4587e9ed20b7f26bf5` du chantier Codex est **distincte** de l’instantané public : BLOCK K2 local à 80 % → 70 %, deux cas critiques et deux revues en attente. L’ancien worktree conserve son rapport et ses JSON sous `reports/finale/`. Le webhook de cette campagne était désactivé ; aucun routage ni alerte lié à ce BLOCK n’est prouvé. Les sondes locales n8n `/healthz` et `/healthz/readiness` renvoient 200 lors de cette recette : elles ne prouvent pas le routage.

## Branche et CI

- Branche locale `benjaminfiliot-wq/gt-demo-finale`, base `3d229a5` (`main` distant). Provenance des quatre reprises enregistrée dans Git (`cherry-pick -x`) : `ffc4a9d`, `18294be`, `041138b` (PR #52), `5356a89` (atelier local). Les deux modifications non commitées ont été reprises depuis `codex-demo-vercel` : `frontend/e2e/endpoints.ts` (ports) et `docs/demo-vercel/atelier-local.md` (note), puis étendues au lanceur. La tête source et ses deux modifications ont été conservées.
- [PR #52](https://github.com/benjaminfiliot-wq/groundtruth/pull/52) : brouillon ouvert à `041138b`, 13 contrôles verts dont [Chromium](https://github.com/benjaminfiliot-wq/groundtruth/actions/runs/47434069767). Cette exécution ne couvre pas l’atelier ajouté après la tête distante.
- [PR #51](https://github.com/benjaminfiliot-wq/groundtruth/pull/51) : ouverte à `9b904d9`, 12 contrôles verts, dont le [run CI de PR](https://github.com/benjaminfiliot-wq/groundtruth/actions/runs/47421231430). Aucune fusion impliquée ; son contenu n’est pas repris ici. `main` : [CI verte sur `3d229a5`](https://github.com/benjaminfiliot-wq/groundtruth/actions/runs/47420983977).
- Sur la branche livrée : 111 Vitest, ESLint, TypeScript, build production, 308 pytest hors Ollama (14 sautés, 2 désélectionnés). Les deux parcours FastAPI et l’instantané ont été rejoués localement. Le workflow ajoute l’atelier et le test lecture seule, y compris les preuves et axe. Pas de nouveau run GitHub pour cette branche locale. Aucune fusion, aucun push ni redéploiement Vercel pendant la recette ; le dépôt distant reste privé.

## Rejouer depuis la racine (PowerShell)

```powershell
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend exec -- playwright install chromium
npm.cmd --prefix frontend test
npm.cmd --prefix frontend run lint
$env:OLLAMA_BASE_URL = 'http://127.0.0.1:1'
uv run --project backend --python 3.12 --locked pytest backend/tests -q -m 'not ollama'
uv run --project backend --python 3.12 --locked python -m groundtruth.audit_donnees --root .
Remove-Item Env:OLLAMA_BASE_URL
```

```powershell
# Parcours historique, puis atelier. Utiliser des ports libres.
$env:E2E_API_PORT = '18121'; $env:E2E_FRONTEND_PORT = '13021'
npm.cmd --prefix frontend run e2e
$env:NEXT_PUBLIC_GROUNDTRUTH_JURY = 'true'; $env:NEXT_PUBLIC_GROUNDTRUTH_DEMO = 'false'
npm.cmd --prefix frontend run e2e -- jury.spec.ts
Remove-Item Env:NEXT_PUBLIC_GROUNDTRUTH_JURY, Env:NEXT_PUBLIC_GROUNDTRUTH_DEMO
node frontend/scripts/jury-local.mjs  # Ouvrir 127.0.0.1:13021, puis Ctrl+C
Remove-Item Env:E2E_API_PORT, Env:E2E_FRONTEND_PORT
```

```powershell
# Build lecture seule local, puis vérification séparée de l'URL publique.
$env:NEXT_PUBLIC_GROUNDTRUTH_DEMO = 'true'
$env:NEXT_PUBLIC_GROUNDTRUTH_API = 'http://127.0.0.1:1'
$env:NEXT_TELEMETRY_DISABLED = '1'
npm.cmd --prefix frontend run build
npm.cmd --prefix frontend run typecheck
node frontend/e2e/demo-snapshot.mjs --jury-proof
$env:GROUNDTRUTH_DEMO_URL = 'https://groundtruth-demo-asus.vercel.app'
node frontend/e2e/demo-snapshot.mjs
node frontend/e2e/jury-proof.mjs  # Échec attendu tant que l'ancien déploiement subsiste.
Remove-Item Env:GROUNDTRUTH_DEMO_URL, Env:NEXT_PUBLIC_GROUNDTRUTH_DEMO, Env:NEXT_PUBLIC_GROUNDTRUTH_API, Env:NEXT_TELEMETRY_DISABLED
```

Relevés Chromium conservés : [Vercel](recette-public.json), [build local corrigé](recette-local.json). Les captures régénérables sont sous `frontend/test-results/demo/` et `frontend/test-results/jury-proof-{public,local}/` ; les parcours Playwright peuvent réinitialiser ce dossier, lancer les audits de l’instantané après les E2E.
