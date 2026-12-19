"""Indeed et LinkedIn, via la bibliothèque JobSpy (https://github.com/Bunsly/JobSpy).

Contrairement aux autres fichiers de ce dossier, `fetch_jobspy` ne renvoie pas une liste
d'offres mais des tableaux pandas (un par appel) que la collecte assemble et met au format
standard : les deux sites passent par les mêmes réglages et la même gestion d'erreur.

On appelle JobSpy UN SITE À LA FOIS (et non `site_name=["indeed", "linkedin"]`) : si l'un
lève une exception (anti-bot, captcha…), l'autre continue."""

from __future__ import annotations

import math
import random
import threading
import time
from datetime import datetime, timezone

import pandas as pd
from jobspy import scrape_jobs
from jobspy.linkedin import LinkedIn

from veille import lecture_config as reglages
from veille.lecture_config import plafond
from veille.filtrage_titres import titre_correspond

# Sites interrogés, activables dans config/sources.yml.
SITES = [s for s in ("indeed", "linkedin") if reglages.source_active(s)]

# Paramètres communs envoyés à JobSpy pour chaque appel.
COMMON_CONFIG = {
    "location": reglages.ZONE_PARIS,                      # zone de recherche (config/sources.yml)
    "country_indeed": "France",            # oriente Indeed sur le bon TLD (indeed.fr)
    "description_format": "markdown",      # plus propre à parser que du HTML brut
    "linkedin_fetch_description": True,    # LinkedIn renvoie une liste sans description : un appel de plus par offre
}

# Deuxième passage : offres 100 % télétravail, partout en France.
# Le passage principal est limité à « Paris, France » : il rate les postes en télétravail
# complet rattachés à un siège en région.
#   - Indeed : `is_remote=True` filtre sur « télétravail complet » (exclut l'hybride).
#   - LinkedIn : JobSpy ignore `is_remote` ; on ajoute nous-mêmes le paramètre de recherche
#     LinkedIn f_WT=2 (« À distance ») avec le correctif ci-dessous.
REMOTE_CONFIG = {
    "location": reglages.ZONE_TELETRAVAIL,
    "is_remote": True,
}

# Passages par mot-clé : zone principale, puis télétravail si une zone de télétravail est réglée.
# Collecte nationale : un seul passage, la zone principale étant la France entière.
PASSAGES = [("France" if reglages.ZONE_NATIONALE else "Paris", {})]
if reglages.ZONE_TELETRAVAIL:
    PASSAGES.append(("télétravail", REMOTE_CONFIG))

_original_linkedin_search_params = LinkedIn._search_params


def _linkedin_search_params_with_remote(self) -> dict:
    """Ajoute f_WT=2 (télétravail) aux paramètres LinkedIn quand is_remote=True."""
    params = _original_linkedin_search_params(self)
    if self.scraper_input.is_remote:
        params["f_WT"] = "2"
    return params


LinkedIn._search_params = _linkedin_search_params_with_remote

# LinkedIn : ne télécharger la description que des offres dont l'intitulé correspond à un mot-clé.
# JobSpy ouvre la page de CHAQUE offre de la liste pour en lire la description (une requête par
# offre) ; or la collecte écarte ensuite, d'après l'intitulé, la plupart d'entre elles. On saute donc
# cette requête pour les autres. Les offres sautées sont de toute façon écartées par le filtre de
# titre de collecte_quotidienne.py (même règle, mêmes mots-clés) : elles n'arrivent jamais à la notation.
_MOTS_CLES: list[str] = []          # renseigné par fetch_jobspy
_etat = threading.local()           # JobSpy lit les offres en parallèle : l'indicateur est propre à chaque fil

_original_process_job = LinkedIn._process_job
_original_fetch_details = LinkedIn._fetch_details


def _process_job_sans_detail_hors_titre(self, job_card, job_id):
    """Repère l'intitulé sur la carte de l'offre et mémorise s'il faut ouvrir la page de l'offre."""
    tag = job_card.find("h3", class_="base-search-card__title")
    titre = tag.get_text(strip=True) if tag is not None else ""
    _etat.sauter = bool(_MOTS_CLES) and not titre_correspond(titre, _MOTS_CLES)
    try:
        return _original_process_job(self, job_card, job_id)
    finally:
        _etat.sauter = False


