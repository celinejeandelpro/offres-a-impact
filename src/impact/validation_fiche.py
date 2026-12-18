"""Valide la partie d'une fiche produite par Claude contre le référentiel."""
from __future__ import annotations

import re

from .lecture_referentiel import codes_secteurs

MAX_RESUME = 400
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _etiquettes(valeur, mini, maxi, erreurs, nom):
    if not isinstance(valeur, list) or not (mini <= len(valeur) <= maxi) or not all(
        isinstance(e, str) and 0 < len(e) <= 60 for e in valeur
    ):
        erreurs.append(nom)


def valider_extraction(extrait: dict, referentiel: dict) -> list[str]:
    """Renvoie la liste des champs invalides ; liste vide si tout est conforme."""
    erreurs: list[str] = []

    def dans(champ: str, liste: str):
        if extrait.get(champ) not in referentiel[liste]:
            erreurs.append(champ)

    dans("famille_poste", "familles_poste")
    dans("niveau", "niveaux")
    dans("rattachement", "rattachements")
    dans("perimetre", "perimetres")
    dans("equipe", "equipes")
    dans("diplome", "diplomes")
    dans("deplacements", "deplacements")
    dans("taille", "tailles")
    dans("teletravail", "teletravail")
    dans("teletravail_france", "teletravail_france")
    dans("contrat", "contrats")
    dans("temps_travail", "temps_travail")

    if not isinstance(extrait.get("adjoint"), bool):
        erreurs.append("adjoint")
    _etiquettes(extrait.get("missions"), 3, 5, erreurs, "missions")
    _etiquettes(extrait.get("competences"), 3, 6, erreurs, "competences")

    for champ, maxi in (("resume", MAX_RESUME), ("employeur_activite", 200)):
        valeur = extrait.get(champ)
        if not isinstance(valeur, str) or not valeur.strip() or len(valeur) > maxi:
            erreurs.append(champ)

    experience = extrait.get("experience_min_ans")
    if experience is not None and not (isinstance(experience, int) and 0 <= experience <= 40):
        erreurs.append("experience_min_ans")

    langues = extrait.get("langues")
    if not isinstance(langues, list) or not all(
        isinstance(l, dict) and isinstance(l.get("langue"), str)
        and l.get("niveau") in referentiel["niveaux_langue"] for l in langues
    ):
        erreurs.append("langues")

    labels = extrait.get("labels")
    if not isinstance(labels, list) or not all(l in referentiel["labels"] for l in labels):
        erreurs.append("labels")

    secondaire = extrait.get("secteur_secondaire")
    if secondaire is not None and secondaire not in codes_secteurs(referentiel):
        erreurs.append("secteur_secondaire")

    lieu = extrait.get("lieu")
    if not isinstance(lieu, dict) or not all(
        lieu.get(c) is None or isinstance(lieu.get(c), str)
        for c in ("ville", "departement", "region", "pays")
    ):
        erreurs.append("lieu")

    salaire = extrait.get("salaire")
    if salaire is not None:
        nombres = [salaire.get("min"), salaire.get("max")] if isinstance(salaire, dict) else []
        if (
            not isinstance(salaire, dict)
            or not any(isinstance(n, (int, float)) for n in nombres)
            or not all(n is None or isinstance(n, (int, float)) for n in nombres)
            or not isinstance(salaire.get("devise"), str)
            or salaire.get("periode") not in referentiel["periodes_salaire"]
        ):
            erreurs.append("salaire")

    limite = extrait.get("date_limite")
    if limite is not None and not (isinstance(limite, str) and _DATE.match(limite)):
        erreurs.append("date_limite")

    return erreurs
