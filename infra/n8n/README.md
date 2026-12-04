# Orchestration n8n de Groundtruth

Les neuf workflows de la phase 4 sont des fichiers autonomes au format SDK n8n. Le moteur Python conserve les évaluations, les statistiques et les verdicts.

Les [preuves de production](PRODUCTION.md) donnent les identifiants des exécutions, les conditions d’essai et les limites.

| Fichier | Rôle |
|---|---|
| `gt-api.workflow.ts` | Sous-workflow HTTP. Accepte `method`, `path`, `body` et rend `{ok, status, data, error}`. Les lectures et les soumissions de campagne idempotentes réessaient trois fois en cas d’erreur de transport. Les revues sont envoyées une seule fois. |
| `gt-notifier.workflow.ts` | Enregistre la notification dans « Groundtruth — alertes ». Le relais externe est désactivé. |
| `gt-erreurs.workflow.ts` | Enregistre les échecs automatiques de n8n avec une priorité haute. L’entrée de sous-workflow accepte un objet `event` fictif pour les essais. |
| `gt-routage.workflow.ts` | Reprend `POST /webhook/groundtruth-alerte`. BLOCK produit une alerte haute. WARN produit une alerte normale avec un lien vers la revue. PASS reste dans l’historique de la campagne. |
| `gt-revue-humaine.workflow.ts` | Rappelle les revues en attente chaque heure, avec un comptage plafonné à 100. Le formulaire « Revue rapide » envoie la revue à l’API avant de confirmer l’enregistrement. |
| `gt-campagne-nocturne.workflow.ts` | À 02 h ou sur déclenchement manuel, traite jusqu’à 50 lignes actives. La clé idempotente combine le jour et l’identifiant de la ligne. Le suivi relit l’API chaque minute pendant 24 h au plus et inscrit le résultat dans l’historique avant de le router. |
| `gt-surveillance.workflow.ts` | Toutes les 5 minutes et à réception d’un signal Uptime Kuma, sonde l’API et la version d’Ollama. Compare aux états mémorisés et journalise les transitions. Lorsque les deux services sont à nouveau disponibles, demande la relance d’au plus 50 échecs nocturnes enregistrés dans les sept derniers jours. |
| `gt-derniere-campagne.workflow.ts` | Lit la dernière campagne et son verdict en deux GET. Renvoie l’identifiant, la date, le verdict, ses motifs et les régressions. |
| `gt-assistant.workflow.ts` | Répond directement aux questions reconnues sur la dernière campagne via le sous-workflow de lecture. Les autres questions passent par le chat local K2 Horizon 0.9B et ses outils en lecture seule. |

### Déploiement

1. Utiliser une API incluant les routes du § 16.2 (`orchestration-api`), et ouvrir le projet n8n `CtPClsOTR2m0CQy5`. Régler le fuseau horaire des workflows sur `Europe/Paris`. Pour toute campagne planifiée avec K2, utiliser `targets/k2-v1-09b.yaml` (`ifm/k2-horizon:0.9b`).
2. Vérifier les quatre tables et leurs colonnes dans ce projet. Les références dans les fichiers utilisent le nom exact.

   | Table | Colonnes |
   |---|---|
   | Groundtruth — alertes | `decision, priorite, cas_critiques_regresses, cas_regresses, liste_cas, message, recu_le` |
   | Groundtruth — campagnes planifiées | `pack, baseline, candidate, repeats, actif, note` |
   | Groundtruth — historique des campagnes | `run_id, trigger, pack, baseline, candidate, decision, statut, debut, fin` |
   | Groundtruth — état des services | `service, etat, depuis, detail` |

