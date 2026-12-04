# Protocole « juge K2 0.9B à 85 % » (fixé avant toute mesure)

Objectif : un juge K2 0.9B à au moins 85 % de précision ET 85 % de rappel sur la partition de validation de `judge.jsonl`. Le seuil ne baisse pas.

## Règles
1. La partition de validation (12 lignes `j-13` à `j-24`) n'est ni modifiée, ni déplacée, ni utilisée pour choisir. Son empreinte est figée par un test (`test_validation_partition_is_untouched`).
2. Les 12 cas de calibration d'origine sont trop peu nombreux pour départager des configurations (la référence y fait déjà 100 / 100, seuil ajusté sur 12 cas). On ajoute un **jeu de sélection** de 48 cas fictifs neufs (24 à rejeter, 24 à accepter), `backend/src/groundtruth/data/k2/judge-selection.jsonl`, écrit avant la mesure, disjoint de la calibration et de la validation (test). C'est une extension de la calibration : il sert à choisir, jamais à qualifier.
3. Les exemples de la consigne « fewshot » viennent de la **calibration** (`j-1, j-2, j-3, j-6, j-8, j-9`, fixés ici avant la mesure), jamais de la validation ni de la sélection.
4. Une seule configuration finaliste est mesurée **une fois** en validation (3 répétitions, seuil fourni par le rapport de sélection). Aucune autre configuration n'est mesurée en validation, quel que soit le résultat.
5. Toutes les configurations essayées sont consignées dans `journal.json`, y compris les mauvaises.

Le 04/12 à 20 h 55, l'orchestrateur a fermé le terminal pendant la première tentative de validation. Aucun rapport n'a été écrit et aucune note n'a été lue. La règle 4 reste applicable à la première mesure complète, avec le finaliste et le seuil déjà figés.

## Configurations candidates (espace fermé avant la mesure)
- Appel unique à température 0, graine 7 : `ref` (consigne par défaut), `short`, `examples`, `fewshot`.
- Appel unique à température 0,3 (graines 1 à 5) : `t03-1` … `t03-5` (diagnostic du bruit).
- Vote majoritaire (médiane des notes, équivalente au vote pour tout seuil) : `vote3` = ref + short + examples ; `vote3-fewshot` = ref + short + fewshot.
- Auto-cohérence : `selfcons5` = médiane de 5 tirages à température 0,3 (graines 1 à 5, consigne ref).
- Cascade : pré-juge Qwen3 (profil livré, rôle `judge`) puis `ref` sur les abstentions.
- Seuils candidats : 3, 3,5 et 4 (les seuils du banc).

## Règle de choix, sur le jeu de sélection seul
Pour chaque couple (configuration, seuil) : valeur = min(précision, rappel). Le finaliste a la plus grande valeur ; à égalité, le meilleur F1 ; puis le moins d'appels K2 par jugement ; puis le seuil le plus proche de 3,5 ; puis l'ordre alphabétique du nom. Le finaliste est mesuré en validation même s'il n'atteint pas 85 % sur la sélection.

## Lecture
Avec 12 cas de validation (6 à rejeter, 6 à accepter), un seul faux rejet donne une précision de 6/7 et un rappel de 6/6. Un seul rejet manqué ramène le rappel à 5/6. Ce faible effectif limite la portée des résultats.
