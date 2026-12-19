# Application « Offres à impact »

Page Claude que chaque utilisateur duplique dans son compte. Elle interroge le connecteur, note les offres avec les critères de l'utilisateur et enregistre critères et décisions dans la copie de l'utilisateur.

- `notation.js` : filtres éliminatoires et score, en fonctions pures.
- `gabarit.html` : la page, avec trois emplacements (`/*NOTATION*/`, `/*REFERENTIEL*/`, `/*EXEMPLES*/`).
- `index.html` : la page assemblée, celle qui est mise en ligne. La page tient en un seul fichier pour que sa duplication la copie entière.

Capacités déclarées : `db`, `user`, `ui`, et `mcp` pour le connecteur « Offres à impact » (outils `lire_referentiel` et `lister_fiches`).