3. Les trois nœuds HTTP de `GT — API` utilisent `authentication: "none"` tant que le jeton est vide. Pour activer `GROUNDTRUTH_API_TOKEN`, Benjamin crée l’identifiant Header Auth « Groundtruth API » dans n8n, avec l’en-tête `Authorization` et la valeur `Bearer <jeton>`. Sur les deux nœuds **POST**, choisir `genericCredentialType`, le type `httpHeaderAuth` et cet identifiant. Le nœud GET conserve `authentication: "none"`.
4. Pour une nouvelle instance, valider chaque fichier avec `validate_workflow`, puis l’importer et publier les dépendances en premier. Suivre l’ordre du tableau et remplacer dans les fichiers les identifiants de sous-workflows par ceux de l’instance cible. Régler `errorWorkflow` sur l’identifiant de **GT — erreurs** via `update_workflow`, sauf pour ce workflow lui-même. Pour l’Assistant, le nœud Chat Ollama requiert un identifiant Ollama configuré avec `http://host.docker.internal:11434`.
5. Au moment de publier le routage, désactiver l’ancien workflow d’alerte pour libérer le chemin `groundtruth-alerte`. Conserver l’URL du webhook dans `GROUNDTRUTH_WEBHOOKS`. Pour WARN et BLOCK, le webhook du moteur déclenche la notification. Le routeur reçoit également le verdict du suivi nocturne avec `livre_par_webhook: true`, ce qui supprime le deuxième envoi. Brancher, le cas échéant, la notification Uptime Kuma sur `POST /webhook/groundtruth-surveillance`.

| Workflow | Identifiant | Nœuds | Publié | Essai sur l’instance |
|---|---|---:|---|---|
| GT — notifier | `Qq604IiH5xhRuS2p` | 6 | Oui | Ligne BLOCK nº 5 dans les alertes |
| GT — erreurs | `9jjsuf7XqoDe4LWl` | 6 | Oui | Exécution nº 17 déclenchée par le formulaire invalide, succès |
| GT — API | `jcazlNjH7CqS1Odq` | 9 | Oui | Exécution nº 21, `GET /orchestration/status` HTTP 200 |
| GT — routage des verdicts | `scineBJQVLza7rwd` | 7 | Oui | Webhook BLOCK fictif, alerte haute nº 5 |
| GT — revue humaine | `abhLtOQY3ZktVbVZ` | 10 | Oui | Exécution nº 19, revue `devis-robinet` visible dans `GET /reviews` |
| GT — campagne nocturne | `KIv6bvD9j6uLJ54S` | 15 | Oui | Exécution nº 7, stub/stub PASS, historique nº 1 |
| GT — surveillance | `YopGYZoesG0M321C` | 15 | Oui | Exécution nº 13, écrit les deux états disponibles. Deux sondes API simulées (nº 28 et 30) donnent une seule alerte de panne (nº 7). La sonde réelle nº 31 donne une seule alerte de retour (nº 8). Après une panne simulée distincte, l’exécution nº 40 a relayé un échec fictif à la campagne nocturne (nº 43). L’API confirme une relance stub PASS. |
| GT — dernière campagne | `VyXrSgRyFUvh5Mlk` | 5 | Oui | Deux lectures réelles PASS et un verdict BLOCK fictif épinglé |
| GT — assistant | `aS9QuUvN91sN4Q5n` | 16 | Oui | Cinq questions via le chat publié et deux rejeux BLOCK, résultats dans `docs/BENCHMARKS.md` |

La relance recherche une ligne de même pack et de mêmes cibles dans les 50 lignes actives lues. Garder une seule ligne active par combinaison pour que `repeats` soit déterministe. Une relance d’un run déjà créé utilise une clé dérivée de son identifiant. Si l’appel initial n’a rendu aucun identifiant, la relance réutilise la clé de soumission initiale. Un délai de suivi dépassé est inscrit comme `delai_depasse`. L’exécution côté API peut encore être active, donc la surveillance ne la relance pas.

### Essai de bout en bout

Exécuter l’essai sur les tables de test avec des données fictives. Pour un essai à partir de Windows avec n8n dans Docker, utiliser une API de test accessible depuis le conteneur et une base SQLite jetable.

