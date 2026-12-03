# Mesures de vitesse de K2 Horizon sur la machine de développement

Machine : mini-PC Windows 11 Pro, AMD Ryzen 5 7430U (6 cœurs / 12 fils), graphique intégré AMD Radeon (Vega, mémoire partagée), **aucun GPU dédié**, 2 × 16 Go DDR4 à 2 667 MT/s en double canal (≈ 42,7 Go/s théoriques). Ollama 0.40.19. Mesures du 03/12/2026.

Méthode : `/api/generate`, prompt de 227 tokens (tri d'une demande d'urgence), 160 à 200 tokens générés, contexte 8 192, un seul client à la fois sauf mention contraire. « Lecture » = traitement du prompt, « écriture » = génération.

| Configuration | Lecture (tok/s) | Écriture (tok/s) |
|---|---|---|
| K2 3.7B q8_0, processeur, en concurrence avec un 2e client, RAM saturée (5,8 Go libres) | 26 | 4,7 |
| K2 3.7B q8_0, processeur, seul | — | 7,1 |
| K2 3.7B q8_0, graphique intégré (Vulkan), seul | — | 6,5 |
| K2 3.7B **q4_K_M**, processeur, seul | 66,5 | **11,2** |
| K2 3.7B **q4_K_M**, graphique intégré (Vulkan + flash attention + cache KV q8), seul | 72,1 | 9,8 |
| K2 **0.9B** q8_0, graphique intégré, seul | 233 | **23,7** |

## Lecture des résultats

- La génération d'un modèle local est **limitée par la bande passante mémoire** : chaque token relit presque tous les poids. Avec ≈ 35-40 Go/s utiles et ≈ 3 Go de poids (3.7B en 4 bits), le plafond physique est d'environ 12 tokens/s ; on en mesure 11,2. En 8 bits (≈ 5 Go), le plafond tombe à ≈ 7. Le graphique intégré partage la même RAM : il accélère la lecture du prompt, pas l'écriture.
- Atteindre 20 tokens/s ou plus avec K2 3.7B demande une mémoire plus rapide : une carte graphique dédiée (RTX 5060 Ti 16 Go ≈ 448 Go/s, RTX 5080 ≈ 960 Go/s, Radeon AI PRO R9700 32 Go ≈ 640 Go/s), soit 10 à 25 fois la bande passante de cette machine.
- Sur cette machine, seul le modèle 0.9B dépasse 20 tokens/s, au prix de la qualité. Groundtruth sert justement à mesurer si un modèle plus petit ou plus compressé régresse (mutations `swap_model`).
- Avec Claude Code comme agent, le prompt système fait ≈ 36 500 tokens : à 26 tokens/s de lecture il fallait plus de 20 minutes avant la première action ; à 70 tokens/s, environ 9 minutes. D'où un contexte de 65 536 tokens et la version 4 bits pour l'agent.

## Campagne réelle q8 contre q4 (nuit du 03/12)

Lancée avec `--repeats 3 --workers 1` sur les 3 packs. Le pack `artisans-btp` s'est arrêté au bout de 10 minutes sur « timed out » : un appel de K2 3.7B en 8 bits dépassait le délai fixe de 300 s de httpx (réponse longue à ~5 tokens/s). Le délai est désormais réglable (`GROUNDTRUTH_MODEL_TIMEOUT`, défaut 900 s). La suite de la campagne a été arrêtée par manque de RAM : 4 Go libres sur 31,4 Go, avec Ollama, Docker, les agents et les navigateurs ouverts. Il faut la relancer sur une machine moins chargée. C'est un argument de plus pour du matériel dédié.

## Démonstration Hermes locale (03/12)

La session est en cours dans le worktree `hermes-k2`. Hermes utilise les outils fichiers et terminal avec le modèle local `ifm/k2-horizon:3.7b-q4_K_M`. Le fichier produit fera l'objet d'une revue humaine. La latence et le résultat restent à consigner après cette revue.
