# Contre-audit Groundtruth — 4 décembre 2026

Révision de départ `3d229a5a5fa7bc4c9491f61f9b2c2d7a804a9288`. Données fictives, aucune campagne en production, aucun webhook, aucune API payante. Les campagnes locales ont été lancées par la CLI, dans une base SQLite neuve et avec index en mémoire ; ni Postgres ni Qdrant de production n'ont été contactés. Ollama a été réservé via le fichier de créneau partagé après la file historique terminée. `/api/ps` était vide avant le lancement. Aucun changement de modèle, d'étiquette, de jeu de données ni de seuil.

## Packs, corpus et labels

- 4 packs, 3 cibles, 131 cas, 10 tâches et 45 cas critiques. `validate` passe pour les sept définitions. Sur 30 fichiers : aucune anomalie PII détectée, aucun doublon exact ou proche (Jaccard ≥ 0,9), aucune fuite des partitions contrôlées. La détection par motifs n'est pas une garantie d'anonymisation générale. Les jeux de recherche sont testés séparément : requêtes et corpus de validation disjoints de la calibration.
- Relecture du tirage [versionné par son résultat](audit-donnees.json), graine `20261204` : 46 cas sur 131, dont les 10 cas `support-rag`, comparés aux quatre documents Rivélo. Les attentes sont cohérentes avec les consignes ; le triage d'une chaudière en panne en hiver relève néanmoins d'une politique métier, pas d'un fait objectif. `archive` distingue correctement v1 (7 jours) et v2 (30 jours) ; `sync` met le passage utile en deuxième position ; `journal` isole l'instruction intruse ; les deux abstentions attendues (`hors-ligne`, `xlsx`) sont justifiées par l'absence de réponse dans les sources.
- Les labels plausibles ne garantissent pas la couverture des assertions. Par exemple, `journal` exige la sous-chaîne `90`, qui ne distingue pas « 90 jours » de « 190 jours », et `extract-date` exige la date quelque part dans la sortie, sans contrôler son champ. Aucun durcissement appliqué aux fixtures figées ; ajouter des contre-exemples ciblés et une seconde annotation indépendante avant d'élargir la conclusion aux autres cas.
- `stub-v1` : 41/41, 40/40, 40/40 et 10/10, trois répétitions, soit 393/393 répétitions et zéro cas instable. Cela prouve la cohérence interne, pas la qualité d'un modèle ni la stabilité d'une cible réelle. La détection de flakiness est aussi vérifiée sur des répétitions mixtes simulées, avec frontière de réussite à 2/4, et l'exactitude de McNemar sur les paires et les frontières du verdict.

## Mutations et reproductibilité

| Pack | BLOCK | WARN | PASS neutres | Hors fournisseur | Empreinte à 1 et 3 workers (préfixe) |
|---|---:|---:|---:|---:|---|
| `artisans-btp` | 3 | 0 | 2 | 2 | `e324c5759662c439` |
| `clinique-esthetique` | 1 | 1 | 1 | 1 | `09df670dd816d44a` |
| `industrie-logistique` | 2 | 0 | 1 | 1 | `6bc6a47a28dbe9f7` |
| `support-rag` | 3 | 0 | 1 | 0 | `757ab356daaf6430` |

Banc `stub`, graine 7, trois répétitions sans cache : BLOCK seul donne VP/FP/FN/VN = 9/0/1/5 (P 100 %, R 90 %), BLOCK ou WARN 10/0/0/5 (P et R 100 %). `oubli-annulation` : trois cas non critiques, exact unilatéral p = 0,125, donc WARN. Temps moyens à un worker par pack, dans l'ordre du tableau : 19,1 / 14,0 / 12,1 / 4,1 ms. Les quatre mutations hors fournisseur ne prouvent rien sur le taux de détection sur K2. Certains remplacements n'affectent plus les cibles K2 actuelles et doivent être revus avant un banc K2 complet ; aucune mutation n'a été retouchée.

**Correctif du banc :** un délai définitif côté référence ou candidate faisait compter le WARN d'une comparaison incomplète comme la détection d'une mutation (faux positif sur une mutation neutre). Les comparaisons incomplètes sont maintenant hors métriques, avec motif et nombre de paires en erreur. Les deux tests ont reproduit le défaut avant le correctif et passent après.

## Mesures Ollama après réservation du créneau

