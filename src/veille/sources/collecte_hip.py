"""High Impact Professionals (organisations à impact).

Une fonction `fetch_*` par source ; voir veille/sources/__init__.py pour l'ordre d'appel."""

from __future__ import annotations

import html as html_lib
import json
import re

import requests
from bs4 import BeautifulSoup

from veille.sources._commun import (
    titre_retenu,
    get,
    record,
)


# =============================================================================
# HIGH IMPACT PROFESSIONALS (organisations à impact ; reprend 80,000 Hours et
# Probably Good)
# =============================================================================
# Toutes les offres sont dans l'attribut « roles-data » (JSON) de l'élément
# <hip-job-board> de la page. Jusqu'au 01/12/2026 il figurait dans la page envoyée
# par le serveur ; depuis le 02/12, un script du site (Wix) l'ajoute dans le
# navigateur. On lit d'abord la page simple (une requête), puis, si l'attribut
# manque, on l'affiche dans Chromium sans affichage (Playwright, ~5 s).
HIP_URL = "https://www.highimpactprofessionals.org/job-board"
HIP_ATTENTE_NAVIGATEUR_MS = 60_000
HIP_JUNIOR_RE = re.compile(r"entry|junior|intern", re.IGNORECASE)


def _hip_location_ok(r: dict) -> bool:
    country = (r.get("country") or "").lower()
    text = " ".join(str(r.get(k) or "") for k in ("location", "region", "city")).lower()
    if "france" in country or "paris" in text:
        return True
    remote = "remote" in (r.get("workArrangement") or "").lower() or "remote" in text
    return remote and any(w in text for w in ("global", "europe", "anywhere", "worldwide"))


def _hip_extract_roles(html_text: str):
    """Liste des offres lue dans l'attribut roles-data de <hip-job-board>.
    Analyse HTML d'abord, puis expression régulière si l'analyseur ne trouve
    pas l'élément (page très volumineuse, plusieurs Mo)."""
    tag = BeautifulSoup(html_text, "html.parser").find("hip-job-board")
    raw = tag.get("roles-data") if tag else None
    if not raw:
        m = re.search(r"<hip-job-board\b[^>]*?\sroles-data=(?:\"([^\"]*)\"|'([^']*)')", html_text, re.S)
        raw = html_lib.unescape(m.group(1) or m.group(2)) if m else None
    if not raw:
        return None
    try:
        return json.loads(raw)["roles"]
    except (ValueError, KeyError):
        return None


def _hip_roles_par_navigateur():
    """Affiche la page dans Chromium sans affichage et lit l'attribut roles-data une fois
    ajouté par le script du site. Lève une exception si l'attribut n'apparaît pas."""
    from playwright.sync_api import sync_playwright   # import tardif : seulement si nécessaire

    with sync_playwright() as p:
        navigateur = p.chromium.launch()
        try:
            page = navigateur.new_page()
            page.goto(HIP_URL, wait_until="domcontentloaded", timeout=90_000)
            page.wait_for_function(
                "() => { const e = document.querySelector('hip-job-board');"
                " return e && e.getAttribute('roles-data'); }",
                timeout=HIP_ATTENTE_NAVIGATEUR_MS)
            raw = page.evaluate("() => document.querySelector('hip-job-board').getAttribute('roles-data')")
        finally:
            navigateur.close()
    return json.loads(raw)["roles"]


def fetch_hip(ctx) -> list[dict]:
    source = "hip"
    since = ctx.since(source).date().isoformat()
    try:
        page = get(requests.Session(), HIP_URL)
        page.raise_for_status()
        roles = _hip_extract_roles(page.text)
        if roles is None:
            titre = re.search(r"<title[^>]*>(.*?)</title>", page.text, re.S | re.I)
            constat = ("attribut roles-data absent de la page simple "
                       f"(HTTP {page.status_code}, {len(page.text)} car., titre : "
                       f"{(titre.group(1).strip() if titre else 'aucun')[:60]!r})")
            print(f"    High Impact Professionals : {constat} → lecture par navigateur")
            try:
                roles = _hip_roles_par_navigateur()
            except Exception as e:
                raise ValueError(f"{constat} ; navigateur : {type(e).__name__}: {str(e)[:120]}") from e
    except Exception as e:
        print(f"    ⚠ High Impact Professionals : {e}")
        ctx.error(source, f"{type(e).__name__}: {str(e)[:150]}")
        return []
    ctx.ok(source, len(roles))
    offers = []
    for r in roles:
        if (r.get("firstSeen") or r.get("datePublished") or "") < since:
            continue
        title = r.get("title") or ""
        if not titre_retenu(ctx, title, "hip") or HIP_JUNIOR_RE.search(r.get("experience") or ""):
            continue
        if not _hip_location_ok(r):
            continue
        bullets = "\n".join(f"- {b}" for b in (r.get("summaryBullets") or "").splitlines() if b.strip())
        desc = "\n\n".join(p for p in [
            r.get("summaryIntro") or "", bullets,
            f"Domaine : {r['causeArea']}" if r.get("causeArea") else "",
            f"Expérience demandée : {r['experience']}" if r.get("experience") else "",
            f"Rémunération indiquée : {r['salary']}" if r.get("salary") else "",
            f"Date limite : {r['deadline']}" if r.get("deadline") else "",
            f"À propos de {r.get('org', '')} : {r['orgDesc']}" if r.get("orgDesc") else "",
        ] if p)
        work = (r.get("workArrangement") or "").lower()
        is_remote = "remote" in work or "remote" in (r.get("location") or "").lower()
        offers.append(record(
            title=title,
            recruiter=r.get("org", ""),
            location=r.get("location", ""),
            is_remote=is_remote,
            job_type=r.get("roleType", ""),
            date_posted=r.get("datePublished") or r.get("firstSeen") or "",
            description=desc[:ctx.max_desc],
            job_url=r.get("applyUrl") or HIP_URL,
            site="hip",
            recherche="paris" if ("paris" in (r.get("location") or "").lower() and "in-person" in work) else "teletravail",
        ))
    print(f"    High Impact Professionals → {len(roles)} offres en ligne, {len(offers)} retenues (nouvelles, direction, France ou télétravail Europe/monde)")
    return offers
