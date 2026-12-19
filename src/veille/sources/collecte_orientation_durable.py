"""Orientation Durable (job board hébergé, HTML).

Une fonction `fetch_*` par source ; voir veille/sources/__init__.py pour l'ordre d'appel."""

from __future__ import annotations

import re

import requests
from bs4 import BeautifulSoup

from veille.lecture_config import MAX_DESCRIPTION_CARACTERES as MAX_DESC_CHARS
from veille.dedoublonnage import dedup_key
from veille.conversion_texte import html_vers_texte
from veille.sources._commun import titre_retenu


# =============================================================================
# ORIENTATION DURABLE (job board hébergé, server-rendered)
# =============================================================================
# Pas d'API publique : on parse directement le HTML du job board.
# Stratégie en deux temps :
#   1) On télécharge la page de liste, qui contient un tableau HTML avec
#      toutes les offres et leurs métadonnées sommaires.
#   2) Pour chaque offre, on télécharge la page détail pour récupérer la
#      description enrichie (contexte du recrutement, profil recherché).
# Le filtrage par mot-clé n'a pas lieu ici : Orientation Durable est un
# job board entièrement dédié à l'impact, on prend tout ce qui est listé.
OD_BASE_URL = "https://offres-emploi.orientationdurable.com"
OD_LIST_URL = f"{OD_BASE_URL}/front-jobs.html?direct"
OD_USER_AGENT = "Mozilla/5.0 (compatible; job-watcher/1.0)"


def parse_orientation_durable_listing(html: str) -> list[dict]:
    """Parse la page de liste et renvoie les métadonnées sommaires de chaque offre.
    Structure HTML attendue : un `<table class="with-datatable">` dont
    chaque `<tr>` contient :
      - une `<a href="…?id_job=NNN">` (titre + identifiant) ;
      - une `<td data-sort="YYYY-MM-DD">` (date triable) ;
      - des `<span class="label label-default">` (type de contrat + référence) ;
      - une 3e cellule avec la localisation.
    Si la structure HTML change, ce parseur cassera silencieusement
    (renvoie `[]`). On y reviendra alors."""
    soup = BeautifulSoup(html, "html.parser")
    rows = soup.select("table.with-datatable tbody tr")
    offers = []
    for row in rows:
        # Identifiant : extrait du lien `?id_job=…`. Sans ça, impossible de
        # construire l'URL détail, on saute la ligne.
        link = row.select_one("a[href*='id_job=']")
        if not link:
            continue
        href = link.get("href", "")
        match = re.search(r"id_job=(\d+)", href)
        if not match:
            continue
        id_job = match.group(1)
        # Le titre est dans l'attribut `title` du lien (plus complet que le
        # texte tronqué affiché à l'écran), avec fallback sur le texte visible.
        title = (link.get("title") or link.get_text(strip=True)).strip()

        # Date au format ISO depuis l'attribut data-sort de la 2e cellule
        # (utilisé pour le tri JS, donc plus fiable que le texte humain).
        date_td = row.select_one("td[data-sort]")
        date_posted = date_td.get("data-sort", "") if date_td else ""

        # Type de contrat : premier label non vide qui n'est pas la référence.
        # Les labels sont plusieurs <span> ; le premier est généralement
        # "CDI"/"CDD"/"Stage"…, suivi de "réf : XYZ123".
        job_type = next(
            (
                txt
                for label in row.select("span.label.label-default")
                if (txt := label.get_text(strip=True)) and not txt.startswith("réf :")
            ),
            "",
        )

        # Lieu : la 3e cellule (index 2) contient la localisation.
        # `recursive=False` pour ne prendre que les <td> directs (pas les
        # éventuels <td> imbriqués dans des sous-tableaux).
        tds = row.find_all("td", recursive=False)
        location = tds[2].get_text(separator=" ", strip=True) if len(tds) >= 3 else ""

        offers.append({
            "id_job": id_job,
            "title": title,
            "date_posted": date_posted,
            "job_type": job_type,
            "location": location,
        })
    return offers


