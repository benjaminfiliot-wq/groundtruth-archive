# Validation de production des workflows n8n — 04/12/2026

## Raccordement à la base de production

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
