"""Jobgether (télétravail, international).

Une fonction `fetch_*` par source ; voir veille/sources/__init__.py pour l'ordre d'appel."""

from __future__ import annotations

import re
import time
from datetime import datetime

import requests

from veille.requete_http import HEADERS
from veille.exclusion_intitules import intitule_exclu
from veille.lecture_config import plafond
from veille.sources._commun import (
    TIMEOUT,
    job_posting_ld,
    record,
    strip_html,
)


# =============================================================================
# JOBGETHER (télétravail, international : API publique de recherche du site)
# =============================================================================
# API documentée par Jobgether pour les assistants IA (/astroapi/ai/jobs/docs),
# autorisée par son robots.txt (« Allow: /astroapi/ai/jobs.json?* »), sans
# clé. Le filtre de localisation de l'API écarte à tort des offres « Europe »
# ou « EMEA » : on récupère sans ce filtre et on garde nous-mêmes les offres
# ouvertes en France, en Europe ou partout. L'API ne donne pas la
# description : elle est lue dans le JSON-LD de la page de l'offre.
# robots.txt demande 2 s entre deux requêtes (Crawl-delay).
JOBGETHER_API = "https://jobgether.com/astroapi/ai/jobs.json"
JOBGETHER_DELAY = 2.0
JOBGETHER_MAX_PAGES = plafond("jobgether", "max_pages", 10)          # plafond de l'API (25 offres par page)
JOBGETHER_MAX_DETAILS = plafond("jobgether", "max_details", 150)       # pages d'offres lues au plus par exécution
JOBGETHER_OK_LOCATIONS = ("france", "paris", "europe", "european union", "emea", "anywhere", "worldwide")


def _jobgether_salary(text: str) -> tuple:
    m = re.match(r"\s*([\d.]+)\s*-\s*([\d.]+)\s*([A-Z]{3})", text or "")
    if not m:
        return "", "", ""
    return round(float(m.group(1))), round(float(m.group(2))), m.group(3)


def fetch_jobgether(ctx) -> list[dict]:
    source = "jobgether"
    since = ctx.since(source)
    session = requests.Session()
    cards, seen = [], set()
    for term in ctx.terms_en:
        n_term, kept = 0, 0
        try:
            for page in range(1, JOBGETHER_MAX_PAGES + 1):
                time.sleep(JOBGETHER_DELAY)
                r = session.get(JOBGETHER_API, headers=HEADERS, timeout=TIMEOUT,
                                params={"keyword": term, "sort": "date", "limit": 25, "page": page})
                r.raise_for_status()
                data = r.json()
                jobs = data.get("jobs") or []
                n_term += len(jobs)
                too_old = False
                for j in jobs:
                    posted = j.get("postedAt") or ""
                    try:
                        if datetime.fromisoformat(posted.replace("Z", "+00:00")) < since:
                            too_old = True
                            continue
                    except ValueError:
                        pass
                    oid = j.get("id")
                    if not oid or oid in seen:
                        continue
                    seen.add(oid)
                    loc = (j.get("location") or "").lower()
                    if not any(w in loc for w in JOBGETHER_OK_LOCATIONS):
                        continue
                    if intitule_exclu(j.get("title")):
                        continue
                    cards.append(j)
                    kept += 1
                if too_old or not (data.get("pagination") or {}).get("hasMore"):
                    break
            else:
                ctx.plafond(source, f"'{term}' : {JOBGETHER_MAX_PAGES} pages lues, il en restait")
        except Exception as e:
            print(f"    ⚠ Jobgether '{term}' : {e}")
            ctx.error(source, f"{type(e).__name__}: {str(e)[:150]}")
            continue
        ctx.ok(source, n_term)
        print(f"    Jobgether '{term}' → {n_term} offres lues, {kept} retenues (France, Europe ou partout)")

    offers = []
    for i, j in enumerate(cards):
        description = ""
        if i < JOBGETHER_MAX_DETAILS:
            try:
                time.sleep(JOBGETHER_DELAY)
                page = session.get(j["url"], headers=HEADERS, timeout=TIMEOUT)
                if page.ok:
                    description = strip_html(job_posting_ld(page.text).get("description"))
            except Exception as e:
                print(f"    ⚠ Jobgether détail {j.get('url')} : {e}")
        if not description:
            description = "\n".join(p for p in [
                f"Fonctions : {', '.join(j.get('jobFunctions') or [])}" if j.get("jobFunctions") else "",
                f"Expérience : {j['experience']}" if j.get("experience") else "",
            ] if p)
        mn, mx, cur = _jobgether_salary(j.get("salaryRange"))
        remote = (j.get("remote") or "").lower()
        offers.append(record(
            title=j.get("title", ""),
            recruiter=j.get("company", ""),
            location=j.get("location", ""),
            is_remote="remote" in remote,
            job_type=j.get("contractType", ""),
            min_amount=mn, max_amount=mx, currency=cur,
            date_posted=(j.get("postedAt") or "")[:10],
            description=description[:ctx.max_desc],
            job_url=j.get("url", ""),
            site="jobgether",
            recherche="paris" if ("paris" in (j.get("location") or "").lower() and "remote" not in remote) else "teletravail",
        ))
    if len(cards) > JOBGETHER_MAX_DETAILS:
        ctx.plafond(source, f"{len(cards)} offres, {JOBGETHER_MAX_DETAILS} pages de détail lues")
        print(f"    Jobgether : {len(cards) - JOBGETHER_MAX_DETAILS} offres sans description (plafond de {JOBGETHER_MAX_DETAILS} pages lues)")
    return offers
