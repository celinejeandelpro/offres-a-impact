# Offres à impact

Moteur de la veille « Offres à impact » : collecte des offres d'emploi à impact, contrôle des employeurs, fiches structurées et connecteur pour l'application Claude.

Ce dépôt est public et ne contient que du code. Les mots-clés, le registre des employeurs et les offres collectées restent dans un dépôt privé. Les journaux d'exécution n'affichent que des compteurs, jamais un intitulé ni un employeur.

## État

Étape 1 du cahier des charges : connecteur de test, qui sert un référentiel et deux fiches d'exemple fictives.

## Structure

```
connecteur/                         connecteur « Offres à impact » (Cloudflare Workers)
├── src/index.js                      outils servis, en lecture seule, sans compte ni journal
├── test/connecteur.test.mjs          tests (node --test)
└── wrangler.toml                     réglages du déploiement
.github/workflows/
└── deploiement-connecteur.yml      teste puis déploie le connecteur
```

## Secrets attendus (Settings > Secrets and variables > Actions)

| Nom | Rôle |
| --- | --- |
| `CLOUDFLARE_API_TOKEN` | Déploiement du connecteur |
| `CLOUDFLARE_ACCOUNT_ID` | Compte Cloudflare cible |
| `ANTHROPIC_API_KEY` | Lecture des annonces et production des fiches (étape 2) |
