# Workflow n8n « Groundtruth — alerte de régression »

Publié (actif) dans le n8n local (projet personnel, id `zWivEJ3S8eKxN7bs`), testé de bout en bout le 03/12/2026 avec un verdict BLOCK et un verdict WARN fictifs.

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
