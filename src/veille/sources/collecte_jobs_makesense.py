"""Jobs That Make Sense (Algolia).

Une fonction `fetch_*` par source ; voir veille/sources/__init__.py pour l'ordre d'appel."""

from __future__ import annotations

from datetime import datetime, timezone

import re

import requests

from veille.requete_http import USER_AGENT
from veille import lecture_config as reglages
from veille.lecture_config import plafond
from veille.lecture_config import MAX_DESCRIPTION_CARACTERES as MAX_DESC_CHARS
from veille.dedoublonnage import dedup_key
from veille.conversion_texte import html_vers_texte

RESULTATS_PAR_RECHERCHE = plafond("jobs_makesense", "resultats_par_recherche", 50)


# =============================================================================
# JOBS THAT MAKE SENSE (Algolia)
# =============================================================================
# jobs.makesense.org expose son moteur de recherche via Algolia côté frontend.
# On peut donc appeler directement l'API Algolia avec les mêmes credentials
# que ceux qui transitent dans le navigateur (clés publiques, read-only).
# Aucun scraping HTML : on requête l'index `prod_JOBS_relevance` et on
# récupère du JSON propre.
JMS_ALGOLIA_APP_ID = "3PWOXB8RR8"
JMS_ALGOLIA_API_KEY = "9cbc1c1663051f9aa3345e2ff63643d9"  # clé publique frontend, read-only (changée par makesense le 10/11/2026)
JMS_SITE = "https://jobs.makesense.org/fr"
JMS_ALGOLIA_INDEX = "prod_JOBS_relevance"


def lire_cle_algolia_du_site() -> str | None:
    """Relit la clé de recherche publiée dans le code JavaScript du site
    (makesense l'a déjà changée une fois : le 10/11/2026, l'ancienne renvoyait 403)."""
    try:
        page = requests.get(JMS_SITE, headers={"User-Agent": USER_AGENT}, timeout=30).text
        for src in re.findall(r'(?:src|href)="([^"]+\.js[^"]*)"', page):
            url = src if src.startswith("http") else "https://jobs.makesense.org" + src
            js = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=30).text
            m = re.search(r'algoliaApp:"%s",algoliaKey:"([0-9a-f]{32})"' % re.escape(JMS_ALGOLIA_APP_ID), js)
            if m:
                return m.group(1)
    except Exception as e:
        print(f"    ⚠ jobs.makesense : clé Algolia introuvable sur le site ({e})")
    return None


def build_makesense_description(hit: dict) -> str:
  
    """Aplatit un hit Algolia jobs.makesense.org en description texte enrichie.
    Comme pour France Travail, on construit un texte structuré pour le
    scoring Claude : description, profil, mission, type de recruteur,
    expérience, salaire, etc. Les champs `content` et `profile` sont en
    HTML, donc nettoyés via `html_vers_texte`."""
  
    parts: list[str] = []

    def add(label: str, value) -> None:
        """Ajoute un bloc 'label : valeur' si la valeur est non vide."""
        if value:
            parts.append(f"{label} : {value}")

    # Description du poste (HTML → texte).
    add("Description", html_vers_texte(hit.get("content")))

    # Profil recherché (HTML → texte).
    add("Profil recherché", html_vers_texte(hit.get("profile")))

    # Mission générale de l'organisation qui recrute.
    add("Mission de l'organisation", hit.get("projectMission"))

    # Forme juridique (asso, SAS, fondation…) et nature du recruteur.
    add("Forme juridique", hit.get("legalForm"))
    rp = hit.get("recruiterProfile") or {}
    main_cat = rp.get("mainCategory")
    if main_cat == "recruitment-office":
        # Cas particulier : cabinet de recrutement, l'employeur réel n'est
        # pas projectName → on signale à Claude qu'il doit chercher dans le texte.
        add("Type de recruteur", "Cabinet de recrutement (l'employeur réel est à chercher dans la description)")
    elif main_cat:
        add("Type de recruteur", main_cat)

    # Taille de l'organisation (libellée par makesense).
    add("Taille de l'organisation", hit.get("projectSize"))

    # Catégorie métier (Direction, Opérations…).
    add("Catégorie métier", hit.get("professionsLabels"))

    # Expérience requise : liste de tranches type ["3-5", "5-10"] → "3-5, 5-10 ans".
    exp_ranges = hit.get("professionalExperienceYearRanges") or []
    if exp_ranges:
        add("Expérience requise", ", ".join(exp_ranges) + " ans")

    # Salaire : on n'affiche le bloc que si au moins une borne est connue.
    salary_min = hit.get("salaryMin")
    salary_max = hit.get("salaryMax")
    salary_currency = hit.get("salaryCurrency") or ""
    if salary_min or salary_max:
        salary_str = f"{salary_min or '?'} - {salary_max or '?'} {salary_currency}".strip()
        add("Salaire", salary_str)

    # Cause(s) défendue(s) et secteur(s) — utiles pour scorer l'alignement.
    add("Cause", hit.get("cause"))
    add("Secteur", hit.get("sectors"))

    return "\n\n".join(parts)


