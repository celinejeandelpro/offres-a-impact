"""Lit le référentiel commun (listes de valeurs fermées et définition de l'impact)."""
from __future__ import annotations

import json
from pathlib import Path

CHEMIN_REFERENTIEL = Path(__file__).resolve().parents[2] / "referentiel" / "referentiel.json"


def lire_referentiel(chemin: Path = CHEMIN_REFERENTIEL) -> dict:
    with open(chemin, encoding="utf-8") as fichier:
        return json.load(fichier)


def codes_secteurs(referentiel: dict) -> list[str]:
    return [secteur["code"] for secteur in referentiel["secteurs"]]
