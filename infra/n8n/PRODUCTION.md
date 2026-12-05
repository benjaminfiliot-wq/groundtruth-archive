# Validation de production des workflows n8n — 04/12/2026

## Écritures authentifiées en production (05/12)

La version publiée de GT — API `196787ef-abeb-40f9-bfd2-a6ca2c30233e`
associe Header Auth aux deux POST vers le service local. Sur la pile réelle,
`1443` a créé la campagne stub `3e9189eab39b416b851028b9745470d3` (HTTP 200).
`1444` a enregistré un avis de recette sur `archive` (HTTP 200).
`1445` a obtenu le même identifiant terminé avec `duplicate: true`.
Le test négatif `1442` a reçu HTTP 404 pour une campagne inexistante.

## Bascule locale autorisée et recette réelle (05/12)

**Verdict au moment de la bascule : GO pour le parcours navigateur → API → journal n8n.** Les écritures n8n → API ont été validées lors de la recette suivante, décrite ci-dessus.

| Contrôle | Preuve sur la pile réelle |
| --- | --- |
| Point de reprise avant bascule | `bash infra/backup/point-complet-local.sh --maintenance-approuvee` : `481430f3`, quatre fichiers vérifiés, deux volumes extraits, deux bases restaurées en réseau Docker interne. BLOCK historique, 11 workflows, deux identifiants chiffrés et six enregistrements webhook retrouvés. Clé externe et autres services hors périmètre. |
| Bascule | API seule recréée, conteneur `4189d7a9c073`, OCI `c14420d08ab9950267d67db04e04b03e856515c4`, digest `sha256:24ea45d43dada6769bacbbf6d2c84bd17c56de4f1d7eecaddc4bf8234be4998e`. Retour arrière épinglé à `groundtruth-api:rollback-7b2b87e84abd`. Frontend, Caddy et n8n gardent leurs IDs ; le frontend qualifié OCI n'a pas été déployé. |
| Comparaison K2 réelle depuis Chromium | Run `eb78d90154a141c6a78cf4a7651ba7a6`, `support-rag`, `k2-v1-09b` → `k2-v2-09b`, une répétition, `no_cache: true`. Le relais `/api/write/runs` a répondu 200, `queued`, puis l'écran a affiché **BLOCK**. 80 % → 70 %, dix paires comparées, zéro erreur, régressions critiques `archive` et `hors-ligne`. |
| Livraison et rejeu | Routeur `1426`, notificateur `1427`, ligne `35` BLOCK / haute, une seule nouvelle alerte. Le second POST navigateur avec `request_id: recette-prod-ctx_60557d5c2de2-k2` rend 200, `duplicate: true`, même run ; ni nouvelle exécution de routage ni nouvelle alerte. Deux livraisons HTTP directement au webhook ne sont pas couvertes. |
| Rapport et revue | Rapport affiché comme lien et récupéré depuis Chromium, HTTP 200, SHA-256 `804c4778ccfb7ab8a0689bcf434ccb73431254c57b993e0f17476c60df69493d` identique côté API. POST navigateur de la revue `archive` → 200, relue `ko` ; `hors-ligne` reste en file. |
| Santé et protections | Cinq sondes HTTPS 200 et TLS vérifié avec la CA interne, aucun nouveau port publié ; Prometheus cible API UP, compteur BLOCK 0 → 1 et reste à 1 après rejeu. POST direct anonyme 401, origine étrangère 403 et non JSON 415. |
| Header Auth | Aucun identifiant `httpHeaderAuth` dans le projet et aucune session opérateur disponible dans le navigateur géré. `GT — API` reste publié à `e9ab2aaf-a7bc-4b17-9fcc-a081df815696`, sans changement. L'opérateur habilité devra créer puis lier le Header Auth aux deux POST sans transmettre le jeton et rejouer le test n8n → API. |