def makesense_hit_to_record(hit: dict) -> dict:
    """Convertit un hit Algolia jobs.makesense.org au schéma standard du JSON."""
    # Date de publication : timestamp Unix (secondes) → ISO YYYY-MM-DD.
    # Robuste aux valeurs absentes ou hors plage (OSError sous Windows < 1970).
    date_posted = ""
    ts = hit.get("createdAt")
    if isinstance(ts, (int, float)):
        try:
            date_posted = datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%d")
        except (ValueError, OSError):
            pass

    # Lieu : on prend la première location disponible. `formattedAddress`
    # est plus précis (rue + ville), sinon on retombe sur la ville seule.
    location = ""
    locations = hit.get("locations") or []
    if locations:
        loc = locations[0]
        location = loc.get("formattedAddress") or loc.get("city") or ""

    # Télétravail : `remote` est un libellé textuel ("partial", "full", "no"…).
    # On considère "télétravail possible" dès que la valeur n'est ni vide,
    # ni un équivalent négatif explicite.
    remote_val = (hit.get("remote") or "").lower()
    is_remote = remote_val not in ("", "unknown", "no", "none")

    # URL canonique sur jobs.makesense.org. Le slug est de la forme
    # "directeur-strategie-association-xxx", sinon on retombe sur l'objectID.
    slug = hit.get("slug") or hit.get("objectID", "")
    job_url = f"https://jobs.makesense.org/fr/jobs/{slug}" if slug else ""

    return {
        "title": hit.get("title", ""),
        "recruiter": hit.get("projectName", ""),
        "location": location,
        "is_remote": is_remote,
        "job_type": hit.get("contractsLabels", ""),
        # Salaires : convertis en str pour rester cohérent avec les autres
        # sources (FT renvoie un libellé "à partir de…", JobSpy un nombre).
        "min_amount": str(hit.get("salaryMin") or ""),
        "max_amount": str(hit.get("salaryMax") or ""),
        "currency": hit.get("salaryCurrency") or "EUR",
        "date_posted": date_posted,
        "description": build_makesense_description(hit)[:MAX_DESC_CHARS],
        "job_url": job_url,
        "site": "jobs_makesense",
    }


def fetch_jobs_makesense(ctx) -> list[dict]:
    """Interroge Algolia pour chaque mot-clé de SEARCHES.
    Filtres appliqués côté Algolia (économise du transfert + du parsing) :
      - `isImported:false`         → exclut les annonces simplement republiées.
      - `abuseLevel<=1`            → filtre anti-spam interne à makesense.
      - `createdAt > cutoff_ts`    → seulement les nouvelles offres.
      - aucun filtre géographique : France entière,
        télétravail compris."""
    all_offers: list[dict] = []
    seen_keys: set[tuple[str, str]] = set()

    # URL Algolia construite à partir de l'app ID (le format -dsn fournit
    # le DNS le plus proche de l'utilisateur).
    url = (
        f"https://{JMS_ALGOLIA_APP_ID.lower()}-dsn.algolia.net"
        f"/1/indexes/{JMS_ALGOLIA_INDEX}/query"
    )

    # Filtre temporel converti en timestamp Unix pour Algolia (numericFilters).
    cutoff = ctx.since("jobs_makesense")
    cutoff_ts = int(cutoff.timestamp())
    print(f"  jobs.makesense : createdAt > {cutoff_ts} ({cutoff:%Y-%m-%d %H:%M:%S})")

    # Algolia attend les credentials en query string, pas en headers.
    params = {
        "x-algolia-application-id": JMS_ALGOLIA_APP_ID,
        "x-algolia-api-key": JMS_ALGOLIA_API_KEY,
    }
    headers = {
        "Content-Type": "application/x-www-form-urlencoded",
        "Accept": "application/json",
    }

    cle_relue = False
    for entry in ctx.searches:
        # Pas de filtre `ft` ici : makesense indexe aussi des annonces en anglais.
        term = entry["term"]
        print(f"  jobs.makesense : '{term}'")
        # Une requête par mot-clé, sur la France entière (télétravail compris).
        base_payload = {
            "query": term,
            "hitsPerPage": RESULTATS_PAR_RECHERCHE,
            "page": 0,
            "attributesToRetrieve": "*",  # on récupère tous les champs
            "numericFilters": [
                "abuseLevel<=1",
                f"createdAt>{cutoff_ts}",
            ],
        }
        variants = [("France entière", {**base_payload, "filters": "isImported:false"})]
        for label, payload in variants:
            try:
                resp = requests.post(url, params=params, json=payload, headers=headers, timeout=20)
                if resp.status_code == 403 and not cle_relue:
                    # Clé refusée : makesense a peut-être changé la sienne. On la relit
                    # une seule fois sur le site, puis on rejoue la requête.
                    cle_relue = True
                    nouvelle = lire_cle_algolia_du_site()
                    if nouvelle and nouvelle != params["x-algolia-api-key"]:
                        print("    jobs.makesense : clé Algolia renouvelée depuis le site")
                        params["x-algolia-api-key"] = nouvelle
                        resp = requests.post(url, params=params, json=payload, headers=headers, timeout=20)
                if resp.status_code == 200:
                    data = resp.json()
                    hits = data.get("hits", [])
                    print(f"    → {len(hits)} offres ({label})")
                    ctx.ok("jobs_makesense", len(hits))
                    if len(hits) >= RESULTATS_PAR_RECHERCHE:
                        ctx.plafond("jobs_makesense", f"'{term}' ({label}) : {len(hits)} résultats")
                    for hit in hits:
                        record = makesense_hit_to_record(hit)
                        record["recherche"] = {"100 % télétravail": "teletravail", "France entière": "france"}.get(label, "paris")
                        key = dedup_key(record)
                        # Dédoublonnage local : un même mot-clé (ou les deux
                        # requêtes) peut renvoyer la même offre.
                        if key not in seen_keys:
                            seen_keys.add(key)
                            all_offers.append(record)
                else:
                    print(f"    ⚠ HTTP {resp.status_code} ({label}) : {resp.text[:200]}")
                    ctx.error("jobs_makesense", f"HTTP {resp.status_code} : {resp.text[:150]}")
            except Exception as e:
                # Comme ailleurs : une requête en échec ne doit pas bloquer les autres.
                print(f"    ⚠ Échec ({label}) : {e}")
                ctx.error("jobs_makesense", str(e))
                continue

    return all_offers
