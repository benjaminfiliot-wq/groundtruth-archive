# Préparation de la publication

Audit du 3 décembre 2026 depuis `5206a06`, alors tête d’`origin/main`. Dépôt GitHub vérifié privé. La décision de publication et le choix de la licence du projet reviennent à Benjamin.

## Historique Git

Gitleaks et TruffleHog étaient absents du PATH. Le balayage local par expressions régulières a porté sur tous les blobs et les métadonnées des commits accessibles dans le miroir distant (108 commits, branches, tags et 19 têtes de PR), les refs et reflogs locaux (150 commits), ainsi que les 28 têtes de commits inaccessibles listées par `git fsck` sans les reflogs. Les périmètres se recoupent. Les objets identiques ont été lus une fois avec `git cat-file --batch` après énumération avec `git rev-list --objects`.

Motifs recherchés : jetons GitHub, OpenAI, Slack, AWS, Google, JWT, clés privées PEM, affectations de mots de passe et secrets, identifiants dans les URL, e-mails, chemins de profil Windows et chemins personnels de conception. Les fichiers d’environnement, les formats d’archives et les captures ont aussi été recherchés par nom. Aucune clé privée ni valeur correspondant aux signatures de jetons recherchées n’a été repérée. Ce contrôle par motifs laisse subsister un risque pour les formats inconnus ou les valeurs sans préfixe. Relancer un scanner spécialisé sur les refs publiques prévues juste avant la décision.

| Trouvaille | Emplacement | Correction ou décision |
| --- | --- | --- |
| Chemin absolu du dossier de conception sur le poste | `docs/ARCHITECTURE.md:7`, dont le blob historique `f477734c` | Remplacé par une description du contexte. Le chemin reste dans les anciens objets Git. |
| Adresses personnelles et professionnelles dans les métadonnées | Identités et trailers de commits, par exemple `6a522b7a` (domaine gmail.com) et `d2865715` (domaine anthropic.com). Adresse générique github.com et identités GitHub sous users.noreply.github.com également présentes. | Examiner les identités à publier avec leurs auteurs. Utiliser une adresse GitHub de non-réponse pour les futurs commits. En cas d’accord pour retirer les anciennes valeurs, traiter séparément les champs auteur/committer et les messages. |
| Adresses de test | `backend/tests/test_interfaces.py`, `backend/src/groundtruth/data/k2/guardrail.jsonl` et anciennes versions des trois `cases/evaluations.yaml` | Domaines réservés `.invalid`. Conserver ces cas pour les tests de détection. |
| Mots de passe conventionnels de bootstrap | `infra/.env.example`, `infra/docker-compose.yml`, `infra/terraform/local/variables.tf` (Grafana, Postgres, Postgres Langfuse, ClickHouse, MinIO, Redis) | Valeurs d’essai documentées. Les remplacer dans la configuration locale avant tout déploiement partagé. Si elles ont été utilisées sur une instance accessible, les renouveler sur cette instance. |
| URL Postgres avec identifiants de démonstration | `.github/workflows/ci.yml`, `infra/.env.example`, `infra/README.md`, `infra/backup/restauration.md` et `infra/terraform/local/README.md`. Les variantes Compose et Terraform interpolent les variables. | Conserver les exemples isolés. Injecter une URL avec des identifiants propres à chaque environnement hors du dépôt. |
| Clés Langfuse de CI, préfixes et exemples de génération | `.github/workflows/ci.yml`, `infra/langfuse/README.md`, `infra/langfuse/generer-secrets.sh`, `infra/.env.example` | Valeurs de test ou gabarits. Générer les vraies valeurs dans le fichier local ignoré. |
| Autres correspondances de configuration | Références Restic dans `infra/README.md` et `infra/terraform/local/README.md`, chemin de clé OCI dans `infra/terraform/oci/terraform.tfvars.example`, paramètres locaux et compteurs de tokens dans le code et les tests | Aucun contenu de clé dans le chemin OCI. Variables d’exemple, identifiants locaux ou compteurs. Conserver les références. |

### Réécriture éventuelle après accord

Sur un clone miroir **jetable** et avec `git-filter-repo`, préparer hors du dépôt trois fichiers. `identites.mailmap` associe les adresses à masquer à des adresses approuvées. `textes.txt` associe par règles `literal:ancien==>nouveau` les chemins privés à du texte neutre. `messages.txt` applique le même format aux adresses présentes dans les trailers et messages. La commande proposée suppose que ces fichiers sont dans le dossier parent du miroir.

```powershell
git filter-repo --sensitive-data-removal --mailmap ../identites.mailmap --replace-text ../textes.txt --replace-message ../messages.txt
```

