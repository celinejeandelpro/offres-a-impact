"""4dayweek.io (semaine de 4 jours, télétravail).

Une fonction `fetch_*` par source ; voir veille/sources/__init__.py pour l'ordre d'appel."""

from __future__ import annotations

import time
from datetime import datetime, timezone

import requests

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
# 4DAYWEEK.IO (semaine de 4 jours, horaires réduits, télétravail : API publique v2)
# =============================================================================
# API publique documentée (https://4dayweek.io/developers), autorisée par
# robots.txt (« Allow: /api/v2 »), sans clé ; le site demande seulement un
# lien vers 4dayweek.io. Le filtre `country=France` renvoie les offres situées
# en France ou ouvertes en télétravail depuis la France. Une offre peut mettre
# jusqu'à 48 h à devenir publique : on interroge avec 3 jours de marge, le
# dédoublonnage historique écarte les offres déjà vues.
FDW_API = "https://4dayweek.io/api/v2/jobs"
FDW_SKIP_CATEGORIES = ("engineering", "devops", "security", "design", "data")
FDW_MAX_PAGES = plafond("4dayweek", "max_pages", 10)
FDW_SCHEDULES = {
    "4_day_week": "semaine de 4 jours à salaire plein",
    "compressed_week": "semaine compressée (4 × 10 h)",
    "9_day_fortnight": "9 jours sur 14",
    "rotating_4_day": "semaine de 4 jours en rotation",
    "4_day_week_pro_rata": "semaine de 4 jours au prorata",
}


def fetch_4dayweek(ctx) -> list[dict]:
    source = "4dayweek"
    since = ctx.since(source)
    days = max(1, (datetime.now(timezone.utc) - since).days + 3)
    session = requests.Session()
    jobs = []
    for page in range(1, FDW_MAX_PAGES + 1):
        try:
            time.sleep(PAUSE)
            r = session.get(FDW_API, headers=HEADERS, timeout=TIMEOUT, params={
                "country": "France", "posted_after": min(days, 365), "sort": "date",
                "limit": 100, "page": page})
            r.raise_for_status()
            data = r.json()
        except Exception as e:
            print(f"    ⚠ 4dayweek page {page} : {e}")
            ctx.error(source, f"{type(e).__name__}: {str(e)[:150]}", fatal=(page == 1))
            break
        batch = data.get("data") or []
        ctx.ok(source, len(batch))
        jobs.extend(batch)
        if not data.get("has_more"):
            break
    else:
        ctx.plafond(source, f"{FDW_MAX_PAGES} pages lues, il en restait")
    offers = []
    for j in jobs:
        title = j.get("title") or ""
        if (j.get("category") or "") in FDW_SKIP_CATEGORIES or intitule_exclu(title):
            continue
        if not titre_retenu(ctx, title, "4dayweek"):
            continue
        company = j.get("company") or {}
        locs = j.get("locations") or []
        countries = list(dict.fromkeys(str(l.get("country") or l.get("continent") or "") for l in locs))
        remote = (j.get("work_arrangement") or "") == "remote"
        schedule = FDW_SCHEDULES.get(j.get("schedule_type") or "", "")
        hours = j.get("hours_per_week_min")
        desc = "\n\n".join(p for p in [
            j.get("description") or "",
            f"Organisation du travail : {schedule}" + (f", {hours} h par semaine" if hours else "") if schedule else "",
            f"Télétravail : {j.get('work_arrangement')}" if j.get("work_arrangement") else "",
            f"À propos de {company.get('name', '')} : {company['short_description']}" if company.get("short_description") else "",
        ] if p)
        offers.append(record(
            title=title,
            recruiter=company.get("name", ""),
            location=", ".join(c for c in countries if c) or ("Télétravail" if remote else ""),
            is_remote=remote,
            job_type=j.get("schedule_type") or "",
            date_posted=(j.get("posted_at") or "")[:10],
            description=desc[:ctx.max_desc],
            job_url=j.get("url") or f"https://4dayweek.io/job/{j.get('slug', '')}",
            site="4dayweek",
            recherche="teletravail" if remote else "france",
        ))
    print(f"    4dayweek.io → {len(jobs)} offres France ou télétravail depuis la France, {len(offers)} retenues (direction)")
    return offers
