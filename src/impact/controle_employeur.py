"""Contrôle de l'impact : classe un employeur selon la définition du référentiel."""
from __future__ import annotations

import re

from .lecture_referentiel import codes_secteurs

MAX_CARACTERES_ANNONCE = 3500
SITES_SPECIALISES = {
    "jobs_makesense", "80000hours", "probablygood", "ea_opportunities", "aac", "hip", "idealist",
    "orientation_durable", "apecita", "climatebase",
}
_SANS_NOM = re.compile(r"^(un|une|des|notre|nos|le client|client|confidentiel|anonyme)\b", re.IGNORECASE)


def schema_controle(referentiel: dict) -> dict:
    return {
        "type": "object",
        "properties": {
            "est_cabinet": {"type": "boolean"},
            "employeur_final": {"type": ["string", "null"]},
            "verdict": {"type": "string", "enum": ["admis", "refuse", "doute"]},
            "secteur": {"type": ["string", "null"], "enum": codes_secteurs(referentiel) + [None]},
            "type_structure": {"type": ["string", "null"], "enum": referentiel["types_structure"] + [None]},
            "motif": {"type": "string", "description": "Une phrase, 200 caractères au plus."},
        },
        "required": ["est_cabinet", "employeur_final", "verdict", "secteur", "type_structure", "motif"],
    }


def consigne_controle(referentiel: dict) -> str:
    secteurs = "\n".join(
        f"- {s['code']} : {s['libelle']} ({s['precision']})" for s in referentiel["secteurs"]
    )
    admis = "\n".join(f"- {t}" for t in referentiel["types_admis"])
    exclus = "\n".join(f"- {t}" for t in referentiel["non_servi"])
    return f"""Tu contrôles si un EMPLOYEUR relève de l'emploi « à impact », selon une définition stricte.

Un employeur est « admis » seulement si son activité PRINCIPALE relève d'un des secteurs ci-dessous
ET s'il est d'un type admis.

Secteurs :
{secteurs}

Types admis :
{admis}

Jamais admis :
{exclus}

Règles :
- Tu juges l'employeur, jamais le poste : le verdict doit valoir pour toutes ses offres.
  Un poste RSE dans une entreprise classique est « refuse ».
- Un ministère, une collectivité, un établissement public ou une organisation internationale
  est « admis » dans le secteur citoyennete-service-public, sauf si un autre secteur le décrit
  mieux (un hôpital public : sante-handicap-grand-age). Le service public culturel (musée,
  bibliothèque publics) est admis. La défense et les armées sont « refuse ».
- Une association ou une fondation est « admis » dans le secteur de son activité principale.
- Une organisation à but non lucratif étrangère (ONG, « nonprofit », « charity », institut de
  recherche ou groupe de réflexion sans but lucratif) compte comme une association, même si tu
  ne connais pas son statut juridique exact. Une offre venue d'un site spécialisé dans l'impact
  rend ce statut probable ; il te reste à vérifier que son activité relève d'un secteur.
- Une entreprise à but lucratif n'est « admis » que si DEUX conditions sont réunies : son
  activité principale relève d'un secteur, ET son engagement est vérifiable (agrément ESUS,
  société à mission ou B Corp CITÉS DANS L'ANNONCE, ou statut d'intérêt général fixé par la loi).
  Un label que tu crois connaître mais que l'annonce ne cite pas ne suffit pas : « doute ».
  Une société à mission dont l'activité ne relève d'aucun secteur (assurance, club automobile,
  conseil généraliste) est « refuse ». Sans engagement vérifiable, l'entreprise est « refuse »,
  même si son activité relève d'un secteur (clinique privée, laboratoire, soutien scolaire).
- Le secteur citoyennete-service-public est réservé au service public et aux associations
  d'engagement citoyen : jamais une entreprise.
- « doute » si tu hésites réellement ou si l'annonce ne permet pas de savoir qui est l'employeur.
- Si l'annonceur est un cabinet de recrutement, un cabinet de conseil ou un site d'emploi qui
  recrute pour un client, est_cabinet vaut true. Si le client est désigné par son NOM,
  employeur_final est ce nom et tu juges ce client. Un client décrit sans son nom
  (« un bailleur social », « notre client ») n'est pas nommé : employeur_final vaut null
  et le verdict est « doute ».
- Si verdict vaut « admis », secteur et type_structure sont obligatoires ; sinon ils valent null.
- N'invente rien : appuie-toi sur l'annonce et sur ce que tu sais de façon certaine de l'employeur.

Réponds avec l'outil « repondre »."""


def message_controle(offre: dict) -> str:
    annonce = (offre.get("description") or "")[:MAX_CARACTERES_ANNONCE]
    return (
        f"Annonceur : {offre.get('recruiter') or 'non précisé'}\n"
        f"Site d'origine : {offre.get('site') or 'non précisé'}"
        f"{' (site spécialisé dans l’impact)' if offre.get('site') in SITES_SPECIALISES else ''}\n"
        f"Intitulé du poste : {offre.get('title') or ''}\n\n"
        f"Annonce :\n{annonce}"
    )


def controler_employeur(client, referentiel: dict, offre: dict) -> dict:
    """Renvoie un verdict normalisé ; toute réponse hors référentiel devient un doute."""
    reponse = client.demander_json(
        consigne_controle(referentiel), message_controle(offre), 700, schema_controle(referentiel)
    )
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
    if verdict == "admis" and type_structure == "entreprise" and secteur == "citoyennete-service-public":
        verdict, motif = "refuse", "Entreprise classée en service public : hors secteur"
    final = reponse.get("employeur_final")
    if isinstance(final, str) and _SANS_NOM.match(final.strip()):
        final = None  # « un bailleur social », « notre client » : le client n'est pas nommé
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