Auditer à nouveau le miroir et convenir du remplacement des refs avec les contributeurs. Les refs de PR en lecture seule et les caches GitHub peuvent nécessiter une intervention de GitHub. Les SHA changent et les anciennes signatures cessent de correspondre. L’historique a été conservé pendant cette intervention.

## Données et preuves

- Relecture des packs métier, du corpus Rivélo, des fixtures backend, des jeux de calibration et des données de démonstration frontend. Les exemples décrivent des scénarios inventés et utilisent `.invalid` pour les adresses de test. Aucun contact client ni adresse postale réelle repéré dans ces fichiers. Les prénoms de clinique sont explicitement fictifs.
- [BENCHMARKS.md](BENCHMARKS.md) contient des mesures réelles sur des cas fictifs. Il publie des agrégats et des identifiants de cas. Les JSON bruts référencés sous `reports/k2/q4-vs-09b/` ne figurent pas dans les refs examinées. Si ces artefacts externes sont ajoutés au dossier de candidature, relire les sorties avant de les inclure.
- Aucune capture raster existante trouvée dans le dépôt, son historique distant ou les dossiers Groundtruth/ASUS parcourus dans le journal local. Le README donne accès au tableau de bord et aux mesures. Ajouter à la candidature les captures approuvées lorsque leur source est disponible.

## Licences

- **Code Groundtruth.** Aucun fichier `LICENSE` ni déclaration de licence racine dans la base auditée. Benjamin doit confirmer la licence du code et les droits des contributeurs avant d’ajouter le texte officiel.
- **K2 Horizon 0.9B et Qwen3-Embedding 0.6B.** Les éditeurs indiquent Apache-2.0. IFM a confirmé que la mention de métadonnée « internal-only » était une erreur. Les poids sont chargés par Ollama et aucun poids n’est suivi dans la base. Pour distribuer des poids, reprendre les licences et mentions applicables à la révision exacte. [Confirmation d’IFM](https://huggingface.co/IFM/K2-Horizon-0.9B/discussions/3) · [Fiche GGUF de Qwen](https://huggingface.co/Qwen/Qwen3-Embedding-0.6B-GGUF)
- **Dépendances.** Relevé du verrou npm (490 entrées, dont des variantes propres à certaines plateformes) et des métadonnées Python installées sous Windows avec l’extra Ragas (133 distributions, dont le projet). Le code source installe ces dépendances séparément. Pour une redistribution de binaires ou d’images, préparer les notices et vérifier les obligations au niveau du contenu distribué. Points à traiter : LGPL-3.0 pour `psycopg` et `psycopg-binary`, LGPL dans certaines variantes de `sharp/libvips`, MPL-2.0 pour `certifi`, `orjson` et certaines entrées npm, attribution CC-BY-4.0 pour `caniuse-lite`. Certaines métadonnées Python renvoient à des fichiers de licence, et `langchain-community` et `protobuf` demandent une vérification amont pour un inventaire de redistribution. Ce relevé couvre le parcours source du README. Les images des profils d’infrastructure facultatifs demandent leur propre inventaire avant redistribution.

## Vérification en mode stub

Après rebase sur `d1031bf`, les cinq lignes du README ont été rejouées avec des variables héritées simulant une configuration de service, dont un webhook vers un récepteur HTTP local, une URL Postgres et un chemin de base existant. Une nouvelle base au format SQLite est créée sous le dossier temporaire du système. La base préexistante est intacte et le récepteur a reçu zéro POST.

Les cinq lignes du [README](../README.md) ont été exécutées sous Windows avec Python 3.12 et Node 26. Verdict CLI **BLOCK**, code attendu 1. API `/health` à 200 avec `ollama: false`, dashboard à 200 et campagne API `stub-v1` contre elle-même terminée en **PASS**. La requête de lecture des campagnes autorise l’origine du dashboard. L’affichage client de la campagne reste à confirmer dans un navigateur. Aucun appel de génération à Ollama pour cet audit.

```powershell
$env:OLLAMA_BASE_URL = 'http://127.0.0.1:1'
uv run --locked --project backend --extra ragas pytest backend/tests -q -m 'not ollama'
```

Suite backend : 125 réussis, 7 sautés, 2 désélectionnés. Les quatre packs ont été validés avec `uv run --locked --project backend groundtruth validate packs/<pack>`. Les trois packs métier ont été exercés avec `uv run --locked --project backend groundtruth benchmark --pack packs/<pack> --target targets/stub-v1.yaml --repeats 1 --include-warn`. Les trois bancs ont détecté 7 régressions sur 7 en comptant BLOCK et WARN, avec zéro faux positif sur 4 mutations neutres. Aucun fichier frontend n’a été modifié.
