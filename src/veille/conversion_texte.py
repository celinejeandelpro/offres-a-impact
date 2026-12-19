"""Conversion de texte : HTML simple vers texte brut."""

import re


def html_vers_texte(text: str | None) -> str:
    """Convertit du HTML simple en texte brut (paragraphes conservés)."""
    if not text:
        return ""
    txt = re.sub(r"<br\s*/?>", "\n", text, flags=re.IGNORECASE)    # <br> → saut de ligne simple
    txt = re.sub(r"</p>", "\n\n", txt, flags=re.IGNORECASE)        # fin de paragraphe → double saut
    txt = re.sub(r"<[^>]+>", "", txt)                              # toutes les autres balises → supprimées
    txt = re.sub(r"\s*\n\s*", "\n", txt)                           # espaces autour des \n compactés
    txt = re.sub(r"\n{3,}", "\n\n", txt)                           # max 2 \n consécutifs
    return txt.strip()
