# Vérification de la démo en ligne

> État après contre-recette : **atelier local prêt ; URL publique à corriger
> avant diffusion jury**. Voir [la décision et les preuves](recette-finale.md).
> Le relevé ci-dessous décrit le premier passage sur Vercel.

La démo de production Vercel est accessible sans compte. Le parcours
Chromium sur le domaine public a vérifié la navigation guidée, les
preuves, les actions protégées et l’absence d’erreur navigateur.
[Ouvrir le parcours guidé](https://groundtruth-demo-asus.vercel.app/demo)

L’export a lu la production locale le 4 décembre 2026. Le BLOCK de
`support-rag` (`9fc2e78c9399463ba7fc8d578b7e8ffb`, 17 h 53 UTC) signale
deux régressions critiques. Le PASS d’`artisans-btp`
(`feccb44e641146fe879c3f7fcd4aa8a7`) vient d’une campagne stub. Quatre packs
et deux éléments de la file de revue ont été exportés. L’API a renvoyé des
listes vides pour les bancs et les propositions.

Le build Next.js a été exécuté avec le mode démo actif et l’URL d’API réglée
sur un port inutilisable. Les 111 tests unitaires, TypeScript et ESLint ont
passé. Le parcours Chromium headless a contrôlé les pages et les sorties
avant/après, le rapport Markdown, le document texte des mesures et le refus
HTTP 405 sur le relais d’écriture. Le test a relevé zéro erreur navigateur
et zéro requête hors du frontend. Les commandes de reproduction figurent
dans le [README](../../README.md#démo-en-ligne).

Pour rejouer les contrôles sur le domaine de production depuis la racine du
dépôt, avec Chromium Playwright installé, utiliser ces commandes.

```powershell
$env:GROUNDTRUTH_DEMO_URL = 'https://groundtruth-demo-asus.vercel.app'
node frontend/e2e/demo-snapshot.mjs
```

Le parcours jury vérifie aussi l’accès depuis l’accueil à la page
« Architecture et preuves », ses treize briques et les trois documents
locaux en texte brut. Lors de la consultation de GitHub, les six
contrôles renvoyés pour la tête de `main` étaient verts. Le nombre varie
selon les filtres des workflows et l’événement qui les déclenche.

## Captures

| Écran | Capture |
|---|---|
| Accueil | [Ouvrir](accueil.jpg) |
| Parcours guidé et comparaison | [Ouvrir](demo-guidee.jpg) |
| Architecture et preuves | [Ouvrir](architecture.jpg) |
| Verdict BLOCK et analyse | [Ouvrir](campagne-block.jpg) |
| Sorties du cas critique `archive` | [Ouvrir](comparaison-des-sorties.jpg) |
| Verdict PASS | [Ouvrir](campagne-pass.jpg) |
| Packs | [Ouvrir](packs.jpg) |
| Artisans et BTP | [Pack](pack-artisans-btp.jpg) · [Propositions](propositions-artisans-btp.jpg) |
| Clinique esthétique | [Pack](pack-clinique-esthetique.jpg) · [Propositions](propositions-clinique-esthetique.jpg) |
| Industrie et logistique | [Pack](pack-industrie-logistique.jpg) · [Propositions](propositions-industrie-logistique.jpg) |
| Support documentaire | [Pack](pack-support-rag.jpg) · [Propositions](propositions-support-rag.jpg) |
| Revue humaine | [Ouvrir](revue.jpg) |
| Banc du détecteur | [Ouvrir](banc.jpg) |
| Recherche hybride | [Ouvrir](recherche.jpg) |
| K2 Horizon | [Ouvrir](k2.jpg) |
| Orchestration | [Ouvrir](orchestration.jpg) |
