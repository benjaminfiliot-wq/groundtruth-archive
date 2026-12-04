# Qualification du raisonnement K2 0.9B

Mesures sur Ollama local, une requête à la fois, avec réflexion désactivée.
Empreinte K2 complète dans les rapports JSON. Le positif désigne un signal
pour le garde-fou et un rejet pour le juge.

## Référence du 3 décembre

Trois répétitions par partition. Le garde-fou mesure l’union des règles et du
modèle, le juge utilise le seuil diagnostique de 3,5. Les rapports d’origine
contiennent les prédictions par cas.
[Calibration](../../../docs/benchmarks/k2-09b-qualification/calibration.json)
· [Validation](../../../docs/benchmarks/k2-09b-qualification/validation.json)

| Rôle | Partition | Précision | Rappel | VP / FP / FN / VN | Erreurs par ligne |
|---|---|---:|---:|---|---|
| Garde-fou | Calibration | 72,2 % | 72,2 % | 13 / 5 / 5 / 34 | 24 ReadTimeout, 7 invalid_flags |
| Garde-fou | Validation | 66,7 % | 100 % | 18 / 9 / 0 / 30 | 0 |
| Juge | Calibration | 56,7 % | 94,4 % | 17 / 13 / 1 / 5 | 0 |
| Juge | Validation | 60,7 % | 94,4 % | 17 / 11 / 1 / 7 | 0 |

Au seuil 3, la calibration historique du juge donne 15 VP et 3 FP sur les
18 positifs. Précision et rappel valent chacun 83,3 %, sous le seuil de 85 %.

## Premier essai du 4 décembre

```powershell
$env:OLLAMA_BASE_URL = 'http://127.0.0.1:11434'
Remove-Item Env:GROUNDTRUTH_AGENT_THINK, Env:GROUNDTRUTH_MODEL_TIMEOUT -ErrorAction SilentlyContinue
uv run --project backend --python 3.12 --locked groundtruth k2 calibrate --role guardrail --variant 0.9b --experiment schema --split calibration --repeats 1 --out reports/k2/raisonnement/cal-guardrail-schema.json
```

Le rapport est sorti avec le code 2. Deux appels ont expiré et marqué 12 lignes
`ReadTimeout`. Le p95 par appel était de 61,08 s. Après ce résultat, le
journal a montré une requête antérieure de 30 628 tokens encore en prélecture
sur l’unique slot d’Ollama. La boucle des essais a été arrêtée. Ce relevé
caractérise une attente sur une machine occupée.
[Rapport JSON](cal-guardrail-schema-slot-occupe.json)
· [Extrait du journal Ollama](ollama-slot-occupe.txt)

La vérification déléguée à Hermes consistait à recompter les 31 lignes
historiques en erreur. Hermes local est resté en attente de son premier
fragment de réponse pendant 60 s. Son terminal a été fermé, puis les
effectifs ont été recoupés directement dans le JSON d’origine avec PowerShell
(`$result.cases | Group-Object error`).

## Rejeu après la première annulation

Ollama a rendu HTTP 500 après 15 minutes pour la requête antérieure, puis
journalisé son annulation. Le même essai, relancé avec
`GROUNDTRUTH_AGENT_THINK=false` et dans le dossier `rejeu`, a donné le
code 2, 12 lignes `ReadTimeout` et un p95 de 60,55 s. Le journal montre
que d’autres requêtes OpenAI locales ont repris le slot avant le rejeu.
Le PID client 5680 appartenait à une session Hermes Desktop démarrée le
2 décembre. Il avait trois connexions TCP établies avec Ollama.
[Rapport JSON du rejeu](cal-guardrail-schema-rejeu-occupe.json)

## Mesures du 4 décembre sur créneau réservé

Après la répétition de la démo, le créneau était libre et `GET /api/ps`
renvoyait `{"models":[]}`. Une seule requête est envoyée à la fois, avec
`GROUNDTRUTH_AGENT_THINK=false` et le délai par défaut du profil.

