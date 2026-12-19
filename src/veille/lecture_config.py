"""Configuration de la veille : réglages lus dans `config/` et chemins des données.

Les réglages (mots-clés, exclusions, sources actives, seuils d'alerte) sont dans
les fichiers YAML du dossier `config/` à la racine du dépôt : les modifier ne
demande aucune connaissance de Python. Ce module les lit une seule fois.

Les chemins des données (`data/`) sont relatifs au dossier de travail : le
programme se lance depuis la racine du dépôt (comme le fait le workflow GitHub).
Variables d'environnement facultatives :
  - VEILLE_DONNEES = dossier des données à utiliser à la place de `data/` (outil public : un
    dossier du dépôt privé, les offres collectées ne devant pas figurer dans ce dépôt public) ;
  - VEILLE_CONFIG = dossier de configuration à utiliser à la place de `config/` (tests, essais) ;
  - VEILLE_SOURCES = seules sources à interroger sur ce passage (virgules), ex. « linkedin » ;
  - VEILLE_SOURCES_EXCLUES = sources à ne pas interroger sur ce passage, ex. « linkedin » ;
  - VEILLE_LOT = « k/n » : lot de mots-clés interrogé par JobSpy sur ce passage (la recherche
    n° i est gardée si i modulo n vaut k-1). Sert à la collecte LinkedIn, faite à part en deux
    lots (workflow collecte-linkedin.yml) : LinkedIn bloque au-delà d'un certain nombre de
    recherches par passage. Le filtre de titre garde, lui, tous les mots-clés.
Sans ces variables : collecte complète, toutes sources actives et tous les mots-clés.
"""

from __future__ import annotations

import os
from pathlib import Path

import yaml

RACINE_DEPOT = Path(__file__).resolve().parents[2]
CONFIG_DIR = Path(os.environ.get("VEILLE_CONFIG") or RACINE_DEPOT / "config")

# --- Chemins des données (relatifs au dossier de travail) ---------------------
DATA_DIR = Path(os.environ.get("VEILLE_DONNEES") or "data")
OFFRES_DIR = DATA_DIR / "offres"                       # offres collectées : offres_AAAA-MM-JJ[_HHMM].json
ETAT_DIR = DATA_DIR / "etat"                           # état de la collecte
DERNIER_SUCCES_FILE = ETAT_DIR / "dernier_succes_par_source.json"
NOTATION_DIR = DATA_DIR / "notation"                   # tenu par la notation (tâche Claude)
FICHIERS_NOTES_FILE = NOTATION_DIR / "fichiers_notes.json"
JOURNAUX_DIR = NOTATION_DIR / "journaux"               # journal_AAAA-MM.csv
REFERENCES_DIR = NOTATION_DIR / "references"           # offres déjà présentes dans Notion avant la veille
OFFRES_NOTION_CONNUES_FILE = REFERENCES_DIR / "offres_notion_au_2026-10-21.csv"
OFFRES_PREFIXE = "offres_"                             # début du nom des fichiers d'offres


def _lire(nom: str) -> dict:
    chemin = CONFIG_DIR / nom
    try:
        with open(chemin, encoding="utf-8") as f:
            data = yaml.safe_load(f)
    except (OSError, yaml.YAMLError) as e:
        raise SystemExit(f"Configuration illisible : {chemin} ({e})")
    if not isinstance(data, dict):
        raise SystemExit(f"Configuration vide ou mal formée : {chemin}")
    return data


_SOURCES = _lire("sources.yml")
_RECHERCHES = _lire("mots-recherches.yml")
_EXCLUSIONS = _lire("mots-exclus.yml")

# --- Recherches : [{"term": ..., "ft": True si terme français}, ...] -----------
RECHERCHES: list[dict] = [
    {"term": str(r["terme"]), "ft": r.get("langue", "fr") == "fr"}
    for r in _RECHERCHES["recherches"]
]

# --- Pré-tri -------------------------------------------------------------------
PRE_TRI_MOTIFS_TITRE: list[str] = [str(m) for m in _EXCLUSIONS["motifs_titre"]]
PRE_TRI_EXPRESSIONS: list[str] = [str(e) for e in (_EXCLUSIONS.get("expressions") or [])]
PRE_TRI_CONSULTANTS: bool = bool(_EXCLUSIONS.get("exclure_consultants", True))

# --- Sources actives -----------------------------------------------------------
_ACTIVES = {cle: bool((v or {}).get("actif", True)) for cle, v in _SOURCES["sources"].items()}


def _liste_env(nom: str) -> set[str]:
    return {x.strip() for x in os.environ.get(nom, "").split(",") if x.strip()}


SOURCES_SEULES: set[str] = _liste_env("VEILLE_SOURCES")          # vide : toutes les sources actives
SOURCES_EXCLUES: set[str] = _liste_env("VEILLE_SOURCES_EXCLUES")


