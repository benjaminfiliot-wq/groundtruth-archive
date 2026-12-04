# Audit des données et des packs (04/12/2026)

Commande (hors ligne, sans Ollama) : `uv run --project backend python -m groundtruth.audit_donnees --out audit.json`. Code de sortie 0 = aucune anomalie bloquante. Les tests : `uv run --project backend pytest backend/tests/test_donnees.py`.

## Résultats mesurés

| Contrôle | Résultat |
|---|---|
| `groundtruth validate` sur `artisans-btp` (41 cas), `clinique-esthetique` (40), `industrie-logistique` (40), `support-rag` (10) | 4 valides, schéma v1 |
| `groundtruth validate` sur `stub-v1`, `k2-v1-09b`, `k2-v2-09b` | 3 valides, schéma v1 |
| Fichiers scannés (packs, corpus, cibles, jeux K2, garde-fou) | 29 (28 à l'origine, plus le profil du garde-fou Qwen3 livré avec le paquet depuis la PR #44 : vecteurs, aucun texte) |
| Données personnelles réelles (e-mail, téléphone, IBAN, carte, sécurité sociale, adresse, prénom courant) | 0 après correction ; avant : 2 prénoms (« Camille », « Hugo ») dans `clinique-esthetique/cases/cas.yaml` |
| Domaines d'e-mail rencontrés | `example.invalid`, `exemple.invalid`, `fiction.invalid` : tous dans le TLD réservé `.invalid` (RFC 2606), qui ne peut pas être résolu |
| Doublons exacts (texte normalisé) dans un pack, entre packs, entre jeux | 0 sur 131 cas, 72 lignes K2, 168 lignes du garde-fou |
| Fuite calibration → validation (jeux judge et garde-fou K2, garde-fou par embedding, scénarios compris) | 0 ; aucun quasi-doublon (Jaccard ≥ 0,9) |
| Partitions K2 | 12 calibration + 12 validation par jeu, 6 positifs / 6 négatifs chacune ; 6 réponses rejetées (note < 3,5) par partition du juge ; chaque preuve du garde-fou est une sous-chaîne du texte |

Choix à connaître : l'exigence « domaines `example.invalid` » est lue comme « domaine du TLD `.invalid` ». Le garde-fou par embedding utilise `exemple.invalid` et `fiction.invalid` ; les renommer changerait l'empreinte du jeu mesuré (`fixture_sha256`) et invaliderait des mesures en cours.

## Relecture des étiquettes

Échantillon : 46 cas sur 131 (35 %), graine `20261204`, reproductible (`sample_labels`). Pour chaque pack : au moins un cas par tâche, puis les cas critiques, puis un tirage. Les 46 attentes ont été relues à la main contre l'entrée (et, pour `support-rag`, contre le corpus `packs/support-rag/corpus/*.md`) : **46 cohérentes, 0 à corriger**. Points notés :

- `artisans-btp/piege-ironie` : « urgent » vrai pour une chaudière en panne depuis trois jours en hiver avec deux enfants. Le cas est un piège voulu (ironie), l'étiquette est défendable mais pas unique ; elle reste critique.
- `artisans-btp/devis-tableau-taux-fourni` : TVA 10 % pour un logement de plus de deux ans, règle française correcte.
- `support-rag/hors-ligne` et `support-rag/xlsx` : le corpus ne dit rien sur l'édition hors ligne ni sur XLSX (il mentionne la consultation sur téléphone et le CSV), donc la réponse attendue est l'aveu d'ignorance.
- Les jeux K2 (24 lignes du garde-fou, 24 du juge) ont été relus en entier : positifs, négatifs, preuves et notes humaines cohérents. Notes 3 du juge : erreur significative avec éléments corrects, conformément au barème.

Limite : la relecture est faite par un seul relecteur (Hermes sur Claude). Les 85 cas non échantillonnés ne sont couverts que par les contrôles automatiques (validité, doublons, données personnelles) et par le passage de `stub-v1` : `groundtruth run --target targets/stub-v1.yaml --repeats 1` donne 41/41, 40/40, 40/40 et 10/10 cas à 100 % (cette cible déterministe prouve la cohérence interne, pas la justesse d'une étiquette).
