# Livraison de la démo en lecture seule

**Périmètre** : ce dossier concerne l’instantané de la PR #52, pas la production locale. Le BLOCK K2 est un résultat enregistré ; le PASS vient du fournisseur stub. Le site hébergé ne doit ni lancer Ollama ni joindre la pile locale. L’atelier jury reste la solution de repli, uniquement en boucle locale.

## Revue avant toute publication

Consigner une décision et le relecteur pour **chaque ligne**, sur la révision exacte. Ne pas recopier une éventuelle chaîne sensible dans un commentaire ni dans une capture. Le contrôle par motifs est un filet, pas une validation des textes libres. Toute modification d’un artefact invalide sa revue précédente.

| Artefact | Points de revue |
|---|---|
| `frontend/src/lib/demo-snapshot.json` | Après décodage, contrôler les sorties K2 et stub, l’analyse, les diff-lignes, les motifs de verdict et les entrées fictives des quatre packs. Deux campagnes et deux cas de revue seulement ; aucun autre identifiant de campagne ni note humaine. Les rapports sont revus séparément. |
| `/demo/runs/9fc2e78c9399463ba7fc8d578b7e8ffb/report.md` | BLOCK, `support-rag`, 80 % → 70 %, `archive` et `hors-ligne`. Vérifier les lignes de diff et l’explication ; ne pas en déduire une notification n8n ou une causalité validée. |
| `/demo/runs/feccb44e641146fe879c3f7fcd4aa8a7/report.md` | PASS sur `artisans-btp`, fournisseur stub ; aucune preuve de génération K2. Contrôler le texte complet. |
| `/demo/AUDIT.txt` | Synthèse publique de l’audit daté ; ne pas la présenter comme validation de la pile actuellement active. |
| `/demo/BENCHMARKS.txt` | Synthèse des mesures ; séparer changement de modèle, replay, débit CPU et validation du juge. Aucun exemple de contact. |
| `/demo/N8N.txt` | Exercices historiques stub et leurs limites ; pas d’URL interne, pas de configuration de connexion et pas d’attribution au BLOCK K2 du replay. |
| `/robots.txt` | `Disallow: /` est une indication aux robots et non une protection d’accès. Aucun autre fichier dans `frontend/public/`. |

Une nouvelle collecte ne publie rien. Elle se fait hors dépôt, en lecture seule et sans jeton. L’instantané candidat ne remplace le fichier versionné qu’après revue. Maintenir les trois synthèses publiques à la main : ne pas recopier les documents de production en bloc.

## Vérifier et livrer

Le 5 décembre 2026, le déploiement `dpl_GgKu5nYxrfkpzExMzwWySY86TtnJ`
a été construit depuis le frontend de `0dcd97b122337068fd0a2f2041066e0f0dc76e4b`.
L’URL candidate refusait la consultation anonyme, les six corps et les deux
en-têtes d’empreinte ont été contrôlés avec authentification, et le relais
d’écriture retournait 405. Le déploiement a ensuite été promu sur le
[domaine existant](https://groundtruth-demo-asus.vercel.app/demo).
Après promotion, Chromium a validé les 20 vues, les six corps, les deux
en-têtes d’empreinte et trois refus HTTP 405. Les cinq audits axe ne
signalent aucune violation sur les pages contrôlées à 390 px.

Rejouer depuis la racine du dépôt la recette du build de production (Bash, Python 3.12 via `uv`, Node et Chromium Playwright). Sans URL de démo hébergée, le test ouvre son propre serveur loopback.

```bash
set -o pipefail
uv run --project backend --locked python -m unittest discover -s scripts -p test_exporter_demo.py
uv run --project backend --locked python scripts/exporter-demo.py --check
npm --prefix frontend ci
npm --prefix frontend exec -- playwright install chromium
npm --prefix frontend test
npm --prefix frontend run lint
export NEXT_PUBLIC_GROUNDTRUTH_DEMO=true NEXT_PUBLIC_GROUNDTRUTH_JURY=false
export NEXT_PUBLIC_GROUNDTRUTH_API=http://127.0.0.1:1 NEXT_TELEMETRY_DISABLED=1
npm --prefix frontend run build
npm --prefix frontend run typecheck
node frontend/e2e/demo-snapshot.mjs --jury-proof
```

La recette vérifie Chromium, cinq audits axe à 390 px, les refus d’écriture (405), les six réponses texte et l’en-tête `X-Groundtruth-Snapshot-SHA256` des deux rapports. L’empreinte porte sur l’instantané JSON décodé puis sérialisé par `JSON.stringify`. Le test compare séparément les corps texte en normalisant uniquement les fins de ligne CRLF. Le résultat est dans `frontend/test-results/jury-proof-local/resultats.json`.

### Vercel : pas de nouvelle surface publique

1. Vérifier la révision, la CI et la revue complète. Dans le **projet existant** `groundtruth-demo-asus`, vérifier le périmètre de la protection : l’URL générée pour un candidat doit rester authentifiée ; ne pas créer de projet, d’alias, de lien de partage, de contournement de la protection ou d’accès à la pile locale. Un déploiement `--skip-domain` à lui seul ne rend pas le candidat privé.
2. Après accord, le responsable disposant déjà de l’accès Vercel prépare un candidat de production sans affectation des domaines (`vercel deploy --prod --skip-domain` dans le projet existant). Paramètres : racine `frontend/`, Next.js, installation depuis le verrou npm, mode démo `true`, atelier `false`, API sur `http://127.0.0.1:1` ; aucun jeton Groundtruth. Consigner le SHA de l’arbre propre envoyé, l’identifiant du déploiement et le dernier déploiement de retour arrière autorisé. Vérifier qu’une consultation anonyme du candidat est refusée avant de l’utiliser pour la recette authentifiée. Ne pas promouvoir si l’accès protégé ou la provenance ne peuvent pas être vérifiés.
3. Après accord de promotion, vérifier le domaine **déjà existant** avec `GROUNDTRUTH_DEMO_URL=https://groundtruth-demo-asus.vercel.app node frontend/e2e/demo-snapshot.mjs --jury-proof`. Conserver l’identifiant Vercel, le SHA Git et le relevé `frontend/test-results/jury-proof-public/resultats.json`. L’empreinte HTTP atteste le contenu de l’instantané, pas à elle seule le SHA Git. Confirmer l’affectation du domaine au déploiement enregistré. En cas d’écart, suspendre la diffusion ; ne pas réactiver une ancienne version contenant une chaîne litigieuse.
4. Demander au responsable d’examiner les anciennes versions et caches publics qui ont servi le document litigieux. Le remplacement de la production ne prouve pas leur retrait.
