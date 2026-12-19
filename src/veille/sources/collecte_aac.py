"""Animal Advocacy Careers (protection animale, alimentation végétale).

Une fonction `fetch_*` par source ; voir veille/sources/__init__.py pour l'ordre d'appel."""

from __future__ import annotations

import html as html_lib
import time

import requests
from bs4 import BeautifulSoup

from veille.requete_http import HEADERS
from veille.exclusion_intitules import intitule_exclu
from veille.lecture_config import plafond
from veille.sources._commun import (
    titre_retenu,
    PAUSE,
    TIMEOUT,
    get,
    job_posting_ld,
    ld_salary,
    record,
    strip_html,
)


# =============================================================================
# ANIMAL ADVOCACY CAREERS (protection animale, alimentation végétale)
# =============================================================================
# WordPress + WP Job Manager : la liste est servie par jm-ajax/get_listings,
# le détail de chaque offre porte un bloc JSON-LD JobPosting.
AAC_LIST = "https://animaladvocacycareers.org/jm-ajax/get_listings/"
AAC_MAX_PAGES = plafond("aac", "max_pages", 3)
AAC_OK_LOCATIONS = ("remote", "global", "worldwide", "europe", "france", "international", "anywhere", "emea")
AAC_SKIP_LEVELS = ("job_filter-entry-level", "job_filter-internship", "job_type-volunteer", "job_type-internship")


def fetch_aac(ctx) -> list[dict]:
    source = "aac"
    since = ctx.since(source).date().isoformat()
    session = requests.Session()
    cards = []
    for page in range(1, AAC_MAX_PAGES + 1):
        try:
            # Paramètres en POST : « page » en GET est intercepté par WordPress (404).
            time.sleep(PAUSE)
            r = session.post(AAC_LIST, headers=HEADERS, timeout=TIMEOUT,
                             data={"per_page": 100, "page": page, "orderby": "date", "order": "DESC"})
            r.raise_for_status()
            data = r.json()
        except Exception as e:
            ctx.error(source, f"liste page {page} : {e}", fatal=(page == 1))
            break
        soup = BeautifulSoup(data.get("html", ""), "html.parser")
        items = soup.select("li.job_listing")
        ctx.ok(source, len(items))
        recent = 0
        for li in items:
            cls = " ".join(li.get("class", []))
            if "week_posted-this-week" in cls or "week_posted-last-week" in cls:
                recent += 1
            elif "week_posted-" in cls:
                continue                      # plus ancien que la semaine dernière
            if any(s in cls for s in AAC_SKIP_LEVELS):
                continue
            a = li.select_one(".job-card_title a")
            loc = li.select_one(".job-card_location")
            img = li.select_one("img.company_logo")
            location = loc.get_text(" ", strip=True) if loc else ""
            if not any(w in location.lower() for w in AAC_OK_LOCATIONS):
                continue
            if not a or intitule_exclu(a.get_text(" ", strip=True)) or not titre_retenu(ctx, a.get_text(" ", strip=True), "aac"):
                continue
            cards.append({"title": a.get_text(" ", strip=True), "url": a["href"], "location": location,
                          "recruiter": img.get("alt", "") if img else ""})
        if recent == 0 or page >= int(data.get("max_num_pages") or 1):
            break
    else:
        ctx.plafond(source, f"{AAC_MAX_PAGES} pages lues, il en restait")
    offers = []
    for c in cards:
        try:
            d = get(session, c["url"])
            ld = job_posting_ld(d.text) if d.status_code == 200 else {}
        except Exception as e:
            ctx.error(source, f"détail : {e}")
            ld = {}
        day = (ld.get("datePosted") or "")[:10]
        if day and day < since:
            continue
        org = ld.get("hiringOrganization") or {}
        mn, mx, cur = ld_salary(ld)
        offers.append(record(
            title=html_lib.unescape(c["title"]),
            recruiter=(org.get("name") if isinstance(org, dict) else "") or c["recruiter"],
            location=c["location"],
            is_remote="remote" in c["location"].lower() or ld.get("jobLocationType") == "TELECOMMUTE",
            job_type=ld.get("employmentType", "") if isinstance(ld.get("employmentType"), str) else "",
            min_amount=mn, max_amount=mx, currency=cur,
            date_posted=day,
            description=strip_html(ld.get("description")),
            job_url=c["url"],
            site="animal_advocacy_careers",
            recherche="teletravail",
        ))
    print(f"    Animal Advocacy Careers → {len(offers)} offres (hors débutant, France/Europe/télétravail)")
    return offers
