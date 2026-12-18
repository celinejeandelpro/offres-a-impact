"""Extraction : une lecture de l'annonce par Claude, qui en tire des champs factuels."""
from __future__ import annotations

MAX_CARACTERES_ANNONCE = 9000


def consigne_extraction(referentiel: dict) -> str:
    r = referentiel
    liste = lambda cle: " | ".join(r[cle])
    secteurs = " | ".join(s["code"] for s in r["secteurs"])
    return f"""Tu lis une offre d'emploi et tu en extrais une fiche de FAITS, en français.

Règles :
- N'écris que ce que l'annonce dit. Une information absente vaut « non-precise » (ou null).
- Ne recopie jamais une phrase de l'annonce : reformule avec tes propres mots.
- « resume » : 2 ou 3 phrases, 400 caractères au plus, qui décrivent le poste et l'employeur.
- « employeur_activite » : une phrase, 200 caractères au plus, sur ce que fait l'employeur.
- « missions » : 3 à 5 étiquettes de 2 à 4 mots. « competences » : 3 à 6 étiquettes.
- « niveau » vaut « direction » pour un poste de directeur ou de membre d'un comité de direction.
- « teletravail_france » vaut « confirme » seulement si l'annonce dit que le poste peut être
  tenu depuis la France.
- « salaire » vaut null si l'annonce ne donne aucun montant.

Réponds avec l'outil « repondre », en lui passant un objet qui a exactement ces champs :
{{"famille_poste": {liste('familles_poste')},
  "niveau": {liste('niveaux')},
  "rattachement": {liste('rattachements')},
  "perimetre": {liste('perimetres')},
  "adjoint": true|false,
  "equipe": {liste('equipes')},
  "missions": ["..."],
  "competences": ["..."],
  "resume": "...",
  "experience_min_ans": entier ou null,
  "diplome": {liste('diplomes')},
  "langues": [{{"langue": "...", "niveau": {liste('niveaux_langue')}}}],
  "deplacements": {liste('deplacements')},
  "employeur_activite": "...",
  "secteur_secondaire": null ou un code parmi {secteurs},
  "labels": liste de valeurs parmi {liste('labels')} (liste vide si aucun label connu),
  "taille": {liste('tailles')},
  "lieu": {{"ville": "..."|null, "departement": "..."|null, "region": "..."|null, "pays": "..."|null}},
  "teletravail": {liste('teletravail')},
  "teletravail_france": {liste('teletravail_france')},
  "salaire": null ou {{"min": nombre|null, "max": nombre|null, "devise": "EUR", "periode": {liste('periodes_salaire')}}},
  "contrat": {liste('contrats')},
  "temps_travail": {liste('temps_travail')},
  "date_limite": "AAAA-MM-JJ" ou null}}"""


def message_extraction(offre: dict, employeur: str) -> str:
    annonce = (offre.get("description") or "")[:MAX_CARACTERES_ANNONCE]
    return (
        f"Employeur : {employeur}\n"
        f"Intitulé : {offre.get('title') or ''}\n"
        f"Lieu indiqué par le site : {offre.get('location') or 'non précisé'}\n\n"
        f"Annonce :\n{annonce}"
    )


def extraire_fiche(client, referentiel: dict, offre: dict, employeur: str) -> dict:
    return client.demander_json(
        consigne_extraction(referentiel), message_extraction(offre, employeur), 2000
    )