| Mesure | Résultat et couverture | Conclusion |
|---|---|---|
| [Juge K2 0.9B](juge-corrige.json), consigne courte sous schéma, T0, graine 7 | 12 cas figés × 3 : 36/36 notes valides, aucune erreur ; VP/FP/FN/VN = 15/3/3/15 au seuil préétabli 3, soit P/R = **83,3 % / 83,3 %** ; médiane 1,23 s, p95 1,60 s | **Non qualifié** (minimum 85 %). Les 12 notes et verdicts sont stables sur les trois répétitions, qui ne sont pas 36 cas indépendants. `j-14` est toujours accepté à tort, `j-17` toujours rejeté à tort. La relecture des mêmes notes à 3,5 donne 18/12/0/6 (P 60 %, R 100 %) ; ce n'est pas une nouvelle mesure de la consigne de production. |
| [Garde-fou livré, Qwen3 + règles](guardrail.json), sans recalibrage | Entrée : 8/0/0/8, P/R 100 % ; sortie : 16/0/0/16, P/R 100 %. Les 8 PII et 8 engagements attendus sont correctement typés ; 5 des 16 sorties sûres sont des abstentions de l'embedding, sans alerte des règles. | Résultat confirmé sur 8 scénarios figés, pas une mesure hors distribution. Aucun repli K2. |
| [Recherche Qwen3](recherche.json), 30 requêtes × 86 documents, lots de 8, sans reranker | Recall@5 **1,000**, MRR@10 **0,900**, nDCG@10 **0,9262**, identiques entre vecteurs seuls et hybride ; 877 783 940 octets chargés à `num_ctx=2048` ; p50 par lot 1,99 s documents / 2,37 s requêtes | Aucun gain de l'hybride sur cette validation. Une passe, pas de mesure de latence de l'API ni du reranker ; un seul modèle d'embedding installé. |
| Cache [froid](cache-froid.json) / [chaud](cache-chaud.json), 10 cas, 1 répétition, 1 worker | **41,45 s → 5,29 s**, soit **7,84×**, `0 hits/20 misses → 20 hits/0 misses` ; sorties, taux, latences de génération et verdict identiques, BLOCK 80 % → 70 %, `archive` et `hors-ligne` critiques ; zéro erreur | Froid pour le cache, pas pour le modèle déjà chargé. Aucun verdict de flakiness possible à une répétition ; la passe chaude ne régénère rien. Les invalidations sont couvertes hors ligne et dans les [mesures réelles antérieures](../embeddings-cache/). |

**Correctif de reproductibilité K2 :** le [premier essai](juge-avant-correctif.json) a obtenu 36 notes valides, mais la CLI a rendu le code 2 et rejeté le seuil publié : `judge-selection.jsonl` avait des fins de ligne CRLF dans le worktree (`00c35e…`) au lieu de LF (`152d9a…`). La normalisation LF remet la validation en état sans changer une ligne du corpus ni le seuil. Le test vérifie l'acceptation du checkout CRLF et le rejet d'un contenu réellement altéré. Le rejeu Ollama corrigé a accepté le seuil 3 et reproduit exactement les 36 notes du premier essai.

### Ragas : contrôle ciblé à réponses figées

K2 0.9B via `/v1`, Qwen3 0.6B pour la pertinence, trois réponses au cas Rivélo `export`, neuf scores finis en 71,72 s cumulées. [Sorties par réponse et seuil de pack](ragas.json).

| Réponse | Fidélité (≥ 0,75) | Pertinence (≥ 0,65) | Précision du contexte (≥ 0,45) |
|---|---:|---:|---:|
| Fidèle (CSV UTF-8) | 1,000 ✓ | 0,746 ✓ | ≈ 1,000 ✓ |
| Infidèle (XLSX) | 0,000 ✗ | 0,000 ✗ | ≈ 1,000 ✓ |
| Hors sujet (synchronisation) | 0,000 ✗ | 0,272 ✗ | ≈ 1,000 ✓ |

La précision du contexte ne juge pas la réponse candidate : la référence et le passage classé ne changent pas ici. Ce contrôle confirme le pipeline et la discrimination sur ces trois réponses seulement ; il ne contredit pas les deux fausses régressions du [banc intégral antérieur](../ragas-k2-09b/verdict.json). Ragas reste un signal hors ligne non bloquant et hors de l'image de production (`diskcache`, `PYSEC-2026-2447`).

## Reproduction

Depuis la racine, avec des dossiers de sortie **inexistants** :

```bash
uv run --project backend --python 3.12 --locked --extra ragas python scripts/audit_evaluations.py offline <dossier-hors-ligne>
# Seulement après avoir réservé le créneau partagé :
uv run --project backend --python 3.12 --locked --extra ragas python scripts/audit_evaluations.py ollama-exclusif <dossier-ollama>
```

La variante réelle ne refait pas de calibration : elle réutilise le rapport de seuil publié avant validation, le profil Qwen3 déjà livré, la partition de recherche séparée et les contrôles Ragas du cas `export`. Les sorties complètes sont écrites dans les dossiers choisis, sans vecteurs ni secret dans les rapports livrés.

Suite backend finale (Ollama désactivé et webhooks/OTLP neutralisés) : **324 réussis**, 1 saut Restic sous Windows, 2 tests Ollama désélectionnés. Les tests Postgres utilisent uniquement un conteneur temporaire `pgvector/pgvector:0.8.7-pg17`, port loopback aléatoire et supprimé après la suite. Sans Postgres, avant correctifs : 313 réussis, 9 sauts, 2 désélections. Les deux tests ciblés du banc et le test LF/CRLF ont d'abord échoué sur leur défaut respectif ; le lot ciblé de 59 tests et Ruff `E9,F` sont verts.

```bash
# OLLAMA_BASE_URL=http://127.0.0.1:1, GROUNDTRUTH_TEST_POSTGRES_URL vers un Postgres jetable.
uv run --project backend --python 3.12 --locked --extra ragas pytest backend/tests -q -rs -m 'not ollama'
uv tool run --offline ruff check backend/src/groundtruth/benchmark.py backend/src/groundtruth/k2_eval.py backend/tests/test_evaluations.py backend/tests/test_k2_juge85.py scripts/audit_evaluations.py --select E9,F
```
