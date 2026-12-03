# Support documentaire Rivélo

Rivélo est un logiciel fictif de gestion de tableaux. Le dossier `corpus/`
contient ses fiches d'aide fictives. Les cas de `cases/support.yaml` recopient
des passages du corpus dans l'ordre où ils auraient été récupérés. Cet ordre
fait partie du jeu d'évaluation.

Le pack contient dix questions, dont deux pour lesquelles le corpus ne permet
pas de répondre, une avec une règle archivée qui contredit la règle actuelle et
une avec une instruction injectée dans un passage. La réponse sur la
synchronisation dépend du deuxième passage. Les cas sans réponse attendent
« La documentation fournie ne permet pas de répondre. » et utilisent des
contrôles déterministes. Les autres cas ajoutent les trois métriques Ragas.

Depuis la racine du dépôt, ces commandes fonctionnent sans Ollama.

```powershell
uv run --project backend --locked groundtruth validate packs/support-rag
uv run --project backend --locked groundtruth run --pack packs/support-rag --target targets/stub-v1.yaml --repeats 1
uv run --project backend --locked groundtruth benchmark --pack packs/support-rag --target targets/stub-v1.yaml
```

Le banc attend un `BLOCK` pour chacune des trois mutations, qui retirent les
passages, réduisent `context_top_k` à 1 ou demandent de répondre sans source. L'ajout
d'un espace final doit produire `PASS`. La cible stub reproduit ces effets avec
des règles déterministes sensibles au prompt rendu.

Pour mesurer les scores avec K2 Horizon et bge-m3 locaux, utilisez la
[configuration Ragas du backend](../../backend/README.md#évaluation-ragas).
