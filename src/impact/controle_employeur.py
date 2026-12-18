"""Contrôle de l'impact : classe un employeur selon la définition du référentiel."""
from __future__ import annotations

from .lecture_referentiel import codes_secteurs

MAX_CARACTERES_ANNONCE = 3500


def consigne_controle(referentiel: dict) -> str:
    secteurs = "\n".join(
        f"- {s['code']} : {s['libelle']} ({s['precision']})" for s in referentiel["secteurs"]
    )
    admis = "\n".join(f"- {t}" for t in referentiel["types_admis"])
    exclus = "\n".join(f"- {t}" for t in referentiel["non_servi"])
    types = ", ".join(referentiel["types_structure"])
    return f"""Tu contrôles si un employeur relève de l'emploi « à impact », selon une définition stricte.

Un employeur est ADMIS seulement si son activité PRINCIPALE relève d'un des secteurs ci-dessous
ET s'il est d'un type admis.

Secteurs :
{secteurs}

Types admis :
{admis}

Jamais admis :
{exclus}

Règles :
- Juge l'employeur, pas le poste. Un poste RSE dans une entreprise classique est refusé.
- En cas d'hésitation réelle, ou si l'annonce ne permet pas de savoir, réponds « doute ».
- Si l'annonceur est un cabinet de recrutement ou de conseil qui recrute pour un client,
  mets est_cabinet à true. Si le client est nommé, mets son nom dans employeur_final et
  juge CE client ; s'il n'est pas nommé, employeur_final vaut null et le verdict est « doute ».
- N'invente rien : appuie-toi sur l'annonce et sur ce que tu sais de façon certaine de l'employeur.

Réponds avec l'outil « repondre », en lui passant cet objet :
{{"est_cabinet": true|false, "employeur_final": "nom"|null,
  "verdict": "admis"|"refuse"|"doute",
  "secteur": un code de secteur ou null,
  "type_structure": une valeur parmi [{types}] ou null,
  "motif": "une phrase, 200 caractères au plus"}}"""


def message_controle(offre: dict) -> str:
    annonce = (offre.get("description") or "")[:MAX_CARACTERES_ANNONCE]
    return (
        f"Annonceur : {offre.get('recruiter') or 'non précisé'}\n"
        f"Intitulé du poste : {offre.get('title') or ''}\n\n"
        f"Annonce :\n{annonce}"
    )


def controler_employeur(client, referentiel: dict, offre: dict) -> dict:
    """Renvoie un verdict normalisé ; toute réponse hors référentiel devient un doute."""
    reponse = client.demander_json(consigne_controle(referentiel), message_controle(offre), 700)
    verdict = reponse.get("verdict")
    secteur = reponse.get("secteur")
    type_structure = reponse.get("type_structure")
    motif = str(reponse.get("motif") or "")[:200]
    if verdict not in {"admis", "refuse", "doute"}:
        verdict, motif = "doute", "Réponse du contrôle hors format"
    if verdict == "admis" and (
        secteur not in codes_secteurs(referentiel)
        or type_structure not in referentiel["types_structure"]
    ):
        verdict, motif = "doute", "Admis sans secteur ou type de structure valide"
    final = reponse.get("employeur_final")
    est_cabinet = bool(reponse.get("est_cabinet"))
    if est_cabinet and not (isinstance(final, str) and final.strip()):
        verdict, final = "doute", None
    return {
        "est_cabinet": est_cabinet,
        "employeur_final": final.strip() if isinstance(final, str) and final.strip() else None,
        "verdict": verdict,
        "secteur": secteur if verdict == "admis" else "",
        "type_structure": type_structure if verdict == "admis" else "",
        "motif": motif,
    }