# Pages d'offre LinkedIn : une même offre est souvent trouvée par plusieurs recherches (« directeur
# général », « directrice générale », « DG »…) et JobSpy rouvrait sa page à chaque fois (3 à 4 fois
# par offre, constat du 02/12/2026). Les pages lues sont donc gardées en mémoire pendant le run.
# Une page refusée (code 429) est relancée une fois après une courte attente (dans la limite de
# LINKEDIN_REPRISES_FICHES_MAX par run) ; une offre n'est jamais demandée plus de 2 fois. Si elle
# reste refusée, elle est gardée sans description et comptée au bilan (une fois par offre).
_verrou_fiches = threading.Lock()
_fiches_lues: dict[str, dict] = {}        # job_id -> détails lus avec succès
_fiches_tentatives: dict[str, int] = {}   # job_id -> nombre de demandes de la page
_fiches_refusees = {"n": 0, "reprises": 0, "evitees": 0}
_MAX_TENTATIVES_FICHE = 2


def _reinitialiser_fiches() -> None:
    with _verrou_fiches:
        _fiches_lues.clear()
        _fiches_tentatives.clear()
        _fiches_refusees.update(n=0, reprises=0, evitees=0)


def _demander_fiche(self, job_id):
    with _verrou_fiches:
        _fiches_tentatives[job_id] = _fiches_tentatives.get(job_id, 0) + 1
    return _original_fetch_details(self, job_id)


def _fetch_details_si_titre_retenu(self, job_id):
    if getattr(_etat, "sauter", False):
        return {}
    with _verrou_fiches:
        if job_id in _fiches_lues:
            _fiches_refusees["evitees"] += 1
            return _fiches_lues[job_id]
        deja = _fiches_tentatives.get(job_id, 0)
        if deja >= _MAX_TENTATIVES_FICHE:
            _fiches_refusees["evitees"] += 1
            return {}
    details = _demander_fiche(self, job_id)
    if not details and deja == 0:
        with _verrou_fiches:
            reprise = _fiches_refusees["reprises"] < reglages.LINKEDIN_REPRISES_FICHES_MAX
            if reprise:
                _fiches_refusees["reprises"] += 1
        if reprise:
            time.sleep(random.uniform(*reglages.LINKEDIN_ATTENTE_FICHE_SECONDES))
            details = _demander_fiche(self, job_id)
    with _verrou_fiches:
        if details:
            _fiches_lues[job_id] = details
        _fiches_refusees["n"] = sum(1 for j in _fiches_tentatives if j not in _fiches_lues)
    return details


LinkedIn._process_job = _process_job_sans_detail_hors_titre
LinkedIn._fetch_details = _fetch_details_si_titre_retenu


def _erreur_blocage(df: pd.DataFrame, site: str) -> str:
    """Message d'erreur de JobSpy pour ce site si la recherche a été coupée par un blocage
    (codes 403 / 429, page inattendue), sinon "". JobSpy n'élève pas d'exception dans ce cas :
    il renvoie les offres déjà lues et range l'erreur dans df.attrs["errors"]."""
    erreur = str(((getattr(df, "attrs", None) or {}).get("errors") or {}).get(site) or "")
    return erreur if any(m in erreur for m in ("429", "403", "blocked", "unexpected page")) else ""


def _fusion(df1: pd.DataFrame, df2: pd.DataFrame) -> pd.DataFrame:
    """Réunit le résultat d'une recherche bloquée et celui de sa reprise, sans doublon."""
    df = pd.concat([d for d in (df1, df2) if len(d)], ignore_index=True) if len(df1) or len(df2) else df2
    if "job_url" in df.columns:
        df = df.drop_duplicates(subset=["job_url"], keep="first")
    return df


