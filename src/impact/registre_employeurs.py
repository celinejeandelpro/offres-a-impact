"""Registre des employeurs : un verdict par employeur, mémorisé d'un passage à l'autre.

Verdicts : « admis », « refuse », « doute », ou « cabinet » (cabinet de recrutement ou de
conseil : l'employeur final est jugé offre par offre). Les décisions de Céline priment.
"""
from __future__ import annotations

import csv
import re
import unicodedata
from datetime import date
from pathlib import Path

import yaml

COLONNES = ["cle", "nom", "verdict", "secteur", "type_structure", "motif", "origine", "date"]
VERDICTS = {"admis", "refuse", "doute", "cabinet"}
_FORMES_JURIDIQUES = {
    "sa", "sas", "sasu", "sarl", "scop", "scic", "sca", "gie", "eurl", "ltd", "inc", "llc",
    "gmbh", "plc", "corp", "corporation", "limited", "group", "groupe", "france",
}


def cle_employeur(nom: str) -> str:
    """Clé de comparaison : sans accents, casse, ponctuation ni forme juridique."""
    texte = unicodedata.normalize("NFKD", nom or "")
    texte = "".join(c for c in texte if not unicodedata.combining(c)).lower()
    mots = [m for m in re.split(r"[^a-z0-9]+", texte) if m]
    utiles = [m for m in mots if m not in _FORMES_JURIDIQUES] or mots
    return " ".join(utiles)


class RegistreEmployeurs:
    def __init__(self, chemin: Path, chemin_decisions: Path | None = None):
        self.chemin = chemin
        self.lignes: dict[str, dict] = {}
        if chemin.exists():
            with open(chemin, encoding="utf-8", newline="") as fichier:
                for ligne in csv.DictReader(fichier):
                    self.lignes[ligne["cle"]] = ligne
        self._appliquer_decisions(chemin_decisions)

    def _appliquer_decisions(self, chemin: Path | None) -> None:
        if not chemin or not chemin.exists():
            return
        with open(chemin, encoding="utf-8") as fichier:
            decisions = yaml.safe_load(fichier) or {}
        for entree in decisions.get("admis") or []:
            self.enregistrer(
                entree["nom"], "admis", entree.get("secteur", ""),
                entree.get("type_structure", ""), "Décision de Céline", origine="celine",
            )
        for nom in decisions.get("refuses") or []:
            self.enregistrer(nom, "refuse", "", "", "Décision de Céline", origine="celine")

    def chercher(self, nom: str) -> dict | None:
        return self.lignes.get(cle_employeur(nom))

    def enregistrer(self, nom, verdict, secteur, type_structure, motif, origine="claude") -> dict:
        if verdict not in VERDICTS:
            raise ValueError("verdict inconnu")
        cle = cle_employeur(nom)
        existante = self.lignes.get(cle)
        if existante and existante["origine"] == "celine" and origine != "celine":
            return existante  # la décision de Céline prime toujours
        ligne = {
            "cle": cle, "nom": nom, "verdict": verdict, "secteur": secteur or "",
            "type_structure": type_structure or "", "motif": motif or "",
            "origine": origine, "date": date.today().isoformat(),
        }
        self.lignes[cle] = ligne
        return ligne

    def ecrire(self) -> None:
        self.chemin.parent.mkdir(parents=True, exist_ok=True)
        with open(self.chemin, "w", encoding="utf-8", newline="") as fichier:
            ecrivain = csv.DictWriter(fichier, fieldnames=COLONNES)
            ecrivain.writeheader()
            for cle in sorted(self.lignes):
                ecrivain.writerow({c: self.lignes[cle].get(c, "") for c in COLONNES})

    def ecrire_a_trancher(self, chemin: Path) -> int:
        """Écrit la liste des employeurs en doute, à trancher par Céline."""
        doutes = [l for l in self.lignes.values() if l["verdict"] == "doute"]
        with open(chemin, "w", encoding="utf-8", newline="") as fichier:
            ecrivain = csv.DictWriter(fichier, fieldnames=["nom", "motif", "date"])
            ecrivain.writeheader()
            for ligne in sorted(doutes, key=lambda l: l["cle"]):
                ecrivain.writerow({c: ligne[c] for c in ("nom", "motif", "date")})
        return len(doutes)