def _lire_lot() -> tuple[int, int] | None:
    valeur = os.environ.get("VEILLE_LOT", "").strip()
    if not valeur:
        return None
    try:
        k, n = (int(x) for x in valeur.split("/"))
    except ValueError:
        raise SystemExit(f"VEILLE_LOT mal formé : {valeur!r} (attendu « k/n », ex. 1/2)")
    if not 1 <= k <= n:
        raise SystemExit(f"VEILLE_LOT hors limites : {valeur!r}")
    return k, n


LOT: tuple[int, int] | None = _lire_lot()


def source_active(cle: str) -> bool:
    """Vrai si la source est activée dans config/sources.yml (absente = active) et retenue
    pour ce passage (VEILLE_SOURCES, VEILLE_SOURCES_EXCLUES)."""
    if not _ACTIVES.get(cle, True):
        return False
    if SOURCES_SEULES and cle not in SOURCES_SEULES:
        return False
    return cle not in SOURCES_EXCLUES


def recherches_du_lot(recherches: list[dict]) -> list[dict]:
    """Recherches interrogées par JobSpy sur ce passage : toutes, ou le lot VEILLE_LOT."""
    if LOT is None:
        return list(recherches)
    k, n = LOT
    return [r for i, r in enumerate(recherches) if i % n == k - 1]


def cle_etat(source: str) -> str:
    """Clé de la source dans dernier_succes_par_source.json : chaque lot a sa propre date de
    dernier succès, sinon le 1er lot ferait sauter au 2e la période qu'il n'a pas encore couverte."""
    return f"{source}_lot{LOT[0]}" if LOT else source


# Bilan du passage : un fichier par type de passage, pour que la collecte LinkedIn n'écrase pas
# le bilan de la collecte principale (bilan_dernier_passage_linkedin-lot1.json…).
SUFFIXE_PASSAGE = ("_" + "-".join(sorted(SOURCES_SEULES)) if SOURCES_SEULES else "") + (f"-lot{LOT[0]}" if LOT else "")
BILAN_FILE = ETAT_DIR / f"bilan_dernier_passage{SUFFIXE_PASSAGE}.json"   # bilan du dernier run, par source


# --- Alertes -------------------------------------------------------------------
ALERTE_NB_SOURCES: int = int(_SOURCES["alertes"]["nb_sources_en_echec"])
ALERTE_PANNE_HEURES: float = float(_SOURCES["alertes"]["panne_heures"])
ALERTE_BLOCAGE_HEURES: float = float(_SOURCES["alertes"].get("blocage_heures", 48))
ALERTE_BLOCAGE_PART: float = float(_SOURCES["alertes"].get("blocage_part", 0.5))

# --- Collecte ------------------------------------------------------------------
_COLLECTE = _SOURCES["collecte"]
FENETRE_DEDOUBLONNAGE_JOURS: int = int(_COLLECTE["fenetre_dedoublonnage_jours"])
CHEVAUCHEMENT_HEURES: float = float(_COLLECTE["chevauchement_heures"])
FENETRE_DEFAUT_JOURS: int = int(_COLLECTE["fenetre_defaut_jours"])
MAX_DESCRIPTION_CARACTERES: int = int(_COLLECTE["max_description_caracteres"])

# --- JobSpy (Indeed, LinkedIn) -------------------------------------------------
_JOBSPY = _SOURCES["jobspy"]
ZONE_PARIS: str = str(_JOBSPY["zone_paris"])
ZONE_TELETRAVAIL: str = str(_JOBSPY.get("zone_teletravail") or "")   # vide : un seul passage
# Collecte sur la France entière (outil public) : chaque source cherche sans limite de zone.
ZONE_NATIONALE: bool = bool(_SOURCES["collecte"].get("zone_nationale", False))
LINKEDIN_PAUSE_SECONDES: tuple[float, float] = tuple(float(x) for x in _JOBSPY.get("linkedin_pause_secondes", [5, 10]))
LINKEDIN_ATTENTE_REPRISE_SECONDES: float = float(_JOBSPY.get("linkedin_attente_reprise_secondes", 60))
LINKEDIN_BUDGET_REPRISES_MINUTES: float = float(_JOBSPY.get("linkedin_budget_reprises_minutes", 15))
LINKEDIN_ATTENTE_FICHE_SECONDES: tuple[float, float] = tuple(float(x) for x in _JOBSPY.get("linkedin_attente_fiche_secondes", [5, 10]))
LINKEDIN_REPRISES_FICHES_MAX: int = int(_JOBSPY.get("linkedin_reprises_fiches_max", 60))


# --- Plafonds de volume par source (config/sources.yml, section « plafonds ») ----
_PLAFONDS = _SOURCES.get("plafonds") or {}


def plafond(cle: str, nom: str, defaut: int) -> int:
    """Plafond `nom` de la source `cle` (pages lues, résultats par recherche…)."""
    return int((_PLAFONDS.get(cle) or {}).get(nom, defaut))
