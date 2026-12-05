# Clôture des évaluations — 5 décembre 2026

Suite de `78e268e` et de la revue indépendante (M3–M5). Périmètre : données fictives, worktree isolé, aucun appel à un service de production, aucun changement de seuil, aucune API payante. Les preuves du premier passage restent dans [le contre-audit](README.md).

## Décision de production : jugement humain

La validation séparée et figée du juge `det-short` compte 12 cas distincts, équilibrés, évalués trois fois : **36/36 scores valides, VP/FP/FN/VN = 15/3/3/15**, soit précision et rappel **83,3 % / 83,3 %**, sous le minimum de **85 %**. Ses 12 scores sont stables, ce qui ne rend pas les répétitions indépendantes. [Sorties brutes](juge-corrige.json). Pas de nouvelle optimisation sur ce jeu, ni de nouveau label présenté comme indépendant après coup. Le juge reste non qualifié ; Qwen3 et les règles restent des signaux, pas des barrières de publication.

La politique est testée par l'API sur deux exécutions `PASS`, avec juge désactivé puis K2 simulé notant 5/5 : les deux cas restent en file à chaque exécution, aucune revue n'est écrite automatiquement, le POST sans jeton est refusé (401), la note blanche est refusée (422), et seul le POST autorisé `ok` ou `ko` avec note sort le cas de la file sans réécrire le verdict. L'interface explique l'obligation et désactive la soumission sans note. Pour toute promotion, l'opérateur vérifie les avis humains, et pas seulement le verdict automatique. Le jeton de service n'identifie pas la personne et ne doit pas servir à un robot d'auto-approbation. Pas de rétro-migration des campagnes historiques, ni d'attestation de cette politique sur la pile actuellement déployée.

## Cache et concurrence

- **Cache v2 :** la graine fait partie de la clé ; la provenance utilise l'URL effective et le digest lu via `/api/tags` au début de la campagne cible. Tests de graine, de serveur à digest identique, de remplacement de digest sous le même tag et de digest indisponible. Le dernier cas contourne le cache (0/0), tout comme OpenAI générique qui ne publie pas de digest portable. Pas de permutation réelle de modèle ni de garantie en cas de remplacement de tag en plein run. Une première passe met en cache v2 seulement, sans réutiliser les anciennes lignes.
- **API unique :** un test concurrent tient une campagne modèle sur une barrière et lance un banc et deux propositions. Les trois attendent pendant que GET packs reste disponible ; après relâchement, le banc et la campagne terminent, 4 IDs uniques dans 2 lots et le pack conserve ses 2 cas. Le verrou couvre la lecture des lots jusqu'à leur sauvegarde. Un redémarrage classe les bancs abandonnés `queued` et `running` en `error`, sans nouveau travail silencieux. Pas de reprise automatique, de FIFO inter-types, de garantie en charge élevée ni de coordination avec les CLI/recherche hors verrou.

## Commandes

```bash
# Avec OLLAMA_BASE_URL=http://127.0.0.1:1, en neutralisant les variables de production :
uv run --project backend --python 3.12 --locked --extra ragas pytest backend/tests -q -rs -m 'not ollama'
uv run --project backend --python 3.12 --locked --extra ragas python scripts/audit_evaluations.py offline <dossier-neuf>
npm --prefix frontend ci --no-fund --no-audit
npm --prefix frontend test
npm --prefix frontend run typecheck
npm --prefix frontend run lint
npm --prefix frontend run build
# Seulement après réservation du créneau partagé ; dossier de sortie inexistant :
uv run --project backend --python 3.12 --locked python scripts/preuve_evaluations_cloture.py <dossier-neuf> --slot-file <creneau-ollama.md> --holder '<détenteur exact>'
```