def parse_orientation_durable_detail(html: str) -> dict:
    """Parse une page détail et extrait description + flag télétravail.
    Deux blocs sont récupérés :
      - une liste de définitions `<dl class="job-detail-reference">` qui
        contient des paires (Référence, Localisation, Statut, Fonction…) ;
      - un `<div class="job-detail-desc">` qui contient la description
        rédigée en HTML (contexte du recrutement, profil recherché).
    Renvoie un dict avec `description`, `is_remote` et `fonction` (utile
    en complément du titre pour le scoring)."""
    soup = BeautifulSoup(html, "html.parser")

    # Métadonnées structurées : on apparie les <dt> (clés) avec les <dd> (valeurs).
    # `zip` s'arrête sur la liste la plus courte → robuste si l'une est tronquée.
    meta: dict[str, str] = {}
    for dt, dd in zip(soup.select(".job-detail-reference dt"),
                       soup.select(".job-detail-reference dd")):
        key = dt.get_text(strip=True).lower()
        val = dd.get_text(strip=True)
        # Le site met "-" pour les valeurs absentes — on les ignore.
        if key and val and val != "-":
            meta[key] = val

    # Corps de l'offre (sections "Contexte du recrutement" et "Profil recherché").
    # `decode_contents()` renvoie le HTML interne, qu'on convertit en texte propre.
    desc_div = soup.select_one(".job-detail-desc")
    body_text = html_vers_texte(desc_div.decode_contents()) if desc_div else ""

    # On reconstruit la description avec les métadonnées en tête, puis le corps.
    parts: list[str] = []
    if meta.get("référence"):
        parts.append(f"Référence : {meta['référence']}")
    if meta.get("fonction"):
        parts.append(f"Fonction : {meta['fonction']}")
    if meta.get("statut"):
        parts.append(f"Statut : {meta['statut']}")
    if body_text:
        parts.append(body_text)

    description = "\n\n".join(p for p in parts if p)
    # Détection télétravail simple : la mention apparaît-elle quelque part ?
    is_remote = "télétravail" in description.lower()

    return {
        "description": description,
        "is_remote": is_remote,
        "fonction": meta.get("fonction", ""),
    }


def fetch_orientation_durable(ctx) -> list[dict]:
    """Récupère les offres d'orientationdurable.com depuis le job board hébergé.
    Comme il n'y a pas de système d'auth, on se contente d'un User-Agent
    explicite (politesse / traçabilité côté admin). Si la liste échoue,
    on renvoie immédiatement une liste vide — pas de retry."""
    all_offers: list[dict] = []
    seen_keys: set[tuple[str, str]] = set()
    headers = {"User-Agent": OD_USER_AGENT}

    # Étape 1 : page de liste.
    print("  Orientation Durable : récupération de la liste…")
    try:
        resp = requests.get(OD_LIST_URL, headers=headers, timeout=20)
        resp.raise_for_status()
    except Exception as e:
        print(f"    ⚠ Échec listing : {e}")
        ctx.error("orientation_durable", f"page de liste : {e}", fatal=True)
        return all_offers

    summaries = parse_orientation_durable_listing(resp.text)
    print(f"    → {len(summaries)} offres dans le listing")
    ctx.ok("orientation_durable", len(summaries))

    # Étape 2 : pour chaque offre, page détail. Une requête HTTP par offre,
    # donc cette source peut prendre quelques dizaines de secondes.
    for summary in summaries:
        id_job = summary["id_job"]
        if not titre_retenu(ctx, summary["title"], "orientation_durable"):
            continue
        detail_url = f"{OD_BASE_URL}/front-jobs-detail.html?id_job={id_job}&id_origin=0"
        try:
            d_resp = requests.get(detail_url, headers=headers, timeout=15)
            if d_resp.status_code != 200:
                print(f"    ⚠ Détail #{id_job} HTTP {d_resp.status_code}")
                ctx.error("orientation_durable", f"détail HTTP {d_resp.status_code}")
                continue
            detail = parse_orientation_durable_detail(d_resp.text)
        except Exception as e:
            print(f"    ⚠ Détail #{id_job} échec : {e}")
            ctx.error("orientation_durable", f"détail : {e}")
            continue

        # Conversion vers le schéma standard.
        record = {
            "title": summary["title"],
            # Orientation Durable est un cabinet de recrutement : le vrai
            # employeur est mentionné dans la description, pas dans un champ
            # structuré. On l'indique pour que Claude n'ignore pas l'offre.
            "recruiter": "Orientation Durable",
            "location": summary["location"],
            "is_remote": detail["is_remote"],
            "job_type": summary["job_type"],
            "min_amount": "",      # pas de salaire publié sur ce site
            "max_amount": "",
            "currency": "EUR",
            "date_posted": summary["date_posted"],
            "description": detail["description"][:MAX_DESC_CHARS],
            "job_url": detail_url,
            "site": "orientation_durable",
            "recherche": "liste",
        }

        key = dedup_key(record)
        if key not in seen_keys:
            seen_keys.add(key)
            all_offers.append(record)

    return all_offers