def fetch_jobspy(ctx) -> list[pd.DataFrame]:
    """Scrape JobSpy site par site, mot-clé par mot-clé (Paris, puis télétravail en France).

    Les tableaux non vides sont accumulés ; une erreur est enregistrée au bilan
    sans interrompre le reste. `hours_old` est calculé site par site : temps écoulé
    depuis le dernier succès du site (marge de chevauchement comprise), arrondi au-dessus,
    minimum 1 h (0 désactiverait le filtre côté API)."""
    all_dfs: list[pd.DataFrame] = []
    _MOTS_CLES[:] = [e["term"] for e in ctx.searches]

    hours_old_by_site = {}
    for site in SITES:
        delta_hours = (datetime.now(timezone.utc) - ctx.since(site)).total_seconds() / 3600
        hours_old_by_site[site] = max(1, math.ceil(delta_hours))
        print(f"  JobSpy {site} : hours_old = {hours_old_by_site[site]}h (depuis son dernier succès, marge comprise)")

    resultats = {site: plafond(site, "resultats_par_recherche", 20) for site in SITES}
    budget_reprises = reglages.LINKEDIN_BUDGET_REPRISES_MINUTES * 60   # secondes d'attente disponibles
    premiere_linkedin = True
    _reinitialiser_fiches()

    # Passage par lot (VEILLE_LOT) : seule une partie des mots-clés est interrogée.
    for entry in reglages.recherches_du_lot(ctx.searches):
        term = entry["term"]
        for site in SITES:
            for scope, extra in PASSAGES:
                recherche = {"télétravail": "teletravail", "Paris": "paris"}.get(scope, "france")
                parametres = {
                    **COMMON_CONFIG,
                    "hours_old": hours_old_by_site[site],
                    **extra,
                    "results_wanted": resultats[site],   # plafond par site (config/sources.yml)
                    "site_name": [site],        # JobSpy attend une liste, même pour un seul site
                    "search_term": term,
                }
                label = f"{site} / {scope} / '{term}'"
                try:
                    if site == "linkedin":
                        # LinkedIn bloque les requêtes trop rapprochées : pause entre deux recherches.
                        if not premiere_linkedin:
                            time.sleep(random.uniform(*reglages.LINKEDIN_PAUSE_SECONDES))
                        premiere_linkedin = False
                    df = scrape_jobs(**parametres)
                    blocage = _erreur_blocage(df, site) if site == "linkedin" else ""
                    if blocage and budget_reprises >= reglages.LINKEDIN_ATTENTE_REPRISE_SECONDES:
                        # Recherche coupée par un blocage : une seule reprise après une attente.
                        print(f"  ↻ {label} → bloquée après {len(df)} offres ({blocage[:60]}), reprise dans "
                              f"{reglages.LINKEDIN_ATTENTE_REPRISE_SECONDES:.0f} s")
                        time.sleep(reglages.LINKEDIN_ATTENTE_REPRISE_SECONDES)
                        budget_reprises -= reglages.LINKEDIN_ATTENTE_REPRISE_SECONDES
                        stats = getattr(ctx, "stats", None)
                        if stats is not None:
                            stats(site)["reprises"] += 1
                        df2 = scrape_jobs(**parametres)
                        blocage = _erreur_blocage(df2, site)
                        df = _fusion(df, df2)
                    if blocage:
                        print(f"  ⛔ {label} → bloquée par {site} ({blocage[:60]}), {len(df)} offres reçues")
                        ctx.bloque(site, len(df), f"recherche bloquée : {blocage[:120]}")
                    else:
                        ctx.ok(site, len(df))
                    if len(df) >= resultats[site]:
                        ctx.plafond(site, f"'{term}' ({scope}) : {len(df)} résultats")
                    if len(df) > 0:
                        df["recherche"] = recherche
                        print(f"  ✓ {label} → {len(df)} offres")
                        all_dfs.append(df)
                    else:
                        print(f"  · {label} → 0 offres")
                except Exception as e:
                    # Exception courte : les traces complètes brouillent les logs sans aider en CI.
                    print(f"  ✗ {label} → {type(e).__name__}: {str(e)[:80]}")
                    ctx.error(site, f"{type(e).__name__}: {str(e)[:150]}")
    if "linkedin" in SITES and _fiches_refusees["n"]:
        stats = getattr(ctx, "stats", None)
        if stats is not None:
            stats("linkedin")["descriptions_refusees"] += _fiches_refusees["n"]
        print(f"  ⚠ LinkedIn : {_fiches_refusees['n']} offres sans description (page refusée)")
    if "linkedin" in SITES:
        print(f"  LinkedIn : {len(_fiches_lues)} pages d'offre lues, {_fiches_refusees['evitees']} lectures évitées "
              f"(offre déjà vue par une autre recherche)")
    return all_dfs