```powershell
$env:GROUNDTRUTH_DB = Join-Path $env:TEMP ("groundtruth-n8n-" + [guid]::NewGuid() + ".db")
$env:GROUNDTRUTH_WEBHOOKS = "http://localhost:5678/webhook/groundtruth-alerte"
$env:OLLAMA_BASE_URL = "http://127.0.0.1:1"
uv run --project backend --python 3.12 --locked uvicorn groundtruth.api:app --host 0.0.0.0 --port 8100
```

1. Créer une ligne active avec `artisans-btp`, `targets/stub-v1.yaml` pour les deux cibles et `repeats=1`. Déclencher manuellement la campagne nocturne. Vérifier une ligne `done / PASS` dans l’historique. Déclencher à nouveau le même jour et vérifier que l’identifiant du run est stable.
2. Sur un environnement de test, préparer une candidate stub fictive dans `targets/` en retirant de la copie de `stub-v1.yaml` la règle `triage_urgence` qui couvre `gaz`. Utiliser une **nouvelle ligne planifiée** pour cette candidate. Vérifier un seul signalement BLOCK de priorité haute et la ligne d’historique correspondante.
3. Soumettre « Revue rapide » avec l’identifiant du run et un de ses cas. Vérifier que la revue apparaît dans `Invoke-RestMethod http://localhost:8100/reviews`. Rejouer avec un cas fictif inexistant et vérifier l’échec du formulaire.
4. Avec API et Ollama disponibles dans l’environnement de validation, lancer la surveillance une fois, arrêter uniquement le PID de l’API de test puis lancer la surveillance deux fois. Vérifier une seule alerte de panne API. Relancer l’API et relancer la surveillance. Vérifier une seule alerte de retour et, si une campagne nocturne a été inscrite en échec, un run marqué `n8n-relance`. La sonde Ollama lit `/api/version` sans génération.
5. Tester l’entrée de rejeu de `GT — erreurs` avec un objet contenant `workflow.name` et `execution.id` fictifs. L’Error Trigger s’utilise avec un échec en exécution automatique.

Vérification syntaxique locale depuis la racine du dépôt.

```powershell
Get-ChildItem infra/n8n/gt-*.workflow.ts | ForEach-Object {
    node --check $_.FullName
    if ($LASTEXITCODE -ne 0) { throw $_.Name }
}
git diff --check
```

### Ancien workflow d’alerte

Dépublié lors de la reprise du webhook par **GT — routage des verdicts** (id historique `zWivEJ3S8eKxN7bs`). L’ancien workflow avait été testé avec des verdicts BLOCK et WARN fictifs.

- Déclencheur : webhook `POST /webhook/groundtruth-alerte`. Le moteur y poste le verdict JSON quand la décision vaut WARN ou BLOCK.
- Côté Groundtruth : `GROUNDTRUTH_WEBHOOKS=http://localhost:5678/webhook/groundtruth-alerte`. On peut mettre plusieurs URL, séparées par des virgules. `n8n.localhost` n'est résolu que par les navigateurs et curl, pas par Python ; en conteneur, utiliser `http://<hôte n8n>:5678/...`.
- Vérifié de bout en bout : mutation `oubli-gaz` du pack `artisans-btp`, verdict BLOCK, `engine.alert()`, n8n (HTTP 200, ligne ajoutée au journal, priorité haute).
- Étapes :
  1. formatage : décision, taux avant/après, p-value, cas régressés avec la marque [CRITIQUE] ;
  2. **journal** : une ligne dans la table n8n « Groundtruth — alertes » (decision, priorite, cas_critiques_regresses, cas_regresses, liste_cas, message, recu_le) ;
  3. tri BLOCK (priorité haute) ou WARN (priorité normale) ;
  4. accusé de réception JSON (`{recu, priorite, journal, message, cas}`).
- Canal externe : aucun identifiant n'est stocké ici. Pour Telegram, Slack ou e-mail, ajouter le nœud du canal sur chaque branche, avant l'accusé de réception.
- Pour recréer le workflow ailleurs :
  1. créer la table « Groundtruth — alertes » avec ces colonnes ;
  2. passer `groundtruth-alerte.workflow.ts` (SDK n8n, validé) à `validate_workflow` puis à `create_workflow_from_code`.
