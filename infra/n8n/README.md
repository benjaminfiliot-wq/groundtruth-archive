# Workflow n8n « Groundtruth — alerte de régression »

Créé dans le n8n local (projet personnel, id `zWivEJ3S8eKxN7bs`), **non publié** : à activer à la main.

- Déclencheur : webhook `POST /webhook/groundtruth-alerte` (le moteur y poste le verdict JSON quand la décision vaut WARN ou BLOCK).
- Côté Groundtruth : `GROUNDTRUTH_WEBHOOKS=http://<hôte n8n>:5678/webhook/groundtruth-alerte` (plusieurs URL séparées par des virgules).
- Étapes : formatage (décision, taux avant/après, p-value, cas régressés avec marque [CRITIQUE]) → tri BLOCK / WARN → accusé de réception JSON.
- Canal de notification (Telegram, Slack, e-mail) à brancher sur chaque branche : aucun identifiant n'est stocké ici.

Le code source du workflow (SDK n8n) est dans `groundtruth-alerte.workflow.ts`.
