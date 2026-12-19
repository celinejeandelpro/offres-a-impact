"""EU Remote Jobs (télétravail, fuseaux horaires européens).

Une fonction `fetch_*` par source ; voir veille/sources/__init__.py pour l'ordre d'appel."""

from __future__ import annotations

import html as html_lib
import re
import time
from datetime import datetime, timedelta, timezone

import requests
from bs4 import BeautifulSoup

from veille.requete_http import HEADERS
from veille.exclusion_intitules import intitule_exclu
from veille.lecture_config import plafond
from veille.sources._commun import (
    titre_retenu,
    PAUSE,
    TIMEOUT,
    record,
)


# =============================================================================
# EU REMOTE JOBS (télétravail, fuseaux horaires européens : WP Job Manager)
# =============================================================================
# Liste servie par jm-ajax/get_listings (WordPress + WP Job Manager), lisible
# depuis GitHub Actions. Les pages d'offre, elles, sont derrière une
# vérification anti-robots Cloudflare réservée aux navigateurs (403 depuis
# GitHub, constaté le 29/10/2026) : pas de description. On ne garde donc que
# les intitulés clairement visés (direction générale, opérations, bras droit),
# et la description est remplacée par les informations de la liste
# (catégories, expérience, régions, langues). Pas de paramètre de recherche
# (robots.txt interdit les URL de recherche) : on lit les offres par date.
EURJ_LIST = "https://euremotejobs.com/jm-ajax/get_listings/"
EURJ_MAX_PAGES = plafond("euremotejobs", "max_pages", 60)          # arrêt dès qu'une page ne contient plus d'offre récente
EURJ_OK_REGIONS = ("job_listing_region-remote-jobs-europe", "job_listing_region-remote-jobs-emea",
                   "job_listing_region-remote-jobs-worldwide", "job_listing_region-france")
EURJ_AGE_RE = re.compile(r"posted\s+(\d+)\s+(minute|hour|day|week|month|year)", re.IGNORECASE)
EURJ_UNIT_DAYS = {"minute": 0, "hour": 0, "day": 1, "week": 7, "month": 30, "year": 365}


def _eurj_age_days(text: str) -> int:
    m = EURJ_AGE_RE.search(text or "")
    return int(m.group(1)) * EURJ_UNIT_DAYS[m.group(2).lower()] if m else 0


def _eurj_terms(classes: list[str], prefix: str) -> str:
    vals = [c[len(prefix):].replace("-", " ") for c in classes if c.startswith(prefix)]
    return ", ".join(dict.fromkeys(v for v in vals if v))


def fetch_euremotejobs(ctx) -> list[dict]:
    source = "euremotejobs"
    since = ctx.since(source)
    max_age = (datetime.now(timezone.utc) - since).days + 1
    session = requests.Session()
    offers = []
    for page in range(1, EURJ_MAX_PAGES + 1):
        try:
            time.sleep(PAUSE)
            r = session.post(EURJ_LIST, headers=HEADERS, timeout=TIMEOUT,
                             data={"per_page": 50, "page": page, "orderby": "date", "order": "DESC"})
            r.raise_for_status()
            data = r.json()
        except Exception as e:
            ctx.error(source, f"liste page {page} : {e}", fatal=(page == 1))
            break
        items = BeautifulSoup(data.get("html", ""), "html.parser").select("li.job_listing")
        ctx.ok(source, len(items))
        recent = 0
        for li in items:
            date_el = li.select_one(".job_listing-date")
            age = _eurj_age_days(date_el.get_text(" ", strip=True) if date_el else "")
            if age > max_age:
                continue
            recent += 1
            classes = li.get("class", [])
            if not any(reg in classes for reg in EURJ_OK_REGIONS):
                continue
            t = li.select_one(".job_listing-title")
            title = html_lib.unescape(t.get_text(" ", strip=True)) if t else ""
            if not titre_retenu(ctx, title, "euremotejobs") or intitule_exclu(title):
                continue
            comp = li.select_one(".job_listing-company strong")
            loc = li.select_one(".job_listing-location")
            location = loc.get_text(" ", strip=True) if loc else ""
            infos = [
                ("Catégories", _eurj_terms(classes, "job_listing_category-")),
                ("Expérience", _eurj_terms(classes, "job_listing_tag-")),
                ("Contrat", _eurj_terms(classes, "job_listing_type-")),
                ("Langues", _eurj_terms(classes, "job_languages-")),
            ]
            desc = "\n".join(
                ["Description non disponible : la page de l'offre est protégée contre les robots. "
                 "Informations de la liste EU Remote Jobs :",
                 f"Télétravail ouvert à : {location}"]
                + [f"{k} : {v}" for k, v in infos if v])
            offers.append(record(
                title=title,
                recruiter=comp.get_text(" ", strip=True) if comp else "",
                location=location,
                is_remote=True,
                job_type=_eurj_terms(classes, "job_listing_type-"),
                date_posted=(datetime.now(timezone.utc) - timedelta(days=age)).date().isoformat(),
                description=desc,
                job_url=li.get("data-href") or "",
                site="euremotejobs",
                recherche="teletravail",
            ))
        if recent == 0 or page >= int(data.get("max_num_pages") or 1):
            break
    else:
        ctx.plafond(source, f"{EURJ_MAX_PAGES} pages lues, il en restait")
    print(f"    EU Remote Jobs → {len(offers)} offres retenues (intitulés de direction ou d'opérations, Europe, EMEA, France ou monde ; sans description)")
    return offers
