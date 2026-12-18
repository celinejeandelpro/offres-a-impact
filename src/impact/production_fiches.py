"""Chef d'orchestre : offres collectées -> contrôle de l'employeur -> fiches publiables.

Lit data/offres/ du dépôt privé, écrit dans data/impact/ du même dépôt.
Les journaux n'affichent que des compteurs : ce programme tourne dans un dépôt public.

    python -m impact.production_fiches --depot-prive CHEMIN [--max-appels N]
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from collections import Counter
from datetime import date
from pathlib import Path

import yaml

from .appel_claude import ClientClaude, PlafondAtteint, ReponseIllisible
from .controle_employeur import controler_employeur
from .extraction_fiche import extraire_fiche
from .garde_fou_copie import champs_copies
from .lecture_referentiel import lire_referentiel
from .normalisation_fiche import normaliser_extraction
from .registre_employeurs import RegistreEmployeurs
from .validation_fiche import valider_extraction

REGLAGES_PAR_DEFAUT = {
    "modele": "claude-haiku-5-5",
    "max_appels_par_passage": 300,
    "niveaux_servis": ["direction"],
}
COLONNES_TRAITEES = ["id", "date", "resultat"]


def identifiant_offre(offre: dict) -> str:
    return hashlib.sha1((offre.get("job_url") or "").encode("utf-8")).hexdigest()[:16]


def lire_reglages(depot: Path) -> dict:
    reglages = dict(REGLAGES_PAR_DEFAUT)
    chemin = depot / "config" / "impact.yml"
    if chemin.exists():
        with open(chemin, encoding="utf-8") as fichier:
            reglages.update(yaml.safe_load(fichier) or {})
    return reglages


def lire_offres(depot: Path) -> list[dict]:
    """Toutes les offres collectées, de la plus ancienne à la plus récente, sans doublon de lien."""
    offres, vus = [], set()
    for chemin in sorted((depot / "data" / "offres").glob("offres_*.json")):
        with open(chemin, encoding="utf-8") as fichier:
            contenu = json.load(fichier)
        for offre in contenu if isinstance(contenu, list) else contenu.get("offres", []):
            lien = offre.get("job_url")
            if lien and lien not in vus:
                vus.add(lien)
                offre["_date_collecte"] = chemin.stem[7:17]
                offres.append(offre)
    return offres


def lire_traitees(chemin: Path) -> dict[str, str]:
    if not chemin.exists():
        return {}
    with open(chemin, encoding="utf-8", newline="") as fichier:
        return {l["id"]: l["resultat"] for l in csv.DictReader(fichier)}


def _texte(valeur) -> str:
    return valeur if isinstance(valeur, str) else ""


def juger_employeur(client, referentiel, registre, offre) -> tuple[dict | None, str]:
    """Renvoie (ligne du registre de l'employeur à retenir, nom de l'employeur)."""
    annonceur = _texte(offre.get("recruiter")).strip()
    if not annonceur:
        return None, ""
    connue = registre.chercher(annonceur)
    if connue and connue["verdict"] != "cabinet":
        return connue, annonceur
    verdict = controler_employeur(client, referentiel, offre)
    if verdict["est_cabinet"]:
        registre.enregistrer(annonceur, "cabinet", "", "", "Cabinet : employeur final jugé par offre")
        final = verdict["employeur_final"]
        if not final:
            return None, annonceur
        deja = registre.chercher(final)
        if deja and deja["verdict"] != "cabinet":
            return deja, final
        annonceur = final
    ligne = registre.enregistrer(
        annonceur, verdict["verdict"], verdict["secteur"], verdict["type_structure"], verdict["motif"]
    )
    return ligne, annonceur


def construire_fiche(offre, extrait, ligne, employeur, version) -> dict:
    fiche = {
        "id": identifiant_offre(offre),
        "lien": offre.get("job_url"),
        "source": _texte(offre.get("site")),
        "date_publication": _texte(offre.get("date_posted"))[:10] or None,
        "date_collecte": offre.get("_date_collecte"),
        "statut": "ouverte",
        "version_referentiel": version,
        "intitule": _texte(offre.get("title")),
        "employeur": employeur,
        "secteur": ligne["secteur"],
        "type_structure": ligne["type_structure"],
    }
    fiche.update(extrait)
    if fiche.get("secteur_secondaire") == fiche["secteur"]:
        fiche["secteur_secondaire"] = None
    return fiche


MIN_CARACTERES_ANNONCE = 200
# Noms de champs seulement, jamais de contenu : ce diagnostic part dans un journal public.
DIAGNOSTIC = {"champs_corriges": Counter(), "champs_invalides": Counter(), "reponses_illisibles": 0}


def traiter_offre(client, referentiel, registre, reglages, offre) -> tuple[str, dict | None]:
    if len(_texte(offre.get("description"))) < MIN_CARACTERES_ANNONCE:
        return "sans-annonce", None  # rien à lire : ni contrôle ni fiche, aucun appel
    ligne, employeur = juger_employeur(client, referentiel, registre, offre)
    if ligne is None or ligne["verdict"] == "doute":
        return "doute", None
    if ligne["verdict"] != "admis":
        return "refuse", None
    extrait, corriges = normaliser_extraction(
        extraire_fiche(client, referentiel, offre, employeur), referentiel
    )
    DIAGNOSTIC["champs_corriges"].update(corriges)
    invalides = valider_extraction(extrait, referentiel)
    if invalides:
        DIAGNOSTIC["champs_invalides"].update(invalides)
        return "invalide", None
    if extrait["niveau"] not in reglages["niveaux_servis"]:
        return "hors-niveau", None
    champs = set(referentiel_champs_extraction())
    extrait = {c: extrait[c] for c in champs}
    fiche = construire_fiche(offre, extrait, ligne, employeur, referentiel["version"])
    if champs_copies(fiche, _texte(offre.get("description"))):
        return "copie", None
    return "fiche", fiche


def referentiel_champs_extraction() -> list[str]:
    return [
        "famille_poste", "niveau", "rattachement", "perimetre", "adjoint", "equipe", "missions",
        "competences", "resume", "experience_min_ans", "diplome", "langues", "deplacements",
        "employeur_activite", "secteur_secondaire", "labels", "taille", "lieu", "teletravail",
        "teletravail_france", "salaire", "contrat", "temps_travail", "date_limite",
    ]


def produire(depot: Path, client, referentiel: dict, reglages: dict, aujourd_hui: str) -> dict:
    dossier = depot / "data" / "impact"
    (dossier / "fiches").mkdir(parents=True, exist_ok=True)
    registre = RegistreEmployeurs(
        dossier / "employeurs.csv", depot / "config" / "employeurs-decides.yml"
    )
    chemin_traitees = dossier / "offres_traitees.csv"
    traitees = lire_traitees(chemin_traitees)
    a_traiter = [o for o in lire_offres(depot) if identifiant_offre(o) not in traitees]

    for cle in ("champs_corriges", "champs_invalides"):
        DIAGNOSTIC[cle].clear()
    DIAGNOSTIC["reponses_illisibles"] = 0
    compteurs: Counter = Counter()
    fiches: list[dict] = []
    nouvelles: list[dict] = []
    ignorees = 0
    for offre in a_traiter:
        try:
            resultat, fiche = traiter_offre(client, referentiel, registre, reglages, offre)
        except PlafondAtteint:
            compteurs["reportees"] = len(a_traiter) - len(nouvelles) - ignorees
            break
        except ReponseIllisible:
            # Panne de lecture, pas un jugement : l'offre n'est pas marquée, elle sera reprise.
            DIAGNOSTIC["reponses_illisibles"] += 1
            compteurs["illisible"] += 1
            ignorees += 1
            continue
        compteurs[resultat] += 1
        nouvelles.append({"id": identifiant_offre(offre), "date": aujourd_hui, "resultat": resultat})
        if fiche:
            fiches.append(fiche)

    registre.ecrire()
    doutes = registre.ecrire_a_trancher(dossier / "a-trancher.csv")

    if fiches:
        chemin_fiches = dossier / "fiches" / f"fiches_{aujourd_hui}.json"
        existantes = []
        if chemin_fiches.exists():
            with open(chemin_fiches, encoding="utf-8") as fichier:
                existantes = json.load(fichier)
        with open(chemin_fiches, "w", encoding="utf-8") as fichier:
            json.dump(existantes + fiches, fichier, ensure_ascii=False, indent=1)

    ecrire_entete = not chemin_traitees.exists()
    with open(chemin_traitees, "a", encoding="utf-8", newline="") as fichier:
        ecrivain = csv.DictWriter(fichier, fieldnames=COLONNES_TRAITEES)
        if ecrire_entete:
            ecrivain.writeheader()
        ecrivain.writerows(nouvelles)

    bilan = {
        "date": aujourd_hui,
        "offres_a_traiter": len(a_traiter),
        "resultats": dict(compteurs),
        "employeurs_en_doute": doutes,
        "appels_claude": client.appels,
        "jetons_entree": client.jetons_entree,
        "jetons_sortie": client.jetons_sortie,
        "jetons_lus_en_cache": getattr(client, "jetons_cache", 0),
        "modele": reglages["modele"],
        "champs_corriges": dict(DIAGNOSTIC["champs_corriges"]),
        "champs_invalides": dict(DIAGNOSTIC["champs_invalides"]),
        "reponses_illisibles": DIAGNOSTIC["reponses_illisibles"],
        "fins_de_reponse": dict(getattr(client, "fins", {})),
    }
    with open(dossier / "bilan_dernier_passage.json", "w", encoding="utf-8") as fichier:
        json.dump(bilan, fichier, ensure_ascii=False, indent=1)
    return bilan


def main(arguments: list[str] | None = None) -> int:
    analyseur = argparse.ArgumentParser(description="Produit les fiches « Offres à impact ».")
    analyseur.add_argument("--depot-prive", required=True, type=Path)
    analyseur.add_argument("--max-appels", type=int, default=None)
    options = analyseur.parse_args(arguments)

    reglages = lire_reglages(options.depot_prive)
    if options.max_appels is not None:
        reglages["max_appels_par_passage"] = options.max_appels
    client = ClientClaude(reglages["modele"], reglages["max_appels_par_passage"])
    if not client.cle_api:
        print("ÉCHEC : secret ANTHROPIC_API_KEY absent.")
        return 1
    bilan = produire(
        options.depot_prive, client, lire_referentiel(), reglages, date.today().isoformat()
    )
    print(json.dumps(bilan, ensure_ascii=False, indent=1))  # compteurs seulement
    return 0


if __name__ == "__main__":
    sys.exit(main())
