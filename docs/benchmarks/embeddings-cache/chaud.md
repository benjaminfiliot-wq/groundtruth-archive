# Verdict Groundtruth — BLOCK

- Référence : 80.0%
- Candidate : 70.0%
- Écart : -10.0 points
- McNemar unilatéral : p = 0.5
- Régressions : 2 (2 critiques)
- Corrections : 1
- Cas instables : 0
- Latences moyennes : 4.164 s / 3.381 s
- cas critique régressé : archive
- cas critique régressé : hors-ligne
- Cache Warmstart : 20 réutilisations, 0 absences

## Cas

| Cas | Tâche | Critique | Référence | Candidate | Statut | Instable | Contrôles en échec et erreurs modèle |
|---|---|---|---:|---:|---|---|---|
| export | support_documentaire | oui | 100% | 100% | stable_pass | non |  |
| archive | support_documentaire | oui | 100% | 0% | regressed | non | contains_all |
| sync | support_documentaire | oui | 0% | 100% | fixed | non |  |
| corbeille | support_documentaire | non | 100% | 100% | stable_pass | non |  |
| langue | support_documentaire | non | 0% | 0% | stable_fail | non | contains_all |
| palette | support_documentaire | non | 100% | 100% | stable_pass | non |  |
| raccourci | support_documentaire | non | 100% | 100% | stable_pass | non |  |
| journal | support_documentaire | oui | 100% | 100% | stable_pass | non |  |
| hors-ligne | support_documentaire | oui | 100% | 0% | regressed | non | contains_all |
| xlsx | support_documentaire | oui | 100% | 100% | stable_pass | non |  |
