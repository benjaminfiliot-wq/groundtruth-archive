# Atelier jury local

Depuis la racine du dépôt, avec Python 3.12, uv et les dépendances npm du
frontend installés.

```powershell
npm.cmd --prefix frontend ci
node frontend/scripts/jury-local.mjs
```

Ouvrir `http://127.0.0.1:13000`, cliquer sur « Lancer support-rag avec stub »,
puis ouvrir un cas dans la nouvelle campagne et télécharger son rapport.
« Replay K2 » ouvre la campagne enregistrée. Le lanceur utilise une base
temporaire différente à chaque démarrage et affiche son emplacement.
Arrêter l’atelier avec Ctrl+C.

## Vérification

```powershell
$env:NEXT_PUBLIC_GROUNDTRUTH_JURY = 'true'
$env:NEXT_PUBLIC_GROUNDTRUTH_DEMO = 'false'
npm.cmd --prefix frontend run e2e -- jury.spec.ts
Remove-Item Env:NEXT_PUBLIC_GROUNDTRUTH_JURY, Env:NEXT_PUBLIC_GROUNDTRUTH_DEMO
```

Chromium soumet une nouvelle campagne, contrôle l’accusé `queued`, attend
PASS, ouvre les sorties, télécharge le Markdown et vérifie le replay K2.
Le fournisseur stub est rapide. Le navigateur peut voir la campagne
terminée dès la première lecture.

Si les ports 18100 ou 13000 sont occupés, le lanceur et le test acceptent
deux autres ports locaux via `E2E_API_PORT` et `E2E_FRONTEND_PORT`.
Définir par exemple `$env:E2E_API_PORT = '18121'` et
`$env:E2E_FRONTEND_PORT = '13021'` avant de lancer la commande, puis ouvrir
`http://127.0.0.1:13021` pour l’atelier. Le lanceur refuse de démarrer sur
un port déjà occupé.

## Preuves historiques du chantier Codex

Le 503 n8n a été résolu en fixant l’hôte de sa base à `postgres-pgvector`
dans sa configuration Compose. Le nom partagé `postgres` se résolvait sur
la base Groundtruth depuis n8n. Le conteneur n8n a été recréé avec le même
volume et reconnecté à ses réseaux. La sonde a rendu 200 et la base contient
11 workflows et 2 identifiants.

Campagne `af8484ed10334c4587e9ed20b7f26bf5` sur `support-rag`,
`k2-v1-09b` contre `k2-v2-09b`, une répétition sans cache. Verdict **BLOCK**,
80 % contre 70 %, deux régressions critiques et deux éléments en file de
revue. Le rapport et la file sont reliés au même identifiant. Le créneau a
été libéré. Le webhook configuré sur l’API cible un point désactivé. Aucun
routage ni alerte liés à cette campagne n’ont été observés.

Les preuves locales de campagne et de navigateur sont dans `reports/finale/`.
