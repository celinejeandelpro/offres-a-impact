"""APECITA (cadres agriculture, agroalimentaire, environnement).

Une fonction `fetch_*` par source ; voir veille/sources/__init__.py pour l'ordre d'appel."""

from __future__ import annotations

import re

import requests
from bs4 import BeautifulSoup

from veille.lecture_config import plafond
from veille.sources._commun import (
    titre_retenu,
    get,
    is_idf,
    job_posting_ld,
    ld_location,
    ld_salary,
    record,
    strip_html,
)


# =============================================================================
# APECITA (cadres agriculture, agroalimentaire, environnement)
# =============================================================================
# Pas de recherche par mot-clé fiable : on lit toutes les offres « Expérimenté
# (7 ans et +) », triées par date, et la notation fait le tri. Le volume est
# faible (quelques dizaines par jour au plus).
APECITA_BASE = "https://www.apecita.com"
APECITA_LIST = (APECITA_BASE + "/offres?offer_search%5Bexperience%5D%5B%5D=4"
                "&offer_search%5Border%5D=date&page={page}")
APECITA_MAX_PAGES = plafond("apecita", "max_pages", 15)


def fetch_apecita(ctx) -> list[dict]:
    source = "apecita"
    since = ctx.since(source).date()
    session = requests.Session()
    summaries = []
    for page in range(1, APECITA_MAX_PAGES + 1):
        try:
            r = get(session, APECITA_LIST.format(page=page))
            r.raise_for_status()
        except Exception as e:
            ctx.error(source, f"liste page {page} : {e}", fatal=(page == 1))
            break
        soup = BeautifulSoup(r.text, "html.parser")
        items = soup.select("div.offers-list-item")
        ctx.ok(source, len(items))
        if not items:
            break
        older = False
        for it in items:
            a = it.select_one(".offers-list-item-title a")
            t = it.find("time")
            if not a or not titre_retenu(ctx, a.get_text(" ", strip=True), "apecita"):
                continue
            day = (t.get("datetime") if t else "") or ""
            if day and day < since.isoformat():
                older = True
                continue
            tags = " ".join(x.get_text(" ", strip=True) for x in it.select(".tag"))
            if re.search(r"stage|apprentissage|service civique|VIE", tags, re.I):
                continue
            loc = it.select_one(".location")
            summaries.append({
                "title": a.get_text(" ", strip=True),
                "url": APECITA_BASE + a["href"].split("?")[0],
                "location": loc.get_text(" ", strip=True) if loc else "",
                "contract": tags, "date": day,
            })
        if older:
            break
    else:
        ctx.plafond(source, f"{APECITA_MAX_PAGES} pages lues, il en restait")
    offers = []
    for s in summaries:
        try:
            d = get(session, s["url"])
            ld = job_posting_ld(d.text) if d.status_code == 200 else {}
        except Exception as e:
            ctx.error(source, f"détail : {e}")
            ld = {}
        org = ld.get("hiringOrganization") or {}
        mn, mx, cur = ld_salary(ld)
        location = ld_location(ld) or s["location"]
        offers.append(record(
            title=s["title"].title() if s["title"].isupper() else s["title"],
            recruiter=(org.get("name") if isinstance(org, dict) else "") or "",
            location=location,
            job_type=s["contract"],
            min_amount=mn, max_amount=mx, currency=cur,
            date_posted=(ld.get("datePosted") or s["date"] or "")[:10],
            description=strip_html(ld.get("description")),
            job_url=s["url"],
            site="apecita",
            recherche="paris" if is_idf(location or s["location"]) else "france",
        ))
    print(f"    APECITA → {len(offers)} offres expérimentées depuis le {since}")
    return offers
