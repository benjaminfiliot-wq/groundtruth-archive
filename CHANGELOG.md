# Changelog

Les changements notables de Groundtruth sont regroupés par jalon, du plus récent au plus ancien, selon [Keep a Changelog 1.1.0](https://keepachangelog.com/fr/1.1.0/). Les dates sont celles de Paris. Les jalons du 3 au 6 décembre 2026 ne sont pas des versions publiées : aucun tag de version n’est présent dans l’historique consulté.

## [Non publié]

### Ajouté

- La page projet est refondue sur le modèle des outils de régression open source (Tracely, eval-harness, reg-suit) : vidéo de 2:24 sous l’accroche (`docs/media/`, voix FR, sous-titres FR et EN), comparatif sourcé, boucle en cinq étapes illustrée, résultats avant/après avec rappel, précision, faux positifs, erreurs critiques et temps de détection, guide « Write your first pack », variables d’environnement, version française `README.fr.md`. Huit ADR dans `docs/decisions/` et une trace d’exemple fictive au schéma OpenTelemetry réel dans `docs/examples/`. [#60]
- Démarrage en une commande : `docker compose --profile demo up -d --build --wait` lance l’API et le tableau de bord déjà peuplés (campagnes PASS, WARN et BLOCK, revue, banc) sans GPU, sans Ollama ni secret. Vérifié sur un clone neuf (prêt en 59 s, HTTP 200, trois campagnes) et par le job CI « Démo Compose (HTTP et graine) ». [#60]
- La démo en ligne devient un playground en quatre étapes : on choisit un changement parmi six scénarios réels enregistrés, on peut forcer l’échec de cas, et le verdict est recalculé dans le navigateur par un portage exact du moteur (McNemar et criticité) vérifié par 51 tests de parité avec `engine.compare`. Avant/après, diff par cas, analyse de l’agent, trace, alerte n8n et commentaire de PR fictifs, rapport Markdown, onglet « Banc du détecteur » sur les vraies mesures. [#61]
- L’instance Kuma existante surveille six routes Groundtruth. La recette a observé la séquence UP → DOWN → UP sur un moniteur jetable, puis l’a retiré.
- Le veilleur local compare les cibles lorsque leur consigne ou leur digest Ollama change. Il est planifié toutes les cinq minutes sur les deux cibles K2 du pack support. En recette isolée, un changement de consigne a lancé une campagne PASS sur dix paires ; en preuve réelle planifiée, un changement de consigne sur une cible K2 0.9B jetable de `support-rag` a déclenché la campagne `bf2814a8…` (PASS sur dix paires, rapport HTTP 200, 25 observations Langfuse dont 20 K2 et 5 Qwen3), avec reprise des verrous orphelins et échéance globale. [PR #59](https://github.com/benjaminfiliot-wq/groundtruth/pull/59)

### Modifié

- Licence Apache-2.0 (`LICENSE`, `NOTICE`). Les références matérielles de la machine de test sont retirées des documents ; seule reste la mention « testé sur un mini-PC ASUS, CPU seul ». [#60]
- La démo publique sert le build de `c169b7c` promu le 6 décembre (`dpl_Eebxs9mgwYZpYTdxiacjP32D46wB`). La recette de livraison relève zéro violation axe sur treize pages et trois refus HTTP 405. Une contre-vérification en lecture seule couvre 19 pages et 26 liens à 1440 et 390 px, sans violation axe signalée. [Démo publique](https://groundtruth-demo-asus.vercel.app/demo)
- La pile locale exporte vers Langfuse. La campagne K2 `53f8bc8e…` et les appels associés depuis 16 h 38 ont produit 32 observations (23 K2 et 9 Qwen3). Restic utilise le DNS du projet. L’instantané `21404c7a` créé par la tâche quotidienne à 02 h 30 a restauré sept campagnes dans une base isolée. [Procédure d’exploitation](docs/EXPLOITATION.md#reprise-et-export-langfuse)

## 2026-12-06 — Audit final et reprise locale

### Corrigé

- Les tableaux à défilement horizontal de la page K2 et des quatre fiches de pack deviennent atteignables au clavier et portent un nom accessible. La vérification locale a précédé la publication du build décrite dans [Non publié](#non-publié). [#56] · [Recette Chromium et axe](docs/demo-vercel/recette-finale.md#rejeu-public-du-6-décembre)
- Les services Docker persistants de production et de Langfuse déclarent `restart: unless-stopped`. Le lanceur de l’API attend PostgreSQL même si Docker les démarre dans le désordre. Restic reste un job ponctuel ; il attend PostgreSQL et utilise un alias dédié au réseau du projet. En isolation, le frontend, l’API et Grafana ont répondu HTTP 200 après relance et un instantané Restic a été restauré et contrôlé. [#57]

### Ajouté

- Une surcharge Compose permet au collecteur de production de conserver son journal de débogage et d’exporter les mêmes traces vers Langfuse. La recette isolée vérifie la livraison OTLP avec un récepteur de test, pas l’arrivée des traces dans Langfuse depuis la pile active. Les correctifs de reprise et de sauvegarde n’ont pas été appliqués à cette pile durant la recette. [#57] · [Guide de reprise](docs/EXPLOITATION.md#reprise-et-export-langfuse)

### Modifié

- L’audit sur la base `835472c` consigne 321 tests backend réussis hors Ollama et PostgreSQL, 8 tests PostgreSQL réussis sur une instance jetable et 111 tests Vitest réussis. TypeScript, lint, build et atelier jury sont vérifiés. Le Vercel alors en ligne passe le parcours public ciblé : six contenus vérifiés et trois routes d’écriture renvoyant HTTP 405 ; c’est le parcours élargi qui a révélé les cinq tableaux à corriger. [#56] · [État de l’architecture](docs/ARCHITECTURE.md#14-état)
- Après remise en route manuelle de la pile, une nouvelle campagne K2 de production sur `support-rag` rend BLOCK : 80 % → 70 % sur dix paires, avec deux régressions critiques (`archive` et `hors-ligne`). Rapport, alerte n8n et rejeu idempotent sont constatés. Cette campagne n’est pas le replay Vercel ; à ce relevé, elle n’apparaît pas dans Langfuse et le job de sauvegarde de la pile active échoue à résoudre PostgreSQL. [#56] · [État de l’architecture](docs/ARCHITECTURE.md#14-état)

## 2026-12-05 — Démo jury, intégration et contrôles bloquants

### Ajouté

- La démo publique Next.js présente en lecture seule deux campagnes enregistrées le 4 décembre : le BLOCK réel de `support-rag` sous K2 Horizon 0.9B et le PASS d’`artisans-btp` sous `stub`. Le parcours guidé donne accès aux réponses comparées, au rapport et à treize briques d’architecture. Le build corrigé a été promu sur Vercel ; la démo rejoue des résultats, sans relancer K2 ni autoriser les écritures. [#52] [#55] · [Recette de livraison](docs/demo-vercel/livraison-lecture-seule.md)
- Un atelier jury distinct, sur la boucle locale avec SQLite jetable, lance une nouvelle comparaison `stub` sur `support-rag`. La recette obtient un PASS sur dix paires et télécharge le rapport, sans Ollama. Le replay du BLOCK K2 reste un parcours séparé. [#55] · [Atelier local](docs/demo-vercel/atelier-local.md)

### Modifié

- Les nouvelles comparaisons avec au moins une cible réelle placent tout cas soumis à un contrôle `judge` dans la file de revue, même sur PASS. Une décision humaine motivée est nécessaire pour sortir le cas de la file sans réécrire le verdict. Aucun seuil ne change et les anciennes campagnes ne sont pas migrées. [#53] [#55] · [Clôture des évaluations](docs/benchmarks/evaluations-finales/CLOTURE.md)
- Le cache v2 sépare les sorties selon la graine, le serveur effectif et le digest Ollama ; sans digest, le cache est contourné. Dans une instance API unique, un verrou commun sérialise les campagnes réelles, les bancs réels et les propositions. Le banc ignore les comparaisons incomplètes ; sur le petit essai réel K2 de `support-rag`, il détecte deux régressions étiquetées sur trois, sans faux positif sur l’unique mutation neutre. [#53] · [Cache, concurrence et banc K2](docs/benchmarks/evaluations-finales/CLOTURE.md)
- La CI échoue sur les codes d’erreur pytest, les suites obligatoires sans tests et les sauts inattendus. La porte de régression compare des cibles `stub` et échoue aussi sur une exécution incomplète. Les recettes isolées de la démo et de n8n sont ajoutées à la CI ; cela ne prouve pas une règle GitHub imposant ces contrôles avant fusion. [#54] [#55] · [Contrat CI](docs/ARCHITECTURE.md#8-infra-infra)

### Corrigé

- La PR #55 (`12b6663`) intègre le raccordement n8n à l’API locale et le réglage du webhook du chantier #51. La bascule du 5 décembre consigne un BLOCK K2 avec rapport, revue, alerte unique et rejeu idempotent. Une recette `stub` ultérieure vérifie les écritures authentifiées de `GT — API` avec Header Auth : campagne, avis et même identifiant au rejeu. [#51] [#55] · [Recette de production n8n](infra/n8n/PRODUCTION.md)

### Sécurité

- L’export public est limité à une liste de champs et d’artefacts ; il ne collecte pas les notes humaines, les propositions ni les résultats du banc. La recette contrôle les empreintes des contenus et le refus des écritures. Un motif téléphonique non vérifié est masqué dans la preuve et à la régénération ; la détection par motifs ne remplace pas la relecture. [#52] [#55] · [Périmètre de l’export](docs/demo-vercel/livraison-lecture-seule.md)

## 2026-12-04 — Durcissement de la pile locale et mesures réelles

### Ajouté

- Les neuf workflows n8n, la démonstration du suivi Prometheus/Grafana et le parcours de publication sans GPU complètent la pile. L’Assistant n8n s’appuie sur des routes vérifiées pour l’état K2 et les revues ; son compte rendu consigne sept bonnes réponses sur sept. [#13] [#21] [#22] [#33] [#45]
- Les trois packs métier sont enrichis ; avec `support-rag`, l’audit couvre 131 cas fictifs sans donnée personnelle, doublon ni fuite détectés. Packs et cibles ont un schéma versionné ; une définition invalide donne HTTP 422 via l’API et le code 2 en CLI. Le banc de mutations devient reproductible (graine et empreinte), ignore les mutations inapplicables et couvre les frontières de McNemar. [#17] [#30] [#31] · [Audit des données](docs/AUDIT-DONNEES.md)
- Le concepteur de tests utilise réellement K2 pour proposer des cas à partir du pack ; ses propositions restent à relire. Langfuse est initialisé sans compte utilisateur et reçoit des traces K2 depuis une API d’essai, pas depuis la pile de production. Grafana peut être ouvert en lecture seule sans compte (option désactivée par défaut) et l’amont Uptime Kuma de Caddy devient configurable. [#41] [#43] [#49] [#50]

### Modifié

- La répétition K2 0.9B est préparée puis jouée depuis Chromium. Le premier essai expire sans verdict ni rapport ; une répétition ultérieure avec le moteur résilient termine en WARN incomplet (19 paires comparées sur 41), avec rapport et alerte n8n. La revue de production et l’audit consignent séparément les contrôles réussis et les preuves manquantes. [#19] [#24] [#25] [#34] [#47] · [Répétition réelle](docs/BENCHMARKS.md#répétition-réelle-de-la-démo)
- Qwen3-Embedding 0.6B remplace `bge-m3` par défaut. Le réglage à 2 048 jetons ramène la mémoire mesurée à 0,88 Go ; sur le jeu de validation, la recherche hybride réglée ne surpasse pas les vecteurs seuls. Le cache Warmstart est mesuré avec K2 sur `support-rag` : 80,6 s à froid, 3,5 s à chaud, avec les mêmes résultats. [#20] [#36] [#42] · [Mesures](docs/BENCHMARKS.md)
- Le garde-fou et le pré-juge par embeddings sont ajoutés. Le profil de garde-fou règles + Qwen3 livré obtient 100 % de précision et de rappel sur son jeu fictif (16 entrées et 32 sorties) ; ce résultat ne vaut pas hors jeu. Le juge K2 à température 0 reste non qualifié : 83,3 % de précision et de rappel au seuil diagnostique de 3, sous le minimum de 85 %. Au seuil de campagne de 3,5, le recalcul donne 54,5 % de précision et 100 % de rappel. [#23] [#28] [#37] [#38] [#40] [#44] [#48] · [Mesures](docs/BENCHMARKS.md)

### Corrigé

- Le moteur réessaie une fois un appel modèle en échec, poursuit les autres répétitions et exclut les paires non comparables des statistiques. Une campagne entièrement en erreur rend BLOCK au lieu de WARN. Le backend est vérifié sur PostgreSQL réel pour la migration et la reprise ; l’audit corrige le test de recherche hybride et ajoute les tests PostgreSQL en CI. [#25] [#26] [#39] [#47]
- La pile locale est vérifiée derrière Caddy en HTTPS, avec restauration Restic sur un environnement jetable. Le frontend de production gère les échecs d’amont et retrouve ses écritures sur l’API protégée via un relais Next : le jeton reste côté serveur et les origines étrangères sont refusées. [#27] [#29] [#35]

### Sécurité

- Ragas est isolé du socle de production en raison de l’avis `PYSEC-2026-2447` sur `diskcache`. La mesure locale avec le juge K2 montre un pipeline fonctionnel mais deux faux positifs parmi quatre BLOCK : c’est un signal hors ligne, pas un critère bloquant. [#32] [#46] · [Mesures](docs/BENCHMARKS.md)

## 2026-12-03 — Socle Groundtruth et choix de K2 0.9B

### Ajouté

- Le moteur compare référence et candidate sur des packs fictifs, produit PASS, WARN ou BLOCK et expose les résultats via le CLI et l’API FastAPI. Le tableau de bord Next.js affiche campagnes, packs, revue humaine et banc du détecteur. Docker Compose, Terraform local, le module OCI optionnel et la CI fournissent un parcours reproductible avec `stub`, sans Ollama. [#1] [#2] [#3]
- Les agents LangGraph, le cache Warmstart et la base vectorielle s’ajoutent au backend. Le suivi expose des traces OpenTelemetry, `/metrics` et un tableau Grafana. Le premier workflow n8n de journalisation des alertes est publié et testé (commits `863b9c4` et `6ba29fe`). [#4] [#5]
- Le pack `support-rag` et les contrôles Ragas rejoignent le projet, avec PostgreSQL/pgvector en option, recherche hybride et reclassement. L’interface compare les sorties côte à côte et expose analyses, cache, propositions et recherche. Les profils d’infrastructure ajoutent PostgreSQL, Qdrant, Langfuse, Caddy/Uptime Kuma et Restic. [#6] [#7] [#8] [#9]
- K2 reçoit des profils et budgets par rôle, un banc de calibration et une page d’état. L’API d’orchestration ajoute file persistante, reprise et idempotence ; le tableau de bord suit cette file. Chromium couvre le parcours de démo de bout en bout avec `stub`. [#10] [#11] [#12] [#16] [#18]

### Modifié

- K2 Horizon 0.9B devient la seule variante active ; la démo compare deux prompts sur ce même modèle. La comparaison historique distincte de 3.7B q4 vers 0.9B donne deux BLOCK (`artisans-btp`, `industrie-logistique`) et un WARN (`clinique-esthetique`). Une mesure de génération séparée sur le mini-PC sans GPU dédié relève 25,5 jetons/s pour le 0.9B ; ce n’est pas le débit de la campagne. [#14] [#15] · [Conditions et verdicts](docs/BENCHMARKS.md#campagne-réelle-k2-q4-contre-09b-0312)

---

Périmètre vérifié : statuts et URL des PR #1 à #57 sur GitHub, historique de `main` jusqu’à `c169b7c` et comptes rendus versionnés. Les tests, déploiements et mesures cités sont ceux des recettes historiques ; aucun service n’a été relancé pour rédiger ce document.

[#1]: https://github.com/benjaminfiliot-wq/groundtruth/pull/1
[#2]: https://github.com/benjaminfiliot-wq/groundtruth/pull/2
[#3]: https://github.com/benjaminfiliot-wq/groundtruth/pull/3
[#4]: https://github.com/benjaminfiliot-wq/groundtruth/pull/4
[#5]: https://github.com/benjaminfiliot-wq/groundtruth/pull/5
[#6]: https://github.com/benjaminfiliot-wq/groundtruth/pull/6
[#7]: https://github.com/benjaminfiliot-wq/groundtruth/pull/7
[#8]: https://github.com/benjaminfiliot-wq/groundtruth/pull/8
[#9]: https://github.com/benjaminfiliot-wq/groundtruth/pull/9
[#10]: https://github.com/benjaminfiliot-wq/groundtruth/pull/10
[#11]: https://github.com/benjaminfiliot-wq/groundtruth/pull/11
[#12]: https://github.com/benjaminfiliot-wq/groundtruth/pull/12
[#13]: https://github.com/benjaminfiliot-wq/groundtruth/pull/13
[#14]: https://github.com/benjaminfiliot-wq/groundtruth/pull/14
[#15]: https://github.com/benjaminfiliot-wq/groundtruth/pull/15
[#16]: https://github.com/benjaminfiliot-wq/groundtruth/pull/16
[#17]: https://github.com/benjaminfiliot-wq/groundtruth/pull/17
[#18]: https://github.com/benjaminfiliot-wq/groundtruth/pull/18
[#19]: https://github.com/benjaminfiliot-wq/groundtruth/pull/19
[#20]: https://github.com/benjaminfiliot-wq/groundtruth/pull/20
[#21]: https://github.com/benjaminfiliot-wq/groundtruth/pull/21
[#22]: https://github.com/benjaminfiliot-wq/groundtruth/pull/22
[#23]: https://github.com/benjaminfiliot-wq/groundtruth/pull/23
[#24]: https://github.com/benjaminfiliot-wq/groundtruth/pull/24
[#25]: https://github.com/benjaminfiliot-wq/groundtruth/pull/25
[#26]: https://github.com/benjaminfiliot-wq/groundtruth/pull/26
[#27]: https://github.com/benjaminfiliot-wq/groundtruth/pull/27
[#28]: https://github.com/benjaminfiliot-wq/groundtruth/pull/28
[#29]: https://github.com/benjaminfiliot-wq/groundtruth/pull/29
[#30]: https://github.com/benjaminfiliot-wq/groundtruth/pull/30
[#31]: https://github.com/benjaminfiliot-wq/groundtruth/pull/31
[#32]: https://github.com/benjaminfiliot-wq/groundtruth/pull/32
[#33]: https://github.com/benjaminfiliot-wq/groundtruth/pull/33
[#34]: https://github.com/benjaminfiliot-wq/groundtruth/pull/34
[#35]: https://github.com/benjaminfiliot-wq/groundtruth/pull/35
[#36]: https://github.com/benjaminfiliot-wq/groundtruth/pull/36
[#37]: https://github.com/benjaminfiliot-wq/groundtruth/pull/37
[#38]: https://github.com/benjaminfiliot-wq/groundtruth/pull/38
[#39]: https://github.com/benjaminfiliot-wq/groundtruth/pull/39
[#40]: https://github.com/benjaminfiliot-wq/groundtruth/pull/40
[#41]: https://github.com/benjaminfiliot-wq/groundtruth/pull/41
[#42]: https://github.com/benjaminfiliot-wq/groundtruth/pull/42
[#43]: https://github.com/benjaminfiliot-wq/groundtruth/pull/43
[#44]: https://github.com/benjaminfiliot-wq/groundtruth/pull/44
[#45]: https://github.com/benjaminfiliot-wq/groundtruth/pull/45
[#46]: https://github.com/benjaminfiliot-wq/groundtruth/pull/46
[#47]: https://github.com/benjaminfiliot-wq/groundtruth/pull/47
[#48]: https://github.com/benjaminfiliot-wq/groundtruth/pull/48
[#49]: https://github.com/benjaminfiliot-wq/groundtruth/pull/49
[#50]: https://github.com/benjaminfiliot-wq/groundtruth/pull/50
[#51]: https://github.com/benjaminfiliot-wq/groundtruth/pull/51
[#52]: https://github.com/benjaminfiliot-wq/groundtruth/pull/52
[#53]: https://github.com/benjaminfiliot-wq/groundtruth/pull/53
[#54]: https://github.com/benjaminfiliot-wq/groundtruth/pull/54
[#55]: https://github.com/benjaminfiliot-wq/groundtruth/pull/55
[#56]: https://github.com/benjaminfiliot-wq/groundtruth/pull/56
[#60]: https://github.com/benjaminfiliot-wq/groundtruth/pull/60
[#61]: https://github.com/benjaminfiliot-wq/groundtruth/pull/61
[#57]: https://github.com/benjaminfiliot-wq/groundtruth/pull/57
