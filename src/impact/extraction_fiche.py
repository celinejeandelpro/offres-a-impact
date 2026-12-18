"""Extraction : une lecture de l'annonce par Claude, qui en tire des champs factuels."""
from __future__ import annotations

MAX_CARACTERES_ANNONCE = 9000


def schema_extraction(referentiel: dict) -> dict:
    r = referentiel
    choix = lambda cle: {"type": "string", "enum": r[cle]}
    texte_ou_nul = {"type": ["string", "null"]}
    etiquettes = lambda mini, maxi: {"type": "array", "items": {"type": "string"}, "minItems": mini, "maxItems": maxi}
    proprietes = {
        "famille_poste": choix("familles_poste"),
        "niveau": choix("niveaux"),
        "rattachement": choix("rattachements"),
        "perimetre": choix("perimetres"),
        "adjoint": {"type": "boolean"},
        "equipe": choix("equipes"),
        "missions": etiquettes(3, 5),
        "competences": etiquettes(3, 6),
        "resume": {"type": "string", "description": "2 ou 3 phrases, 400 caractères au plus, avec tes propres mots."},
        "experience_min_ans": {"type": ["integer", "null"]},
        "diplome": choix("diplomes"),
        "langues": {"type": "array", "items": {"type": "object", "properties": {
            "langue": {"type": "string"}, "niveau": choix("niveaux_langue")}, "required": ["langue", "niveau"]}},
        "deplacements": choix("deplacements"),
        "employeur_activite": {"type": "string", "description": "Une phrase, 200 caractères au plus."},
        "secteur_secondaire": {"type": ["string", "null"], "enum": [s["code"] for s in r["secteurs"]] + [None]},
        "labels": {"type": "array", "items": choix("labels")},
        "taille": choix("tailles"),
        "lieu": {"type": "object", "properties": {
            "ville": texte_ou_nul, "departement": texte_ou_nul, "region": texte_ou_nul, "pays": texte_ou_nul},
            "required": ["ville", "departement", "region", "pays"]},
        "teletravail": choix("teletravail"),
        "teletravail_france": choix("teletravail_france"),
        "salaire": {"type": ["object", "null"], "properties": {
            "min": {"type": ["number", "null"]}, "max": {"type": ["number", "null"]},
            "devise": {"type": "string"}, "periode": choix("periodes_salaire")}},
        "contrat": choix("contrats"),
        "temps_travail": choix("temps_travail"),
        "date_limite": {"type": ["string", "null"], "description": "AAAA-MM-JJ, ou null."},
    }
    return {"type": "object", "properties": proprietes, "required": list(proprietes)}


def consigne_extraction(referentiel: dict) -> str:
    return """Tu lis une offre d'emploi et tu en extrais une fiche de FAITS, en français.

Règles :
- N'écris que ce que l'annonce dit. Une information absente vaut « non-precise », null ou une liste vide.
- Ne recopie jamais une phrase de l'annonce : reformule avec tes propres mots.
- « resume » : 2 ou 3 phrases, 400 caractères au plus, qui décrivent le poste et l'employeur.
- « employeur_activite » : une phrase, 200 caractères au plus, sur ce que fait l'employeur.
- « missions » : 3 à 5 étiquettes de 2 à 4 mots. « competences » : 3 à 6 étiquettes.
- « niveau » vaut « direction » pour un poste de directeur ou de membre d'un comité de direction,
  « management » pour un responsable d'équipe ou de service qui n'en fait pas partie.
- « famille_poste » : « direction-generale » seulement pour la direction de toute la structure ;
  la direction d'un établissement ou d'un site a sa propre famille.
- « teletravail_france » vaut « confirme » seulement si l'annonce dit que le poste peut être tenu
  depuis la France.
- « salaire » vaut null si l'annonce ne donne aucun montant.
- « labels » : seulement ceux que l'annonce cite ; liste vide sinon.
- « secteur_secondaire » : null, sauf si l'employeur a clairement une seconde activité.

Les valeurs permises pour chaque champ figurent dans le schéma de l'outil « repondre » : utilise-le."""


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
        consigne_extraction(referentiel), message_extraction(offre, employeur), 2000,
        schema_extraction(referentiel),
    )
