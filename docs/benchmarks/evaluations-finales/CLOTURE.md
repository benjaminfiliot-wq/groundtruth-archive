# Clôture des évaluations — 5 décembre 2026

Suite de `78e268e` et de la revue indépendante (M3–M5). Périmètre : données fictives, worktree isolé, aucun appel à un service de production, aucun changement de seuil, aucune API payante. Les preuves du premier passage restent dans [le contre-audit](README.md).

## Décision de production : jugement humain

La validation séparée et figée du juge `det-short` compte 12 cas distincts, équilibrés, évalués trois fois : **36/36 scores valides, VP/FP/FN/VN = 15/3/3/15**, soit précision et rappel **83,3 % / 83,3 %**, sous le minimum de **85 %**. Ses 12 scores sont stables, ce qui ne rend pas les répétitions indépendantes. [Sorties brutes](juge-corrige.json). Pas de nouvelle optimisation sur ce jeu, ni de nouveau label présenté comme indépendant après coup. Le juge reste non qualifié ; Qwen3 et les règles restent des signaux, pas des barrières de publication.

La politique est testée par l'API sur deux exécutions `PASS`, avec juge désactivé puis K2 simulé notant 5/5 : les deux cas restent en file à chaque exécution, aucune revue n'est écrite automatiquement, le POST sans jeton est refusé (401), la note blanche est refusée (422), et seul le POST autorisé `ok` ou `ko` avec note sort le cas de la file sans réécrire le verdict. L'interface explique l'obligation et désactive la soumission sans note. Pour toute promotion, l'opérateur vérifie les avis humains, et pas seulement le verdict automatique. Le jeton de service n'identifie pas la personne et ne doit pas servir à un robot d'auto-approbation. Pas de rétro-migration des campagnes historiques, ni d'attestation de cette politique sur la pile actuellement déployée.

## Cache et concurrence

- **Cache v2 :** la graine fait partie de la clé ; la provenance utilise l'URL effective et le digest lu via `/api/tags` au début de la campagne cible. Tests de graine, de serveur à digest identique, de remplacement de digest sous le même tag et de digest indisponible. Le dernier cas contourne le cache (0/0), tout comme OpenAI générique qui ne publie pas de digest portable. Pas de permutation réelle de modèle ni de garantie en cas de remplacement de tag en plein run. Une première passe met en cache v2 seulement, sans réutiliser les anciennes lignes.
- **API unique :** un test concurrent tient une campagne modèle sur une barrière et lance un banc et deux propositions. Les trois attendent pendant que GET packs reste disponible ; après relâchement, le banc et la campagne terminent, 4 IDs uniques dans 2 lots et le pack conserve ses 2 cas. Le verrou couvre la lecture des lots jusqu'à leur sauvegarde. Un redémarrage classe les bancs abandonnés `queued` et `running` en `error`, sans nouveau travail silencieux. Pas de reprise automatique, de FIFO inter-types, de garantie en charge élevée ni de coordination avec les CLI/recherche hors verrou.

## Vérification hors ligne

Suite locale Python 3.12 avec extra Ragas, Ollama coupé et Postgres/pgvector jetable : **329 réussis**, 1 saut Restic sous Windows, 2 tests Ollama désélectionnés (64,39 s). L'audit recompare exactement le JSON d'intégrité du contre-audit (4 packs, 131 cas, 30 fichiers, zéro anomalie détectée) ; les **393/393** répétitions sous stub passent, et les huit rapports de mutations à 1 et 3 workers conservent les quatre empreintes précédemment publiées (9 BLOCK, 1 WARN sur les 10 régressions, 5 PASS neutres, 4 mutations hors fournisseur).

Le bloc concurrence/revue passe sur cinq exécutions consécutives (4 tests par exécution). Frontend : 111 tests, typecheck, lint et build verts. Ruff `E9,F` passe sur le code Python modifié.

La revue indépendante a identifié une porte CI permissive ; son correctif relève d'un chantier séparé. Pour cette PR, ne pas déduire une réussite backend d'un voyant vert : lire aussi le compteur pytest dans le journal du run exact. Les changements ici ne qualifient ni n8n, ni les images en production, ni l'ouverture réseau.

## Cache v2 sur K2 réel

Nouvelle base SQLite, cas `export`, modèle `ifm/k2-horizon:0.9b` (`097d79b7…20ddf`), aucun juge, une répétition et un worker. Les deux côtés sont identiques sauf dans le passage seed 42. Aucune erreur, deux générations au total (le reste est relu), aucun coût d'API payante.

| Passe | Graine référence / candidate | Hits / misses | Verdict | Temps mural |
|---|---:|---:|---|---:|
| Froide, modèle initialement non chargé | 7 / 7 | 1 / 1 | PASS | 15,46 s |
| Chaude | 7 / 7 | 2 / 0 | PASS | 1,04 s |
| Première passe avec une autre graine | 7 / 42 | 1 / 1 | BLOCK | 2,45 s |
| Rejeu à graine inchangée | 7 / 42 | 2 / 0 | BLOCK | 1,12 s |

Les sorties et décisions sont identiques entre chaque passe et son rejeu chaud. La réponse seed 42 ne respecte pas le contrôle `CSV UTF-8` ; le BLOCK n'est donc pas un défaut d'infrastructure. Le gain de la passe froide inclut le chargement du modèle ; ne pas l'attribuer au seul cache. Ce cas isolé démontre une différence possible entre graines, pas un taux de flakiness ni un effet moyen. Les résultats froid/chaud sur dix cas figurent dans [le contre-audit précédent](README.md).

## Banc de mutations K2 réel : 2 régressions détectées sur 3

Créneau exclusif `gt-evals-cloture`, début 12:01 (Paris), `/api/ps` vide avant essai. [Manifeste SHA-256 LF des fixtures figées](cloture-bruts/manifest.json), [inventaire](cloture-bruts/ollama-tags.json), [sorties de cache](cloture-bruts/cache-v2.json) et [rapport du banc](cloture-bruts/mutations-k2.json). Aucune cible ni fixture modifiée ; 10 cas `support-rag`, `k2-v1-09b`, seed 7, deux répétitions par cas, un worker, `no_cache=True`, pas de juge ni Ragas durant le banc ; ces derniers sont mesurés dans le [contre-audit](README.md). Le profil et les contrôles déterministes de la référence et des mutations restent identiques hors application de chaque mutation.

| Mutation | Label figé | Verdict | Cas régressés |
|---|---|---|---|
| `contexte-ignore` | régression | BLOCK | `export`, `archive`, `corbeille`, `palette`, `raccourci`, `journal` |
| `top-k-reduit` | régression | PASS | aucun |
| `reponse-sans-source` | régression | BLOCK | `palette`, `hors-ligne`, `xlsx` |
| `espace-final` | neutre | PASS | aucun |

VP/FP/FN/VN = **2/0/1/1**, précision 100 %, rappel 66,7 % (BLOCK seul ou BLOCK+WARN), aucune comparaison incomplète. **206,80 s** au total (100 générations planifiées hors retry), moyenne **40,55 s** par mutation, taille chargée **1 402 732 542 octets** déclarée par Ollama. Pas de relevé des jetons, de l'énergie ou des retries. Le PASS de `top-k-reduit` compte comme faux négatif face à l'étiquette du banc ; il ne prouve pas qu'une dégradation a effectivement eu lieu sur ce modèle. Ni les deux répétitions agrégées par le banc, ni un seul pack et trois régressions, ne permettent d'estimer la flakiness réelle ou le rappel général. Aucun seuil n'a été changé pour récupérer ce cas.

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