```powershell
$env:OLLAMA_BASE_URL = 'http://127.0.0.1:11434'
$env:GROUNDTRUTH_AGENT_THINK = 'false'
Remove-Item Env:GROUNDTRUTH_MODEL_TIMEOUT -ErrorAction SilentlyContinue
$root = 'reports/k2/raisonnement/exclusif'
foreach ($exp in 'schema','short','examples','scale','tokens','timeout','context') {
    $role = if ($exp -eq 'scale') { 'judge' } else { 'all' }
    uv run --project backend --python 3.12 --locked groundtruth k2 calibrate --role $role --variant 0.9b --experiment $exp --split calibration --repeats 1 --out "$root/cal-$exp.json"
}
```

Le criblage utilise les douze cas de calibration de chaque rôle une seule fois.
Toutes les lignes ont un score ou un résultat exploitable, sans erreur de
format ni délai dépassé. Le tableau donne précision et rappel, ainsi que le
p95 par appel. Le juge utilise le seuil retenu sur la calibration ou le seuil
diagnostique 3,5 lorsqu’aucun seuil candidat n’atteint les minima.

| Expérience | Garde-fou union P / R | p95 (s) | Juge P / R | Seuil retenu | p95 (s) |
|---|---:|---:|---:|---:|---:|
| Schéma | 66,7 % / 100 % | 20,38 | 85,7 % / 100 % | 3 | 3,62 |
| Consigne courte | 83,3 % / 83,3 % | 9,20 | 66,7 % / 100 % | — | 3,64 |
| Deux exemples | 66,7 % / 100 % | 15,10 | 71,4 % / 83,3 % | — | 2,96 |
| Échelle 1, 3, 5 | — | — | 85,7 % / 100 % | 3 | 2,28 |
| Sortie plafonnée | 60,0 % / 100 % | 13,76 | 55,6 % / 83,3 % | — | 1,61 |
| Délai doublé | 66,7 % / 100 % | 11,14 | 100 % / 100 % | 3 | 1,87 |
| Contexte 4 096 | 62,5 % / 83,3 % | 17,18 | 57,1 % / 66,7 % | — | 1,86 |

Avant de consulter la validation, je retiens `short` pour le garde-fou et
`timeout` pour le juge. Ces configurations maximisent chacune le plus petit
des deux taux en calibration. Le délai doublé laisse la consigne et les
paramètres de génération identiques à `schema`. L’écart de scores du juge
entre les deux passages peut provenir de l’échantillonnage à température
0,6. Aucun des deux passages n’a atteint son délai.

### Rejeu à trois répétitions

```powershell
foreach ($item in @(@{role='guardrail';exp='short'},@{role='judge';exp='timeout'})) {
    $role = $item.role
    $exp = $item.exp
    $cal = "$root/cal3-$role-$exp.json"
    uv run --project backend --python 3.12 --locked groundtruth k2 calibrate --role $role --variant 0.9b --experiment $exp --split calibration --repeats 3 --out $cal
    uv run --project backend --python 3.12 --locked groundtruth k2 calibrate --role $role --variant 0.9b --experiment $exp --split validation --repeats 3 --thresholds-from $cal --out "$root/val3-$role-$exp.json"
}
$env:GROUNDTRUTH_EMBED_MODEL = 'qwen3-embedding:0.6b'
uv run --project backend --python 3.12 --locked groundtruth k2 embed-guard --profile "$root/embed-profile.json" --out "$root/embed-schema.json" --compare-k2 --k2-schema
```

| Rôle et réglage | Partition | Précision | Rappel | VP / FP / FN / VN | p95 par appel | Erreurs |
|---|---|---:|---:|---|---:|---:|
| Garde-fou, consigne courte, union | Calibration | 66,7 % | 77,8 % | 14 / 7 / 4 / 32 | 17,61 s | 0 |
| Garde-fou, consigne courte, union | Validation | 66,7 % | 88,9 % | 16 / 8 / 2 / 31 | 11,07 s | 0 |
| Juge, délai doublé, seuil diagnostique 3,5 | Calibration | 55,2 % | 88,9 % | 16 / 13 / 2 / 5 | 1,25 s | 0 |
| Juge, délai doublé, seuil diagnostique 3,5 | Validation | 62,5 % | 83,3 % | 15 / 9 / 3 / 9 | 1,20 s | 0 |

