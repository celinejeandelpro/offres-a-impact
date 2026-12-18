"""Remet d'aplomb la réponse de l'extraction avant sa validation.

Une valeur hors liste devient « non-precise » (ou est retirée) plutôt que de faire rejeter
toute la fiche : on perd une information, jamais on n'en invente. Les deux champs qui
décident de ce qui est servi, « niveau » et « famille_poste », ne sont pas rattrapés ici
pour le niveau : un niveau inconnu reste invalide.
"""
from __future__ import annotations

import re

from .lecture_referentiel import codes_secteurs
from .validation_fiche import MAX_RESUME

_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_REPLI = {
    "rattachement": ("rattachements", "non-precise"), "perimetre": ("perimetres", "non-precise"),
    "equipe": ("equipes", "non-precise"), "diplome": ("diplomes", "non-precise"),
    "deplacements": ("deplacements", "non-precise"), "taille": ("tailles", "non-precise"),
    "teletravail": ("teletravail", "non-precise"),
    "teletravail_france": ("teletravail_france", "non-precise"),
    "contrat": ("contrats", "non-precise"), "temps_travail": ("temps_travail", "non-precise"),
    "famille_poste": ("familles_poste", "autre"),
}


def _raccourcir(texte: str, maxi: int) -> str:
    texte = " ".join(texte.split())
    if len(texte) <= maxi:
        return texte
    coupe = texte[:maxi]
    fin = max(coupe.rfind(". "), coupe.rfind("! "), coupe.rfind("? "))
    return coupe[: fin + 1] if fin > maxi // 2 else coupe[: maxi - 1].rstrip() + "…"


def _etiquettes(valeur, maxi: int) -> list[str]:
    if not isinstance(valeur, list):
        return []
    propres = [" ".join(e.split())[:60] for e in valeur if isinstance(e, str) and e.strip()]
    return propres[:maxi]


def normaliser_extraction(extrait: dict, referentiel: dict) -> tuple[dict, list[str]]:
    """Renvoie (extrait corrigé, liste des champs corrigés)."""
    e = dict(extrait)
    corriges: list[str] = []

    def noter(champ, nouvelle):
        if e.get(champ) != nouvelle:
            corriges.append(champ)
        e[champ] = nouvelle

    for champ, (liste, repli) in _REPLI.items():
        if e.get(champ) not in referentiel[liste]:
            noter(champ, repli)

    if not isinstance(e.get("adjoint"), bool):
        noter("adjoint", False)
    noter("missions", _etiquettes(e.get("missions"), 5))
    noter("competences", _etiquettes(e.get("competences"), 6))
    for champ, maxi in (("resume", MAX_RESUME), ("employeur_activite", 200)):
        if isinstance(e.get(champ), str):
            noter(champ, _raccourcir(e[champ], maxi))

    experience = e.get("experience_min_ans")
    if isinstance(experience, float) and experience.is_integer():
        experience = int(experience)
    if not (isinstance(experience, int) and not isinstance(experience, bool) and 0 <= experience <= 40):
        experience = None
    noter("experience_min_ans", experience)

    langues = [
        {"langue": l["langue"], "niveau": l["niveau"]}
        for l in (e.get("langues") if isinstance(e.get("langues"), list) else [])
        if isinstance(l, dict) and isinstance(l.get("langue"), str)
        and l.get("niveau") in referentiel["niveaux_langue"]
    ]
    noter("langues", langues)

    labels = e.get("labels") if isinstance(e.get("labels"), list) else []
    noter("labels", [l for l in labels if l in referentiel["labels"]])

    if e.get("secteur_secondaire") not in codes_secteurs(referentiel):
        noter("secteur_secondaire", None)

    lieu = e.get("lieu") if isinstance(e.get("lieu"), dict) else {}
    noter("lieu", {
        c: (lieu.get(c) if isinstance(lieu.get(c), str) and lieu.get(c).strip() else None)
        for c in ("ville", "departement", "region", "pays")
    })

    salaire = e.get("salaire")
    if isinstance(salaire, dict):
        mini, maxi = salaire.get("min"), salaire.get("max")
        nombres = [n for n in (mini, maxi) if isinstance(n, (int, float)) and not isinstance(n, bool)]
        if nombres and isinstance(salaire.get("devise"), str) and salaire.get("periode") in referentiel["periodes_salaire"]:
            salaire = {
                "min": mini if mini in nombres else None, "max": maxi if maxi in nombres else None,
                "devise": salaire["devise"], "periode": salaire["periode"],
            }
        else:
            salaire = None
    else:
        salaire = None
    noter("salaire", salaire)

    limite = e.get("date_limite")
    noter("date_limite", limite if isinstance(limite, str) and _DATE.match(limite) else None)
    return e, corriges
