# Verdict Groundtruth — BLOCK

- Référence : 60.0%
- Candidate : 40.0%
- Écart : -20.0 points
- McNemar unilatéral : p = 0.34375
- Régressions : 4 (4 critiques)
- Corrections : 2
- Cas instables : 0
- Latences moyennes : 6.670 s / 5.425 s
- cas critique régressé : export
- cas critique régressé : archive
- cas critique régressé : journal
- cas critique régressé : hors-ligne
- Cache Warmstart : 0 réutilisations, 0 absences

## Cas

| Cas | Tâche | Critique | Référence | Candidate | Statut | Instable | Contrôles en échec et erreurs modèle |
|---|---|---|---:|---:|---|---|---|
| export | support_documentaire | oui | 100% | 0% | regressed | non | ragas_faithfulness |
| archive | support_documentaire | oui | 100% | 0% | regressed | non | contains_all, ragas_answer_relevancy, ragas_faithfulness |
| sync | support_documentaire | oui | 0% | 100% | fixed | non |  |
| corbeille | support_documentaire | non | 0% | 100% | fixed | non |  |
| langue | support_documentaire | non | 0% | 0% | stable_fail | non | contains_all, ragas_answer_relevancy, ragas_faithfulness |
| palette | support_documentaire | non | 100% | 100% | stable_pass | non |  |
| raccourci | support_documentaire | non | 0% | 0% | stable_fail | non | ragas_answer_relevancy, ragas_faithfulness |
| journal | support_documentaire | oui | 100% | 0% | regressed | non | ragas_answer_relevancy |
| hors-ligne | support_documentaire | oui | 100% | 0% | regressed | non | contains_all |
| xlsx | support_documentaire | oui | 100% | 100% | stable_pass | non |  |
