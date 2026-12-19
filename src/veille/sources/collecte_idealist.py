"""Idealist (ONG et organisations à impact, surtout international).

Une fonction `fetch_*` par source ; voir veille/sources/__init__.py pour l'ordre d'appel."""

from __future__ import annotations

import json
import re


from veille.lecture_config import plafond
from veille.sources._commun import (
    algolia_query,
    is_idf,
    record,
    strip_html,
    ts_to_date,
)

RESULTATS_PAR_RECHERCHE = plafond("idealist", "resultats_par_recherche", 50)


# =============================================================================
# IDEALIST (ONG et organisations à impact, surtout international)
# =============================================================================
IDEALIST_APP_ID = "NSV3AUESS7"
IDEALIST_API_KEY = "c2730ea10ab82787f2f3cc961e8c1e06"
IDEALIST_INDEX = "idealist7-production"


def fetch_idealist(ctx) -> list[dict]:
    source = "idealist"
    since_ts = int(ctx.since(source).timestamp())
    offers, seen = [], set()
    for term in ctx.terms_en:
        try:
            data = algolia_query(IDEALIST_APP_ID, IDEALIST_API_KEY, IDEALIST_INDEX, {
                "query": term, "hitsPerPage": RESULTATS_PAR_RECHERCHE, "filters": "type:JOB",
                "numericFilters": json.dumps([f"published>={since_ts}"]),
            }, referer="https://www.idealist.org/")
        except Exception as e:
            print(f"    ⚠ Idealist '{term}' : {e}")
            ctx.error(source, f"{type(e).__name__}: {str(e)[:150]}")
            continue
        hits = data.get("hits", [])
        ctx.ok(source, len(hits))
        if len(hits) >= RESULTATS_PAR_RECHERCHE:
            ctx.plafond(source, f"'{term}' : {len(hits)} résultats")
        kept = 0
        for h in hits:
            oid = h.get("objectID")
            if oid in seen or int(h.get("published") or since_ts) < since_ts:
                continue
            seen.add(oid)
            country = (h.get("country") or "").upper()
            remote = h.get("locationType") == "REMOTE"
            remote_country = (h.get("remoteCountry") or "").upper()
            # Périmètre : postes en France, ou en télétravail non limité à un
            # autre pays (ni à un État américain).
            # (un poste « remote » rattaché à une ville américaine est en
            # pratique réservé aux résidents de ce pays : écarté).
            if not (country == "FR" or (remote and remote_country in ("", "FR") and not h.get("remoteState")
                                        and country in ("", "FR"))):
                continue
            # Télétravail sans pays : souvent un poste américain dont le pays
            # n'est pas renseigné (ex. Heifer International, Little Rock).
            # On l'écarte si la rémunération est en dollars ou si l'annonce
            # porte les mentions propres aux employeurs américains.
            # Exception : l'annonce dit explicitement qu'on peut travailler de
            # n'importe où dans le monde (ex. « Work can be performed from
            # anywhere in the world ») : on la garde.
            full_desc = strip_html(h.get("description"))
            if (country != "FR" and not WORLDWIDE_RE.search(full_desc)
                    and ((h.get("salaryCurrency") or "").upper() == "USD" or US_MARKERS_RE.search(full_desc))):
                continue
            url = (h.get("url") or {}).get("en") or (h.get("url") or {}).get("fr") or ""
            offers.append(record(
                title=h.get("name", ""),
                recruiter=h.get("orgName", ""),
                location=", ".join(p for p in [h.get("city"), h.get("country")] if p) or ("Remote" if remote else ""),
                is_remote=remote,
                job_type=", ".join(h.get("jobType") or []),
                min_amount=h.get("salaryMinimum") or "", max_amount=h.get("salaryMaximum") or "",
                currency=h.get("salaryCurrency") or "",
                date_posted=ts_to_date(h.get("published")),
                description=strip_html(h.get("description")),
                job_url="https://www.idealist.org" + url if url.startswith("/") else url,
                site="idealist",
                recherche="paris" if country == "FR" and is_idf(h.get("city") or "") else "teletravail",
            ))
            kept += 1
        print(f"    Idealist '{term}' → {len(hits)} offres, {kept} retenues (France ou télétravail)")
    return offers


WORLDWIDE_RE = re.compile(
    r"anywhere in the world|from anywhere|work(ing)? from anywhere|worldwide|location[- ]agnostic"
    r"|any (country|location)|(open to|hire in) (all|any) (countries|locations)", re.IGNORECASE)
US_MARKERS_RE = re.compile(
    r"protected veteran|401\(k\)|\bU\.S\.|United States|\bUSA\b|\bEEO\b|equal opportunity employer"
    r"|authori[sz]ed to work in the (US|U\.S\.)|time zones? (ET|EST|PST|CST)\b", re.IGNORECASE)
