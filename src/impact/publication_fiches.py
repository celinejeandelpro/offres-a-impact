"""Prépare ce que sert le connecteur : les fiches des 30 derniers jours et le référentiel.

Écrit deux fichiers dans le dossier du connecteur, embarqués à son déploiement. Ils ne sont
jamais enregistrés dans ce dépôt public : seul le flux de production les génère.

    python -m impact.publication_fiches --depot-prive CHEMIN --sortie connecteur/donnees
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date, timedelta
from pathlib import Path

from .lecture_referentiel import lire_referentiel

JOURS_SERVIS = 30
VERSION_APPLICATION = "0.1.0"


def fiches_a_servir(depot: Path, aujourd_hui: date, jours: int = JOURS_SERVIS) -> list[dict]:
    """Fiches collectées depuis moins de `jours` jours, les plus récentes d'abord, sans doublon."""
    limite = (aujourd_hui - timedelta(days=jours)).isoformat()
    parmi: dict[str, dict] = {}
    for chemin in sorted((depot / "data" / "impact" / "fiches").glob("fiches_*.json")):
        with open(chemin, encoding="utf-8") as fichier:
            for fiche in json.load(fichier):
                if (fiche.get("date_collecte") or "") >= limite:
                    parmi[fiche["id"]] = fiche
    return sorted(parmi.values(), key=lambda f: (f.get("date_collecte") or "", f["id"]), reverse=True)


def referentiel_servi(referentiel: dict, aujourd_hui: date) -> dict:
    return {
        **referentiel,
        "version_referentiel": referentiel["version"],
        "version_application": VERSION_APPLICATION,
        "date_publication": aujourd_hui.isoformat(),
        "jours_servis": JOURS_SERVIS,
    }


def publier(depot: Path, sortie: Path, aujourd_hui: date) -> dict:
    fiches = fiches_a_servir(depot, aujourd_hui)
    sortie.mkdir(parents=True, exist_ok=True)
    with open(sortie / "fiches.json", "w", encoding="utf-8") as fichier:
        json.dump(fiches, fichier, ensure_ascii=False)
    with open(sortie / "referentiel.json", "w", encoding="utf-8") as fichier:
        json.dump(referentiel_servi(lire_referentiel(), aujourd_hui), fichier, ensure_ascii=False)
    return {"fiches_servies": len(fiches), "jours_servis": JOURS_SERVIS}


def main(arguments: list[str] | None = None) -> int:
    analyseur = argparse.ArgumentParser(description="Prépare les fiches servies par le connecteur.")
    analyseur.add_argument("--depot-prive", required=True, type=Path)
    analyseur.add_argument("--sortie", required=True, type=Path)
    options = analyseur.parse_args(arguments)
    print(json.dumps(publier(options.depot_prive, options.sortie, date.today()), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