Le [runbook de bascule](#bascule-proposée--ne-pas-exécuter-sans-accord) donne les valeurs et montages exacts. Le conteneur en cours est correctement configuré ; pour toute prochaine recréation, garder cette surcharge et les références qualifiées ou intégrer d'abord la branche révisée dans le dépôt stable. La configuration privée n'a pas été modifiée pendant la recette. Ne pas relancer l'ancien Compose seul en supposant qu'il préservera le webhook.

## Contre-vérification finale

Les constats ci-dessous décrivent l'état **avant la bascule**, le 04/12, et non le conteneur actuel.

**API → webhook.** Le conteneur API vise actuellement `http://caddy:8081/disabled`, pas le webhook n8n. Une lecture du point désactivé répond HTTP 200 côté Caddy ; ce statut ne prouve aucune livraison. Le POST `groundtruth-alerte` est bien enregistré dans n8n sur le routeur actif `scineBJQVLza7rwd` ; l'ancien workflow d'alerte est inactif et le relais externe du notificateur est désactivé. Le BLOCK K2 `af8484ed10334c4587e9ed20b7f26bf5` est `done` en Postgres (80 % → 70 %, `archive` et `hors-ligne`, fin à 22:21:39 UTC). Dernière exécution du routeur : `910`, à 20:39 UTC, PASS fictif de la PR #51 ; dernière exécution du notificateur : `922`, à 21:00 UTC. Ni routage ni journal d'alerte BLOCK n'ont suivi la campagne. Le BLOCK `9fc2e78c9399463ba7fc8d578b7e8ffb` relu par l'Assistant dans la PR #51 est une autre campagne.

**n8n → API.** La PR #51 est ouverte, mais la version publiée de `GT — API` (`jcazlNjH7CqS1Odq`, `e9ab2aaf-a7bc-4b17-9fcc-a081df815696`) est active. Depuis n8n, `GET http://api:8000/orchestration/status` répond 200 sans jeton. L'API refuse une écriture anonyme (401), et les deux nœuds POST de cette version publiée déclarent encore `authentication: none`, sans identifiant. Le jeton d'écriture n'est pas un secret du webhook entrant et ne doit pas lui être transmis.

**Correctif.** `compose.production.yml` prend le webhook sortant dans `GT_N8N_WEBHOOK_URL` et le transmet comme `GROUNDTRUTH_WEBHOOKS`. Une valeur vide désactive l'envoi au lieu d'hériter du récepteur de test. L'URL `http://n8n:5678/webhook/groundtruth-alerte` utilise le réseau Docker déjà partagé, sans traverser Caddy ni dépendre du port hôte. Aucun changement de workflow publié ou de configuration active n'a été appliqué.

### Recette isolée

Depuis la racine, avec Docker Desktop, Bash Git, Python et les deux images locales `gt-prod-infra-api:local` et `docker.n8n.io/n8nio/n8n:2.45.6` :

```bash
bash infra/n8n/recette-locale.sh
OLLAMA_BASE_URL=http://127.0.0.1:1 uv run --project backend --python 3.12 --locked pytest backend/tests -q -m 'not ollama'
```

La recette vérifie d'abord le rendu Compose sans et avec URL, puis publie les sources SDK utiles, avec une table n8n neuve et un identifiant Header Auth fictif, sur un réseau interne jetable. Aucun port publié, volume de production, accès Ollama ni relais externe. Lors de la première recette (n8n sur SQLite), run `87b0c6f0aab04b8bbd9e7666d4d321d0` **BLOCK**, routeur `jjXuMJ5fYKMmTPtm` exécution `7`, notificateur `qOs6Uzgffu6kH113` exécution `8`, ligne d'alerte `1`, priorité haute. `GT — API` (`XerU1GJgbkZSpYAX`) : GET `2`, POST initial `4`, rejeu `6`, revue `10`. Le rejeu du même `request_id` rend `duplicate: true` avec le même run, et les lectures finales retrouvent une seule campagne, une seule alerte et la revue du cas `voyant`. Aucun rejeu direct du webhook n'est couvert : le notificateur fait un `insert` et ne déduplique pas deux livraisons HTTP identiques. L'API ne dispose pas non plus d'une file de remise des alertes passées. Suite backend : 308 réussis, 14 sautés, 2 désélectionnés (sans extra Ragas, Ollama ni Postgres de tests).

Deuxième lancement depuis zéro : run `8381f95c3b484523892adafea86cf2ec` BLOCK, routeur `aoBahWUlQKy6ve2j` (`7`), notificateur `EOIZKKJyUM2kDn3n` (`8`), `GT — API` `7apiCwlPDWcge4xC` (`2`, `4`, `6`, `10`) ; une alerte et une revue. Les deux piles jetables ont été supprimées.

**05/12 — recette avec l'image API OCI et n8n sur PostgreSQL.** Avec `GT_PROOF_API_IMAGE=groundtruth-api:git-c14420d08ab9950267d67db04e04b03e856515c4 bash infra/n8n/recette-locale.sh` (images pgvector et backup locales requises aussi), run `0d46f3a6ae8746e0a885237605d1da6d` BLOCK, routeur `rCjaYAFquhpIdcpK` (`6`), notificateur `b7GtJrxh5lWfNSNf` (`8`), `GT — API` `juzOJiAdhdQX8Vmw` (`2`, `4`, `7`, `10`). Une alerte haute, une seule campagne, une revue. Instantané n8n fictif `187d2ab7`, `check --read-data` sans erreur, deux fichiers restaurés et vérifiés. Nouveau volume et nouvelle base ; le workflow restauré a déchiffré Header Auth et retrouvé le même run au rejeu. Aucun test de restauration n8n sur données de production.

### Santé, persistance et restauration

- Huit services `gt-prod-infra`, seul Caddy publié sur `127.0.0.1:8443`. Les cinq URLs HTTPS répondent 200 avec l'autorité Caddy (`ssl_verify_result=0`, après redirection Kuma) ; les sept points de sonde répondent 200 depuis le conteneur Kuma. Prometheus voit `groundtruth-api` UP. API et frontend sont healthy, pgvector est en 0.8.7. Caddy vise bien le Kuma initialisé de `stack-local` sur 3003, distinct de l'ancienne instance 3011. Joignabilité HTTP ne prouve pas l'existence des sept moniteurs dans le compte Kuma.
- L'API persiste ses campagnes dans Postgres Groundtruth ; volumes distincts pour Postgres, API, Qdrant, Grafana, Prometheus et Caddy. n8n a conservé `stack-local_n8n_data` et sa base `n8n` sur `postgres-pgvector` (`stack-local_pg_data`). Le 503 antérieur venait du nom Docker ambigu `postgres` quand n8n était raccordé aux deux réseaux ; l'hôte déployé est désormais `postgres-pgvector`. La clé de chiffrement n8n est configurée, sans lecture de sa valeur.
- Le volume Restic local contient `f32c89ae` et `ba76c48b` (dernier : 08:58 UTC). Relu en montage lecture seule : `restic --no-lock check --read-data` sans erreur ; restauration vérifiée de quatre fichiers, `pg_restore` en Postgres jetable retrouve `feccb44e641146fe879c3f7fcd4aa8a7|done|PASS`, pgvector 0.8.7, mais pas `af8484ed…` (postérieur). La recette Restic fictive a aussi réussi avec fichiers, SQLite, Postgres et vecteur. Aucune sauvegarde de production déclenchée ; planification et copie hors machine non prouvées. Le périmètre Restic Groundtruth ne couvre pas la base n8n, son volume et sa clé, ni Qdrant, Kuma, Grafana ou Caddy. Prévoir des sauvegardes séparées et des restaurations isolées avant de considérer la pile entière récupérable.

### Construire et vérifier les images avant la bascule

Depuis la racine en Bash Git :

```bash
bash infra/docker/build-production.sh <commit-à-déployer> https://api.groundtruth.localhost:8443
```

Le script construit depuis `git archive` (pas les modifications du worktree), ne publie rien et vérifie le label `org.opencontainers.image.revision` contre le SHA Git complet. Garder la sortie `revision`, `image_id`, `repo_digests` des deux images : un digest local valide ne prouve ni disponibilité en registre distant ni reproductibilité octet par octet. La révision décrit le code incorporé, pas les packs/cibles montés à l'exécution ; la cohérence du catalogue du dépôt stable doit être vérifiée séparément.

| Image construite | Révision OCI / Git | ID image et digest local `sha256` |
| --- | --- | --- |
| `groundtruth-api` | `c14420d08ab9950267d67db04e04b03e856515c4` | `24ea45d43dada6769bacbbf6d2c84bd17c56de4f1d7eecaddc4bf8234be4998e` |
| `groundtruth-frontend` | `c14420d08ab9950267d67db04e04b03e856515c4` | `7fe8f014f73fa4c9053532d1aa43f1ef670b21338362bc28caa9a2fdd3c6a9e2` |

Le frontend construit a répondu 200 sur un réseau coupé. Contrôles sur la pile active sans écriture métier : TLS `0`, GET API/n8n/Grafana/Kuma 200, POST direct anonyme 401, relais frontend origine étrangère 403, type non JSON 415, ressource inconnue 404 ; Prometheus `groundtruth-api` UP, Qdrant 200 et réception OTLP d'un lot vide 200 (pas une preuve de nouvelle trace K2). Backend avec extra Ragas, Ollama/Postgres de test non configurés : 313 réussis, 9 sautés, 2 désélectionnés (`PATH` du Git pour Windows nécessaire dans le shell Hermes).

### Bascule proposée — ne pas exécuter sans accord

**Précontrôle local du 05/12.** `bash infra/n8n/preflight-local.sh` vérifie, sans recréation, le contexte `desktop-linux`, le digest candidat, le tag de retour arrière `groundtruth-api:rollback-7b2b87e84abd`, la file vide et les deux connexions internes. Les packs et cibles montés depuis `C:\Users\benja\dev\groundtruth` concordent avec `c14420d` ; ce dépôt stable est toujours à `3d229a5`. La sauvegarde logique à chaud `8058a1d1` a été vérifiée et restaurée sans toucher aux services ; elle n'inclut pas les volumes ni la clé. La [capture cohérente complète](../backup/restauration.md#point-de-reprise-groundtruth--n8n) reste dans le créneau approuvé.

**Identifiant n8n.** L'inventaire en lecture seule sur le vrai Postgres n8n trouve deux identifiants, de types `ollamaApi` et `anthropicApi`, et **aucun** `httpHeaderAuth`. Ne détourner aucun identifiant existant. L'opérateur n8n ayant accès au projet `CtPClsOTR2m0CQy5` crée le Header Auth depuis l'éditeur autorisé ; le détenteur du jeton déjà configuré dans le fichier privé saisit `Authorization` / `Bearer <jeton>` directement dans le champ masqué, sans le transmettre au Run, au shell, à un export ou à un outil de capture. Ne pas lire la colonne chiffrée, ne pas modifier la base pour configurer le credential. Avant et après publication, vérifier seulement l'ID/la version et le type de liaison des deux nœuds, jamais la valeur.

**Décision demandée au Run :** valider ou non le créneau et le retour arrière, en confirmant qu'un opérateur n8n habilité sera présent pour saisir l'identifiant et publier. Sans cette validation, ni arrêt, ni recréation, ni publication, ni rejeu en production. La disponibilité de l'opérateur fait partie du même go, ce n'est pas une demande de transmission du secret.

1. Depuis le dépôt stable `C:\Users\benja\dev\groundtruth`, intégrer le correctif approuvé et réconcilier la PR #51 avec le graphe déjà publié. Ne pas republier ses sources non authentifiées par-dessus une version configurée. Obtenir le go explicite du coordinateur et du responsable du créneau pour le gel des écritures, l'éventuel arrêt de n8n pour sauvegarde, la recréation de l'API et la publication des nœuds POST ; chaque opération hors de ce périmètre demande un accord séparé. Geler interface, CI et planification, attendre `queued=0`, `running=0`, puis créer et vérifier le [point de reprise Groundtruth + n8n](../backup/restauration.md#point-de-reprise-groundtruth--n8n). Consigner la version publiée `GT — API` et les ID des images/containers. Conserver à part le Compose et le fichier privé antérieurs (sans affichage), le webhook sortant antérieur et l'image API référencée ci-dessous pour le retour arrière.
2. Vérifier la connexion de `n8n` à `gt-prod-infra_groundtruth`, le `POST groundtruth-alerte` publié sur `scineBJQVLza7rwd`, et le relais externe toujours désactivé. Si la connexion a disparu, rétablir uniquement après accord : `docker network connect gt-prod-infra_groundtruth n8n`. Ne pas recréer n8n pour cette bascule. Avant une future recréation de n8n, rendre le réseau partagé persistant dans son Compose et conserver `DB_POSTGRESDB_HOST=postgres-pgvector`.
3. Rétablir n8n sans reprendre les planifications ; confirmer qu'il est prêt avec `/healthz/readiness`. Depuis le worktree révisé, lancer les commandes ci-dessous avec les chemins d'exploitation stables. Passer le digest et l'URL par variables de session jusqu'à la recette validée, sans modifier encore le fichier privé. `up` recrée **uniquement l'API** : courte indisponibilité, pas de rebuild ni de redémarrage de Postgres, Caddy ou n8n. Le frontend construit n'est pas activé dans cette bascule.

   ```powershell
   # Depuis la racine du worktree révisé ; épingler les chemins de la pile stable.
   $stable = 'C:\Users\benja\dev\groundtruth\infra'
   $overlay = (Resolve-Path 'infra/compose.production.yml').Path
   $gt = @('--project-directory',$stable,'-p','gt-prod-infra','--env-file',"$env:USERPROFILE\.groundtruth-secrets\gt-prod.env",'-f',"$stable/docker-compose.yml",'-f',$overlay)
   $previous = docker inspect --format '{{.Image}}' gt-prod-infra-api-1
   $rollback = 'groundtruth-api:rollback-7b2b87e84abd'
   if ($previous -ne 'sha256:7b2b87e84abd34de52eb5e526aa68cf72c414edb0df1af19fe2549f5142d0566' -or (docker image inspect --format '{{.Id}}' $rollback) -ne $previous) { throw 'Réviser le retour arrière : image active différente' }
   $env:GT_N8N_WEBHOOK_URL = 'http://n8n:5678/webhook/groundtruth-alerte'
   $env:GT_API_IMAGE = 'groundtruth-api@sha256:24ea45d43dada6769bacbbf6d2c84bd17c56de4f1d7eecaddc4bf8234be4998e'
   $expected = docker image inspect --format '{{.Id}}' $env:GT_API_IMAGE
   if ($LASTEXITCODE -ne 0 -or -not $expected) { throw 'Image locale non disponible' }
   $label = docker image inspect --format '{{index .Config.Labels "org.opencontainers.image.revision"}}' $env:GT_API_IMAGE
   if ($label -ne 'c14420d08ab9950267d67db04e04b03e856515c4') { throw 'Révision OCI inattendue' }
   docker compose @gt config --quiet
   if ($LASTEXITCODE -ne 0) { throw 'Compose invalide' }
   # Continuer seulement si le candidat qualifié, sa référence dans config --images et la file vide sont confirmés.
   docker compose @gt up -d --no-deps --no-build --pull never --wait --wait-timeout 60 api
   if ($LASTEXITCODE -ne 0 -or (docker inspect --format '{{.Image}}' gt-prod-infra-api-1) -ne $expected) { throw 'Retour arrière requis' }
   docker compose @gt exec -T api python -c "import os, urllib.request; assert os.environ.get('GROUNDTRUTH_WEBHOOKS') == 'http://n8n:5678/webhook/groundtruth-alerte'; print(urllib.request.urlopen('http://n8n:5678/healthz/readiness', timeout=5).status)"
   docker exec n8n node -e "fetch('http://api:8000/orchestration/status').then(async r=>{if(!r.ok)throw Error(r.status);console.log((await r.json()).queue)})"
   ```

4. Pour les écritures **n8n → API**, Benjamin crée l'identifiant **Header Auth** `Groundtruth API` dans le même projet que le workflow, nom d'en-tête `Authorization`, valeur `Bearer <jeton de production>` saisie uniquement dans n8n. Dans `GT — API`, associer cet identifiant aux deux nœuds POST (« avec request_id, avec reprise » et « une seule fois ») via **Generic Credential Type → Header Auth** ; laisser le GET en **None**. Publier, puis relire la version active. Ne reprendre les planifications qu'après une recette fictive autorisée : copier `backend/tests/fixtures/pack` vers `packs/fictif` et les cibles `baseline.yaml` et `candidate.yaml` du même dossier de fixtures vers `targets/recette-n8n-baseline.yaml` et `targets/recette-n8n-candidate.yaml`, uniquement si ces trois destinations sont absentes des catalogues montés. Appeler `GT — API` via un workflow manuel sans webhook ni planification, avec `method: POST`, `path: /runs`, `body: {pack: fictif, baseline: recette-n8n-baseline.yaml, candidate: recette-n8n-candidate.yaml, repeats: 1, request_id: <clé de recette unique>}`. Rejouer le même corps, vérifier le même run et une seule alerte haute ; vérifier `POST /reviews` avec le cas `voyant` de ce run. Consigner les identifiants et retirer uniquement les trois fixtures ajoutées avant de rouvrir les écritures. Pas de rejeu automatique de `af8484ed…` ni d'envoi externe.
5. Si une vérification échoue avant reprise, garder le gel. Dans le même terminal, appliquer `$env:GT_N8N_WEBHOOK_URL = 'http://caddy:8081/disabled'` et `$env:GT_API_IMAGE = $rollback` et relancer **la même** commande `up`. Vérifier `.Image == $previous`, webhook antérieur, HTTP 200/TLS, Postgres et écoute n8n. Si une version n8n a été publiée, réactiver `e9ab2aaf-a7bc-4b17-9fcc-a081df815696` (ou la version vérifiée au gel si la procédure est revue) et relire le graphe actif. Ne pas utiliser `down -v` et ne pas restaurer une base en place. Après succès, faire intégrer la surcharge au dépôt d'exploitation et consigner le digest et l'URL dans la config privée avant de relâcher le gel ; après retour arrière, conserver la config privée antérieure. Sinon une recréation ultérieure pourrait reprendre l'ancien réglage.

## Raccordement à la base de production (PR #51)

Le conteneur `n8n` de `stack-local` rejoint directement le service Compose `api` sur `gt-prod-infra_groundtruth`. Le raccordement n’a demandé ni redémarrage ni nouveau port public. Après recréation du conteneur n8n, rétablir son accès au réseau si nécessaire.

```powershell
docker network connect gt-prod-infra_groundtruth n8n
docker exec n8n node -e "fetch('http://api:8000/runs?limit=1').then(async r=>{if(!r.ok)throw Error(r.status);const [run]=await r.json();console.log(run.id,run.decision)})"
```

Le GET sans jeton a renvoyé 200 et le run `9fc2e78c9399463ba7fc8d578b7e8ffb` (BLOCK). Un POST sans jeton à `/runs` avec un objet vide a renvoyé 401. Le jeton est configuré dans `%USERPROFILE%\.groundtruth-secrets\gt-prod.env`.

### Publication SDK et MCP

Le catalogue MCP renvoie neuf workflows `GT —` actifs. Les trois sources qui utilisent l’URL ont été validées via `validate_workflow`. Après avoir vérifié les versions actives des dépendances, `update_workflow` puis `publish_workflow` ont publié l’API (`e9ab2aaf…`), la dernière campagne (`62a582d9…`) puis l’Assistant (`3dcde18c…`). Les six autres workflows étaient déjà publiés. La vérification finale du graphe actif des neuf workflows confirme l’absence de l’ancienne URL.

Avec Node prenant en charge les imports TypeScript, rendre les sources autonomes avant de les transmettre au validateur MCP. Pour un autre environnement, remplacer l’URL dans la variable de la première ligne.

```powershell
$env:GROUNDTRUTH_N8N_API_URL = 'http://api:8000'
foreach ($workflow in 'gt-api', 'gt-derniere-campagne', 'gt-assistant') {
    node infra/n8n/render-workflow.mjs "infra/n8n/$workflow.workflow.ts"
    if ($LASTEXITCODE) { throw $workflow }
}
Remove-Item Env:GROUNDTRUTH_N8N_API_URL
git diff --check
```

La suite backend hors Ollama, avec la commande ci-dessous, a donné 313 tests réussis, 9 sautés et 2 désélectionnés.

```powershell
$env:OLLAMA_BASE_URL = 'http://127.0.0.1:1'
uv run --project backend --python 3.12 --locked --extra ragas pytest backend/tests -q -m 'not ollama'
Remove-Item Env:OLLAMA_BASE_URL
```

### Activation des écritures par Benjamin

1. Dans le projet Groundtruth n8n, créer l’identifiant **Header Auth** `Groundtruth API`. Saisir `Authorization` dans **Name** et `Bearer <jeton>` dans **Value**, en utilisant la valeur de `GROUNDTRUTH_API_TOKEN` du fichier de production.
2. Dans **GT — API**, ouvrir les nœuds **Envoyer à l’API (POST /runs avec request_id, avec reprise)** et **Envoyer à l’API (POST, une seule fois)**. Pour chacun, sélectionner **Generic Credential Type**, puis **Header Auth**, puis **Groundtruth API**. Le nœud GET utilise **None**.
3. Enregistrer et publier **GT — API**. Tant que l’identifiant manque, les lectures fonctionnent. Les soumissions nocturnes, les relances et le formulaire de revue reçoivent HTTP 401.

### Recette sur la version publiée

- [Assistant 903](http://n8n.localhost/workflow/aS9QuUvN91sN4Q5n/executions/903). À « Quels cas critiques ont régressé dans la dernière campagne ? », l’Assistant a répondu « Campagne 9fc2e78c9399463ba7fc8d578b7e8ffb · BLOCK » et a cité `archive` et `hors-ligne`.
- Les sept questions historiques ont donné les réponses attendues sur les données de production. K2 0.9B est installé et son inventaire ne le signalait pas chargé au moment de la mesure ([900](http://n8n.localhost/workflow/aS9QuUvN91sN4Q5n/executions/900), [902](http://n8n.localhost/workflow/aS9QuUvN91sN4Q5n/executions/902)). Deux revues attendaient ([901](http://n8n.localhost/workflow/aS9QuUvN91sN4Q5n/executions/901), [907](http://n8n.localhost/workflow/aS9QuUvN91sN4Q5n/executions/907)). Le verdict et les régressions correspondent à la dernière campagne ([905](http://n8n.localhost/workflow/aS9QuUvN91sN4Q5n/executions/905), [908](http://n8n.localhost/workflow/aS9QuUvN91sN4Q5n/executions/908)). L’Assistant a refusé la demande de lancer une campagne ([911](http://n8n.localhost/workflow/aS9QuUvN91sN4Q5n/executions/911)). La recette n’a lancé aucune campagne K2.
- [Routeur 910](http://n8n.localhost/workflow/scineBJQVLza7rwd/executions/910). Le webhook publié a accusé réception du PASS fictif avec `journal: null`. La branche de notification n’a pas été exécutée.

## Preuves antérieures au raccordement

Périmètre. Instance locale publiée `n8n.localhost`, projet Groundtruth. Neuf workflows `GT —` actifs, dont le sous-workflow de lecture de la dernière campagne. Les exécutions ci-dessous utilisent les versions publiées, sauf la préparation de fixtures explicitement indiquée. Les campagnes utilisent des cibles stub et des données fictives.

| Parcours | Exécutions n8n | Vérification |
|---|---|---|
| Campagne nocturne PASS, suivi, historique, routage interne | [325](http://n8n.localhost/workflow/KIv6bvD9j6uLJ54S/executions/325), [659](http://n8n.localhost/workflow/KIv6bvD9j6uLJ54S/executions/659), [671](http://n8n.localhost/workflow/KIv6bvD9j6uLJ54S/executions/671) ; routeur [674](http://n8n.localhost/workflow/scineBJQVLza7rwd/executions/674) | Les deux rejeux de la clé `nuit:2026-12-04:1` reçoivent HTTP 200, `duplicate: true`, même run `634b7d9f4ec24ad8b377763efdb67f4c`. Une seule ligne d’historique (nº 3) et aucune notification pour PASS. |
| BLOCK réel du moteur stub jusqu’au journal publié | Routeur [675](http://n8n.localhost/workflow/scineBJQVLza7rwd/executions/675) | `POST /runs` crée `c71caab1c9dd4e9db99cd572479a38fd`, cas critique `voyant`. Le moteur poste le verdict au vrai webhook. Le notificateur écrit la ligne nº 13, priorité haute. Second POST avec le même `request_id` → `duplicate: true`, même ID. |
| WARN réel du moteur stub | Routeur [677](http://n8n.localhost/workflow/scineBJQVLza7rwd/executions/677) | Run `90ad5950afc24a819c43d8e717abab0c`. Le notificateur écrit la ligne nº 14, priorité normale, avec rappel de la file de revue. Second POST → `duplicate: true`, même ID. |
| Revue horaire et formulaire valide | [669](http://n8n.localhost/workflow/abhLtOQY3ZktVbVZ/executions/669), [679](http://n8n.localhost/workflow/abhLtOQY3ZktVbVZ/executions/679) | Lecture de la file vide, puis POST HTTP 200. La revue `devis-robinet` du run `634b7d9f4ec24ad8b377763efdb67f4c` apparaît dans `GET /reviews`. |
| Échec réel du formulaire et Error Trigger | Formulaire [661](http://n8n.localhost/workflow/abhLtOQY3ZktVbVZ/executions/661), gestionnaire [663](http://n8n.localhost/workflow/9jjsuf7XqoDe4LWl/executions/663) | Le POST de revue d’une campagne inexistante retourne HTTP 404. Exécution du formulaire en erreur, puis `GT — erreurs` en mode `error` écrit la ligne nº 12 via le notificateur. |
| Échec nocturne attendu via l’API | Nocturne [684](http://n8n.localhost/workflow/KIv6bvD9j6uLJ54S/executions/684), API [688](http://n8n.localhost/workflow/jcazlNjH7CqS1Odq/executions/688) | Répétitions invalides dans la ligne stub nº 3. Le POST retourne réellement HTTP 422 et le contrôleur inscrit `echec` dans l’historique nº 4, clé `nuit:2026-12-04:3`. |
| Surveillance saine, reprise et déduplication du retour | Surveillance [667](http://n8n.localhost/workflow/YopGYZoesG0M321C/executions/667), [692](http://n8n.localhost/workflow/YopGYZoesG0M321C/executions/692), [698](http://n8n.localhost/workflow/YopGYZoesG0M321C/executions/698), reprise [695](http://n8n.localhost/workflow/KIv6bvD9j6uLJ54S/executions/695) | La sonde réelle repasse l’API à `disponible`, une seule alerte de retour nº 15. La reprise lit le vrai journal d’échec et soumet `n8n-relance` avec la même clé `nuit:2026-12-04:3`. Le run `977bdd8dab944ba0944f08c2cdba87a1` est `PASS`, historique nº 5. La sonde suivante n’émet ni alerte ni relance. |

## Conditions et limites

- BLOCK et WARN ont été calculés par l’API de la révision `8082c28`, sur une base SQLite isolée (port 18113). Les cibles sont `backend/tests/fixtures/baseline.yaml` et `candidate.yaml`. Le pack des fixtures a été copié dans le catalogue temporaire. Pour WARN, seule la politique `block_on_critical` de la copie a été désactivée. Le moteur a utilisé `GROUNDTRUTH_WEBHOOKS=http://127.0.0.1:5678/webhook/groundtruth-alerte`. L’API isolée a été arrêtée après vérification.
- Le retour API de la preuve de reprise part d’un état `indisponible` amorcé dans la table (préparation nº 691). L’API partagée est restée en service. Les sondes, la lecture de l’échec réel, la notification, le POST de reprise et la persistance du verdict ont tourné dans n8n. La ligne de planification fictive nº 3 a été désactivée (697). Le workflow auxiliaire a été archivé. L’échec reste dans l’historique pour l’audit ; une reprise ultérieure de la même clé est idempotente.
- La coupure réseau effective, la limite d’attente de 24 h et le rappel horaire avec une file non vide restent hors preuve. Le déclencheur du rappel horaire a été lancé via MCP, comme les rejeux nocturnes. L’exécution planifiée 325 date de 02 h.
- Assistant. Les cinq questions de la preuve précédente sont dans [BENCHMARKS.md](../../docs/BENCHMARKS.md), exécutions 207, 209 et 211–213. Après la PR #45 (version publiée `1c21570c`), le chantier a rapporté 7 questions sur 7 justes (exécutions 797 à 805) ; l'audit final du 04/12 ne les a pas rejouées.

## Vérifications locales

```powershell
$env:OLLAMA_BASE_URL = 'http://127.0.0.1:1'
uv run --project backend --python 3.12 --locked --extra ragas pytest backend/tests -q -m "not ollama"
Get-ChildItem infra/n8n/gt-*.workflow.ts | ForEach-Object {
    node --check $_.FullName
    if ($LASTEXITCODE) { throw $_.Name }
}
git diff --check
```

Résultat. 243 tests réussis, 9 sautés, 2 désélectionnés. Les neuf fichiers SDK passent le contrôle syntaxique.
