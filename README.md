# Offres à impact

Moteur de la veille « Offres à impact » : collecte des offres d'emploi à impact, contrôle des employeurs, fiches structurées et connecteur pour l'application Claude.

Ce dépôt est public et ne contient que du code. Les mots-clés, le registre des employeurs et les offres collectées restent dans un dépôt privé. Les journaux d'exécution n'affichent que des compteurs, jamais un intitulé ni un employeur.

## État

- Étape 1 (validée le 18 décembre 2026) : test de copie de la page Claude.
- Étape 2 (19 décembre 2026) : chaîne des fiches, relue par Céline pour le contrôle de l'impact.
- Étape 3 (en cours) : le connecteur sert les vraies fiches des 30 derniers jours.

## Chaîne des fiches

| Étape | Fichier | Rôle |
| --- | --- | --- |
| Référentiel | `referentiel/referentiel.json`, `src/impact/lecture_referentiel.py` | 18 secteurs, types de structure, listes de valeurs fermées |
| Registre | `src/impact/registre_employeurs.py` | Un verdict par employeur (admis, refusé, doute, cabinet) ; les décisions de Céline priment |
| Contrôle | `src/impact/controle_employeur.py` | Classe un employeur inconnu ; toute réponse hors référentiel devient un doute |
| Extraction | `src/impact/extraction_fiche.py` | Une lecture de l'annonce, qui en tire des champs factuels |
| Validation | `src/impact/validation_fiche.py` | Refuse toute valeur hors des listes du référentiel |
| Garde-fou | `src/impact/garde_fou_copie.py` | Refuse une fiche qui reprend 12 mots consécutifs de l'annonce |
| Orchestration | `src/impact/production_fiches.py` | Enchaîne les étapes, tient le plafond d'appels, écrit le bilan |
| Appel à Claude | `src/impact/appel_claude.py` | API Claude, réponse imposée par un schéma, compteur d'appels et de jetons |
| Remise d'aplomb | `src/impact/normalisation_fiche.py` | Ramène une valeur hors liste à « non-precise » sans rien inventer |
| Publication | `src/impact/publication_fiches.py` | Prépare les fiches des 30 derniers jours et le référentiel pour le connecteur |

Le programme lit les offres de la collecte publique (`data/impact/collecte/offres/` du dépôt privé) et écrit dans son dossier `data/impact/` : `employeurs.csv`, `a-trancher.csv`, `fiches/fiches_AAAA-MM-JJ.json`, `offres_traitees.csv`, `bilan_dernier_passage.json`. Réglages facultatifs, dans le dépôt privé : `config/impact.yml` (modèle, plafond d'appels, niveaux servis) et `config/employeurs-decides.yml` (listes `admis`, `refuses` et `sites_de_confiance`). Une décision qui change un verdict est appliquée aux fiches déjà produites au passage suivant.

Le connecteur embarque ses données au déploiement : `connecteur/donnees/` ne contient ici que des exemples fictifs, remplacés par le flux de production. Aucune fiche réelle n'est enregistrée dans ce dépôt.

Résultats possibles pour une offre : `fiche`, `refuse`, `doute`, `hors-niveau`, `invalide`, `copie`, `sans-annonce`. Une offre non traitée faute d'appels est reprise au passage suivant.

## Structure

```
connecteur/                         connecteur « Offres à impact » (Cloudflare Workers)
referentiel/referentiel.json        listes de valeurs et définition de l'impact
src/impact/                         chaîne des fiches (Python)
tests/                              tests hors ligne (pytest), Claude remplacé par un faux client
.github/workflows/
├── tests.yml                       tests à chaque envoi
└── production-fiches.yml           chaque jour : fiches, puis déploiement du connecteur
```

## Lancer en local

```
pip install -r requirements-dev.txt
python -m pytest
```

## Secrets attendus (Settings > Secrets and variables > Actions)

| Nom | Rôle |
| --- | --- |
| `CLOUDFLARE_API_TOKEN` | Déploiement du connecteur |
| `CLOUDFLARE_ACCOUNT_ID` | Compte Cloudflare cible |
| `ANTHROPIC_API_KEY` | Contrôle des employeurs et production des fiches |
| `DEPOT_PRIVE_TOKEN` | Lecture et écriture du dépôt privé `veille-offres-emploi` |

## Collecte des offres

Le flux « Collecte des offres » (`.github/workflows/collecte.yml`, code dans `src/veille/`) interroge les sites d'emploi cinq fois par jour : toutes les sources sauf LinkedIn le matin, puis LinkedIn en quatre lots. Périmètre : tous les postes de direction, France entière.

- `config/mots-recherches.yml` : les mots-clés envoyés aux moteurs, qui servent aussi de filtre de titre.
- `config/mots-exclus.yml` : le pré-tri sur l'intitulé (stage, alternance, junior, assistant). Aucune exclusion par métier.
- `config/sources.yml` : les sources interrogées et leurs plafonds.

Les offres collectées ne figurent jamais dans ce dépôt : elles sont écrites dans le dépôt privé, sous `data/impact/collecte/`. Les journaux des flux, publics, ne montrent que des compteurs. France Travail n'est interrogée que si les secrets `FT_CLIENT_ID` et `FT_CLIENT_SECRET` sont présents dans ce dépôt.

Les tests de la collecte (`tests/collecte/`) qui rejouent des pages capturées ne tournent que si ces pages sont présentes ; elles ne sont pas publiées.
