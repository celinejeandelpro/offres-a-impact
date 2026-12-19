"""Exclusion sur l'intitulé : offres écartées dès la collecte (stage, junior, expression exclue…), avant toute notation.

Les listes sont dans config/mots-exclus.yml (pour ajouter ou retirer un mot : là seulement) ; la collecte
l'applique à toutes les sources, et certaines sources s'en servent pour ne pas ouvrir le détail des offres
déjà exclues (Animal Advocacy Careers, Hellowork)."""

import re

from veille import lecture_config as config
from veille.filtrage_titres import sans_accents

PRE_TRI_TITRE_RE = re.compile("|".join(config.PRE_TRI_MOTIFS_TITRE), re.IGNORECASE)
PRE_TRI_EXPRESSIONS = config.PRE_TRI_EXPRESSIONS
_MOTIFS_EXPRESSIONS = []
if PRE_TRI_EXPRESSIONS:
    _MOTIFS_EXPRESSIONS.append(
        r"(?<![a-z0-9])(?:" + "|".join(re.escape(e) for e in PRE_TRI_EXPRESSIONS) + r")(?![a-z0-9])")
if config.PRE_TRI_CONSULTANTS:
    # Consultant(e)(s) exclu, sauf « consultant interne ».
    _MOTIFS_EXPRESSIONS.append(r"(?<![a-z0-9])consultant(?:e|s|es)?(?![a-z0-9])(?! interne)")
# Sans expression à exclure : un motif qui ne correspond à rien.
PRE_TRI_EXPRESSIONS_RE = re.compile("|".join(_MOTIFS_EXPRESSIONS) or r"(?!)")


def intitule_exclu(titre: str) -> bool:
    """Vrai si l'intitulé relève du pré-tri (stage, junior… ou expression exclue)."""
    titre = str(titre or "")
    return bool(PRE_TRI_TITRE_RE.search(titre) or PRE_TRI_EXPRESSIONS_RE.search(sans_accents(titre)))
