# Répétition locale Groundtruth avec K2 Horizon 0.9B

## État au 3 décembre 2026

À 16 h 28 (Paris), l’API partagée signalait zéro campagne en file et zéro en cours. Son catalogue proposait la baseline 0.9B, mais pas la candidate. Ollama répondait sur les routes d’inventaire et le tag exact 0.9B était installé. L’inventaire montrait aussi des modèles déjà chargés par d’autres travaux. La machine disposait d’environ 3,3 Gio libres sur 31,4 Gio. Le chantier embeddings était en cours selon le chef de chantier. Une file vide sur cette API ne couvre pas les appels directs à Ollama.

- [PR #14](https://github.com/benjaminfiliot-wq/groundtruth/pull/14), ouverte au contrôle. Les deux cibles y sont définies. Les diagnostics de validation du garde-fou (précision 62,5 %, rappel 83,3 %) et du juge (66,7 %, 100 % au seuil 3,5) restent sous les critères de qualification. Pour la répétition, consigner les réglages effectifs et les contrôles désactivés d’après le pack servi.
- [PR #13](https://github.com/benjaminfiliot-wq/groundtruth/pull/13), ouverte au contrôle. Le compte rendu de la branche indique sept workflows publiés et des essais stub. L’Assistant reste en brouillon. Confirmer le routage sur l’instance avec son responsable avant de brancher le webhook.
- [PR #18](https://github.com/benjaminfiliot-wq/groundtruth/pull/18). Son essai Chromium compare stub à stub et vérifie PASS et le rapport Markdown. Cette preuve appartient au parcours stub. La suite backend de référence exécutée ici donne **125 réussis, 7 sautés, 2 désélectionnés** avec Ollama neutralisé.
- Compose v5.8.1 a validé le plan limité à `api`, `frontend` et `webhook`. Aucun conteneur lancé. La campagne réelle, sa durée, la preuve navigateur, le webhook réel et l’historique associé restent en attente.

## Contrôles hors modèle

Depuis la racine du worktree Orca, dans PowerShell. Le fichier d’environnement de Compose est jetable. Le service `webhook` représente le récepteur local de test.

```powershell
$demo = New-Item -ItemType Directory -Path (Join-Path $env:TEMP ('gt-demo-09b-' + [guid]::NewGuid().ToString('N')))
@('COMPOSE_PROFILES=', 'OLLAMA_BASE_URL=http://host.docker.internal:11434') |
  Set-Content -Encoding ascii (Join-Path $demo.FullName 'compose.env')
Remove-Item Env:COMPOSE_PROFILES, Env:OLLAMA_BASE_URL -ErrorAction SilentlyContinue
docker compose --env-file (Join-Path $demo.FullName 'compose.env') -f infra/docker-compose.yml config --quiet api frontend webhook
if ($LASTEXITCODE -ne 0) { throw 'Configuration Compose invalide' }
docker compose --env-file (Join-Path $demo.FullName 'compose.env') -f infra/docker-compose.yml config --services api frontend webhook

$env:OLLAMA_BASE_URL = 'http://127.0.0.1:1'
uv run --project backend --extra ragas pytest backend/tests -q -m 'not ollama'
$testExit = $LASTEXITCODE
Remove-Item Env:OLLAMA_BASE_URL
if ($testExit -ne 0) { throw "Échec de pytest ($testExit)" }
```

Le parcours ci-dessous utilise l’API et le frontend sur l’hôte, avec SQLite et journaux dans TEMP. Garder arrêtés les profils Compose, dont Langfuse. Laisser intacts Ollama et les services partagés.

## Créneau et préparation

1. Attendre la disponibilité des cibles et du routage après intégration de #14 et #13. Faire confirmer par le chef de chantier la RAM libre, la fin des campagnes et des appels directs à Ollama, ainsi que l’exclusivité du créneau. Refaire les sondes juste avant le lancement.
2. Prendre le pack fictif `artisans-btp` et une seule répétition. Les deux cibles doivent annoncer le fournisseur `ollama` et le tag exact `ifm/k2-horizon:0.9b`. Dans #14, le prompt système change, avec `think: false`, `num_ctx: 32768`, `temperature: 0.6` et `seed: 7` des deux côtés. L’API utilise deux workers par défaut et n’expose pas ce réglage dans la requête.
3. Vérifier que les ports isolés ci-dessous sont libres. Faire confirmer l’URL locale de routage. Garder l’URL vide tant que le responsable n’a pas confirmé le chemin de test qui peut recevoir l’alerte.

```powershell
Get-Date -Format o
Get-CimInstance Win32_OperatingSystem | Format-List FreePhysicalMemory,TotalVisibleMemorySize
foreach ($route in 'tags','ps') {
  (Invoke-RestMethod "http://127.0.0.1:11434/api/$route" -TimeoutSec 5).models |
    Select-Object name,digest,size,context_length | Format-Table
}
Invoke-RestMethod http://127.0.0.1:8100/orchestration/status -TimeoutSec 5
Get-NetTCPConnection -LocalPort 18100,13000 -State Listen -ErrorAction SilentlyContinue
```

Préparer les dépendances du frontend avec `npm --prefix frontend ci`. Dans le terminal PowerShell de préparation, après le feu vert, lancer les processus isolés ci-dessous. Sauvegarder leurs PID et ceux de leurs enfants avant de les arrêter. Les commandes API et frontend écrivent leurs journaux dans le même dossier TEMP.

```powershell
$env:GROUNDTRUTH_DB = Join-Path $demo.FullName 'groundtruth.db'
$env:OLLAMA_BASE_URL = 'http://127.0.0.1:11434'
$env:GROUNDTRUTH_AGENTS = 'off'
Remove-Item Env:GROUNDTRUTH_DATABASE_URL, Env:GROUNDTRUTH_QDRANT_URL,
  Env:GROUNDTRUTH_API_TOKEN, Env:GROUNDTRUTH_JUDGE_MODEL, Env:GROUNDTRUTH_K2_JUDGE_MODEL,
  Env:GROUNDTRUTH_K2_RAGAS_MODEL, Env:OTEL_EXPORTER_OTLP_ENDPOINT -ErrorAction SilentlyContinue
$env:GROUNDTRUTH_CORS_ORIGINS = 'http://127.0.0.1:13000'
$env:GROUNDTRUTH_WEBHOOKS = ''
# Après confirmation du responsable du routage, dans le terminal de l’API seulement :
# $env:GROUNDTRUTH_WEBHOOKS = 'http://127.0.0.1:5678/webhook/groundtruth-alerte'
$apiProcess = Start-Process uv -PassThru -WindowStyle Hidden -ArgumentList @(
  'run','--project','backend','--python','3.12','--locked','uvicorn',
  'groundtruth.api:app','--host','127.0.0.1','--port','18100'
) -RedirectStandardOutput (Join-Path $demo.FullName 'api.log') -RedirectStandardError (Join-Path $demo.FullName 'api.err.log')
$env:NEXT_PUBLIC_GROUNDTRUTH_API = 'http://127.0.0.1:18100'
$uiProcess = Start-Process (Get-Command npm.cmd).Source -PassThru -WindowStyle Hidden -ArgumentList @(
  '--prefix','frontend','run','dev','--','--hostname','127.0.0.1','--port','13000'
) -RedirectStandardOutput (Join-Path $demo.FullName 'frontend.log') -RedirectStandardError (Join-Path $demo.FullName 'frontend.err.log')
$apiProcess.Id, $uiProcess.Id
```

Attendre que les deux serveurs répondent. Examiner le catalogue et la taille du pack servis par l’API isolée.

```powershell
$catalogue = Invoke-RestMethod http://127.0.0.1:18100/targets
foreach ($file in 'targets/k2-v1-09b.yaml','targets/k2-v2-09b.yaml') {
  $target = $catalogue | Where-Object file -eq $file
  if ($target.provider -ne 'ollama' -or $target.model -cne 'ifm/k2-horizon:0.9b') {
    throw "Cible absente ou inattendue : $file"
  }
}
Invoke-RestMethod http://127.0.0.1:18100/packs | Where-Object id -eq 'artisans-btp'
Invoke-WebRequest http://127.0.0.1:18100/packs/artisans-btp -OutFile (Join-Path $demo.FullName 'pack.json')
```

Pour chaque cas de `pack.json`, lire les contrôles de sa tâche et ceux du cas. Consigner, pour les deux cibles, les types présents et leur état d’après la configuration du processus API.

| Contrôle présent dans le pack | État attendu avec les réglages ci-dessus |
|---|---|
| `judge` | Désactivé sans juge fourni à la comparaison ni `GROUNDTRUTH_K2_JUDGE_MODEL`. |
| `ragas_*` | Désactivé sans juge fourni et sans les variables de juge et de Ragas retirées au lancement. |
| `semantic_similarity` | Peut s’exécuter avec Ollama et une référence. Sans référence, le moteur saute le contrôle. Une panne d’Ollama ou un service d’embeddings indisponible peut aussi le faire sauter. |

Si le pack servi ne déclare aucun de ces types, consigner « aucun contrôle dépendant du modèle déclaré ». Le verdict JSON et le Markdown agrègent les échecs dans `failed_checks`. Même vide, cette liste ne permet pas de retrouver les résultats sautés (`passed: null`). Si une preuve par répétition est exigée, différer le lancement jusqu’à disposer d’une collecte des résultats bruts (`cas`, `cible`, `répétition`, `contrôle`, `passed`) intégrée à cette même exécution.

## Un seul lancement depuis le navigateur

Ouvrir `http://127.0.0.1:13000`. L’accueil indique le lancement par API. Dans la console de cette page, exécuter une seule fois le bloc suivant après le feu vert. Conserver l’onglet Réseau pour établir l’origine de la requête et son résultat. Si la réponse est incertaine, vérifier `GET /runs` avant toute nouvelle tentative et réutiliser la même clé si une reprise est nécessaire.

```javascript
const api = 'http://127.0.0.1:18100';
const requestId = 'demo-09b-' + crypto.randomUUID();
const submittedAt = new Date().toISOString();
const response = await fetch(api + '/runs', {
  method: 'POST',
  headers: {'Content-Type': 'application/json'},
  body: JSON.stringify({
    pack: 'artisans-btp',
    baseline: 'targets/k2-v1-09b.yaml',
    candidate: 'targets/k2-v2-09b.yaml',
    repeats: 1,
    no_cache: true,
    trigger: 'manuel',
    request_id: requestId
  })
});
console.log({submittedAt, requestId, status: response.status, run: await response.json()});
```

Suivre le même identifiant dans le tableau de bord (rafraîchir la liste au besoin). Ouvrir le lien du rapport Markdown après le verdict. Archiver les réponses et le rapport dans TEMP, en remplaçant la valeur de `$runId` par l’identifiant affiché.

```powershell
$runId = '<identifiant retourné par POST /runs>'
$run = Invoke-RestMethod "http://127.0.0.1:18100/runs/$runId"
$run | ConvertTo-Json -Depth 30 | Set-Content -Encoding utf8 (Join-Path $demo.FullName 'run.json')
if ($run.status -eq 'done') {
  Invoke-WebRequest "http://127.0.0.1:18100/runs/$runId/report.md" -OutFile (Join-Path $demo.FullName 'report.md')
  ([datetimeoffset]$run.finished_at - [datetimeoffset]$run.created_at).TotalSeconds
}
```

Consigner l’heure de soumission, le délai de la création à la fin (file comprise), les latences du verdict, l’identifiant, le verdict et les cas régressés. Joindre l’inventaire établi à partir de `pack.json` et des réglages de l’API. En cas d’erreur, conserver la raison et les journaux. Ne pas lancer une deuxième campagne pour obtenir un verdict particulier.

Pour WARN ou BLOCK, vérifier dans n8n l’exécution du webhook et la ligne d’alerte, en rapprochant heure, décision et cas du verdict. Le webhook moteur transporte le verdict sans identifiant de campagne. Pour PASS, aucun webhook moteur n’est attendu. Dans #13, l’historique n8n est écrit par le suivi nocturne. Un POST manuel depuis le navigateur reste dans l’historique de l’API et ne suffit pas à produire une ligne nocturne. Relever ce point séparément, sans déclencher le planificateur partagé pour compléter la preuve.

Après collecte, arrêter par PID uniquement les processus API et frontend démarrés pour cet essai et leurs enfants identifiés. Conserver SQLite, journaux et captures dans TEMP.