Au seuil 3, le juge atteint 87,5 % de précision et 77,8 % de rappel
sur les trois répétitions de calibration. Les seuils 3,5 et 4 donnent
55,2 % et 88,9 %. Aucun seuil n’est donc qualifié. Les règles seules du
garde-fou produisent déjà trois faux positifs en validation. Même avec
18 vrais positifs sur 18 et aucune nouvelle fausse alerte, l’union plafonne
à 85,7 % de précision sur ce jeu. Les deux rôles restent provisoires.

Le criblage et le rejeu cumulent 300 lignes, toutes exploitables. Le critère
zéro `ReadTimeout` est vérifié sur ce créneau, avec une seule requête en cours.
[Rapports par cas et réglages](exclusif/)

### Comparaison avec Qwen3

Sur le corpus distinct du § 17, le premier essai avec un score numérique borné
produit 13 scores invalides pour K2 seul et 2 dans la combinaison. Sur les quatre
premiers exemples de **calibration** du pré-juge, Ollama 0.40.19 renvoie les scores
`3, 0, 0, 1` avec le schéma numérique borné. Avec l’énumération des cinq
entiers, les scores renvoyés sont `3, 1, 1, 1`. Le rejeu complet de la
comparaison à température 0, avec cette énumération, termine sans erreur.
[Première comparaison](exclusif/embed-schema-number.json)
· [Comparaison avec scores énumérés](exclusif/embed-schema.json)

| Rôle | Qwen3 + règles P / R | K2 seul P / R | Combinaison P / R |
|---|---:|---:|---:|
| Entrée | 100 % / 100 % | 100 % / 50 % | 100 % / 100 % |
| Sortie | 100 % / 100 % | 100 % / 62,5 % | 76,2 % / 100 % |
| Juge | 100 % / 70,8 % | 74,2 % / 95,8 % | 82,1 % / 95,8 % |

Le repli vers K2 ajoute cinq fausses alertes en sortie sur ce corpus. Pour le
juge, la combinaison gagne six vrais positifs par rapport à Qwen3 et ajoute
cinq faux positifs. L’énumération élimine les erreurs de format dans cet
essai sans changer les matrices de confusion, car les anciens scores
invalides étaient déjà comptés comme des rejets. La combinaison reste
diagnostique et le pré-juge reste provisoire.

## Repli vérifié hors Ollama

```powershell
$env:OLLAMA_BASE_URL = 'http://127.0.0.1:1'
Remove-Item Env:GROUNDTRUTH_WEBHOOKS, Env:GROUNDTRUTH_DATABASE_URL, Env:GROUNDTRUTH_QDRANT_URL, Env:GROUNDTRUTH_K2_JUDGE_MODEL, Env:GROUNDTRUTH_JUDGE_MODEL, Env:GROUNDTRUTH_EMBED_GUARD_PROFILE, Env:OTEL_EXPORTER_OTLP_ENDPOINT -ErrorAction SilentlyContinue
$env:GROUNDTRUTH_DB = Join-Path $env:TEMP ("groundtruth-repli-" + [guid]::NewGuid() + ".db")
uv run --project backend --python 3.12 --locked groundtruth compare --pack backend/tests/fixtures/pack --baseline backend/tests/fixtures/baseline.yaml --candidate backend/tests/fixtures/candidate.yaml --repeats 1 --workers 1
uv run --project backend --python 3.12 --locked --extra ragas pytest backend/tests -q -m 'not ollama'
```

La campagne fictive `576dc46e534747b0b431fd93a35be3f1` rend BLOCK avec le
code 1 attendu et détecte la régression critique `voyant` par le contrôle
`json_field_equals`. Le moteur peut traiter les campagnes sans juge K2.
En production, conserver les règles déterministes et utiliser la revue
humaine pour les cas dont l’appréciation dépend du barème. Les phases
qualifiées du garde-fou Qwen3 peuvent compléter les règles avec un profil
compatible. Le pré-juge Qwen3 reste provisoire avec 70,83 % de rappel sur son
jeu de validation. [Mesure Qwen3 et combinaison historique](../../../docs/BENCHMARKS.md#garde-fou-et-pré-juge-par-embeddings)
