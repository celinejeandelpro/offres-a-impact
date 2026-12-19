"""80,000 Hours (organisations à impact, international).

Une fonction `fetch_*` par source ; voir veille/sources/__init__.py pour l'ordre d'appel."""

from __future__ import annotations

import json


from veille.lecture_config import plafond
from veille.sources._commun import (
    algolia_query,
    record,
    strip_html,
    ts_to_date,
)

RESULTATS_PAR_RECHERCHE = plafond("80000hours", "resultats_par_recherche", 50)


# =============================================================================
# 80,000 HOURS (organisations à impact, international)
# =============================================================================
E80K_APP_ID = "W6KM1UDIB3"
E80K_API_KEY = "d1d7f2c8696e7b36837d5ed337c4a319"
E80K_INDEX = "jobs_prod"
# Lieux acceptés : France, Europe, ou télétravail ouvert au monde entier
# (« Remote, USA » ou « Remote, UK » seuls sont réservés à ces pays : écartés).
E80K_OK_LOCATIONS = ("france", "paris", "europe", "global", "anywhere")


def fetch_80000hours(ctx) -> list[dict]:
    source = "80000hours"
    since_ts = int(ctx.since(source).timestamp())
    offers, seen = [], set()
    for term in ctx.terms_en:
        try:
            data = algolia_query(E80K_APP_ID, E80K_API_KEY, E80K_INDEX, {
                "query": term, "hitsPerPage": RESULTATS_PAR_RECHERCHE,
                # created_at = mise en ligne réelle sur le site. posted_at est
                # ramené à minuit du jour de publication : filtrer dessus faisait
                # perdre toute offre mise en ligne après l'heure du run.
                "numericFilters": json.dumps([f"created_at>={since_ts}"]),
            })
        except Exception as e:
            print(f"    ⚠ 80,000 Hours '{term}' : {e}")
            ctx.error(source, f"{type(e).__name__}: {str(e)[:150]}")
            continue
        hits = data.get("hits", [])
        ctx.ok(source, len(hits))
        if len(hits) >= RESULTATS_PAR_RECHERCHE:
            ctx.plafond(source, f"'{term}' : {len(hits)} résultats")
        kept = 0
        for h in hits:
            oid = h.get("objectID")
            if oid in seen or int(h.get("created_at") or h.get("posted_at") or since_ts) < since_ts:
                continue
            seen.add(oid)
            locs = [str(x) for x in (h.get("tags_location_80k") or []) + (h.get("card_locations") or [])]
            low = " ".join(locs).lower()
            if not any(w in low for w in E80K_OK_LOCATIONS):
                continue
            is_remote = "remote" in low
            offers.append(record(
                title=h.get("title", ""),
                recruiter=h.get("company_name", ""),
                location=", ".join(dict.fromkeys(locs)),
                is_remote=is_remote,
                job_type=", ".join(h.get("tags_role_type") or []),
                min_amount="", max_amount="", currency="",
                date_posted=ts_to_date(h.get("posted_at")),
                description="\n\n".join(p for p in [
                    strip_html(h.get("description") or h.get("description_short")),
                    f"Rémunération indiquée : {h['salary']}" if h.get("salary") else "",
                    f"À propos de {h.get('company_name', '')} : {strip_html(h.get('company_description'))}"
                    if h.get("company_description") else "",
                ] if p),
                job_url=h.get("url_external") or f"https://jobs.80000hours.org/?jobPk={h.get('post_pk', '')}",
                site="80000hours",
                recherche="paris" if ("paris" in low and not is_remote) else "teletravail",
            ))
            kept += 1
        print(f"    80,000 Hours '{term}' → {len(hits)} offres, {kept} retenues (France, Europe ou télétravail)")
    return offers
