"""Probably Good (job board à impact, international).

Une fonction `fetch_*` par source ; voir veille/sources/__init__.py pour l'ordre d'appel."""

from __future__ import annotations

import json


from veille.lecture_config import plafond
from veille.sources._commun import (
    titre_retenu,
    algolia_query,
    record,
)

PG_MAX_PAGES = plafond("probablygood", "max_pages", 10)


# =============================================================================
# PROBABLY GOOD (job board à impact, international : Algolia du site)
# =============================================================================
# robots.txt autorise tout. Les offres sont filtrées sur leur date de publication réelle
# (published_at_unix), puis gardées si elles sont ouvertes en France, en
# Europe ou partout, et d'un niveau intermédiaire ou senior.
# Clé de recherche publique, en lecture seule, celle que le job board charge
# depuis son API GraphQL (requête « AlgoliaSearchKey ») ; sans date
# d'expiration, limitée aux offres publiques. L'API GraphQL ne la renvoie pas
# hors navigateur : elle est donc fixée ici, comme pour les autres Algolia.
PG_APP_ID = "OJJMNNBR0H"
PG_API_KEY = ("NDA1ZWRiMWQzMDI5YTYzMzI2NjRlYjVlZTkyOTZjYzg4NDdiMzk5Y2E1MmNkZjdlNThiM2MxZTg2"
              "ZTQxZWE1NmZpbHRlcnM9dmlzaWJsZV90byUzQWdyb3VwJTJGcHVibGlj")
PG_INDEX = "jobs_prod"
PG_JOB_URL = "https://jobs.probablygood.org/jobs/{slug}"
PG_OK_LOCATIONS = ("france", "paris", "europe", "global", "anywhere", "worldwide")
PG_OK_LEVELS = ("mid", "senior")


def _pg_location_ok(locations: list[dict]) -> bool:
    names = " ".join(str(loc.get("name") or "") for loc in locations).lower()
    return any(w in names for w in PG_OK_LOCATIONS)


def fetch_probablygood(ctx) -> list[dict]:
    source = "probablygood"
    since_ts = int(ctx.since(source).timestamp())
    hits, page = [], 0
    while page < PG_MAX_PAGES:
        try:
            data = algolia_query(PG_APP_ID, PG_API_KEY, PG_INDEX, {
                "query": "", "hitsPerPage": plafond("probablygood", "resultats_par_page", 200), "page": page,
                "numericFilters": json.dumps([f"published_at_unix>={since_ts}"]),
            }, referer="https://jobs.probablygood.org/")
        except Exception as e:
            print(f"    ⚠ Probably Good page {page} : {e}")
            ctx.error(source, f"{type(e).__name__}: {str(e)[:150]}")
            break
        batch = data.get("hits", [])
        ctx.ok(source, len(batch))
        hits.extend(batch)
        page += 1
        if page >= int(data.get("nbPages") or 0):
            break
    else:
        ctx.plafond(source, f"{PG_MAX_PAGES} pages lues, il en restait")
    offers = []
    for h in hits:
        if float(h.get("published_at_unix") or since_ts) < since_ts:
            continue
        title = h.get("title") or ""
        if not titre_retenu(ctx, title, "probablygood"):
            continue
        locations = h.get("locations") or []
        levels = " ".join(str(t.get("name") or "") for t in (h.get("tags_experience") or [])).lower()
        if not _pg_location_ok(locations) or not any(lv in levels for lv in PG_OK_LEVELS):
            continue
        org = h.get("org") or {}
        names = [str(loc.get("name") or "") for loc in locations]
        is_remote = any(loc.get("is_remote") for loc in locations)
        tags = lambda k: ", ".join(str(t.get("name") or "") for t in (h.get(k) or []))
        desc = "\n\n".join(p for p in [
            h.get("description") or "",
            f"Domaine : {tags('tags_area')}" if h.get("tags_area") else "",
            f"Compétences : {tags('tags_skill')}" if h.get("tags_skill") else "",
            f"Expérience demandée : {tags('tags_experience')}" if h.get("tags_experience") else "",
            f"Rémunération indiquée : {h['salary_text']}" if h.get("salary_text") else "",
            f"Date limite : {h['closes_at'][:10]}" if h.get("closes_at") else "",
            f"À propos de {org.get('name', '')} : {org['description']}" if org.get("description") else "",
        ] if p)
        low = " ".join(names).lower()
        offers.append(record(
            title=title,
            recruiter=org.get("name", ""),
            location=", ".join(names),
            is_remote=is_remote,
            job_type=tags("tags_workload"),
            date_posted=(h.get("published_at") or "")[:10],
            description=desc[:ctx.max_desc],
            job_url=h.get("url_external") or PG_JOB_URL.format(slug=h.get("slug", "")),
            site="probablygood",
            recherche="paris" if ("paris" in low and not is_remote) else "teletravail",
        ))
    print(f"    Probably Good → {len(hits)} offres publiées depuis le dernier passage, {len(offers)} retenues "
          "(France, Europe ou télétravail monde, niveau intermédiaire ou senior)")
    return offers
