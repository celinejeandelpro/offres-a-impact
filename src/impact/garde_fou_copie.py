"""Garde-fou anti-copie : aucun champ d'une fiche ne reprend 12 mots consécutifs de l'annonce."""
from __future__ import annotations

import re
import unicodedata

MOTS_CONSECUTIFS = 12
CHAMPS_REPRIS_TELS_QUELS = {"id", "lien", "source", "intitule", "employeur"}


def _mots(texte: str) -> list[str]:
    texte = unicodedata.normalize("NFKD", texte or "")
    texte = "".join(c for c in texte if not unicodedata.combining(c)).lower()
    return re.findall(r"[a-z0-9]+", texte)


def _textes(valeur):
    if isinstance(valeur, str):
        yield valeur
    elif isinstance(valeur, dict):
        for v in valeur.values():
            yield from _textes(v)
    elif isinstance(valeur, list):
        for v in valeur:
            yield from _textes(v)


def champs_copies(fiche: dict, annonce: str, n: int = MOTS_CONSECUTIFS) -> list[str]:
    """Renvoie les champs de la fiche qui reprennent n mots consécutifs de l'annonce."""
    mots_annonce = _mots(annonce)
    sequences = {tuple(mots_annonce[i : i + n]) for i in range(len(mots_annonce) - n + 1)}
    fautifs = []
    for champ, valeur in fiche.items():
        if champ in CHAMPS_REPRIS_TELS_QUELS:
            continue
        for texte in _textes(valeur):
            mots = _mots(texte)
            if any(tuple(mots[i : i + n]) in sequences for i in range(len(mots) - n + 1)):
                fautifs.append(champ)
                break
    return fautifs
