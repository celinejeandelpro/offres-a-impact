"""Filtre par mots-clés des sources sans moteur de recherche (veille.filtrage_titres.titre_correspond)."""
from veille.filtrage_titres import titre_correspond

TERMES = ["directeur général", "DG", "head operations", "chief operating officer", "VP strategy",
          "directrice stratégie"]


def test_tous_les_mots_du_terme_doivent_figurer():
    assert titre_correspond("Directeur Général Adjoint", TERMES)
    assert not titre_correspond("Directeur commercial", TERMES)      # « général » manque


def test_mots_vides_accents_et_pluriel_ignores():
    assert titre_correspond("Head of Operations", TERMES)            # « of » ignoré
    assert titre_correspond("Head of Operation", TERMES)             # singulier / pluriel
    assert titre_correspond("Directeur General", TERMES)             # accent ignoré
    assert titre_correspond("DIRECTEUR GÉNÉRAL H/F", TERMES)         # casse et suffixe ignorés


def test_ordre_indifferent():
    assert titre_correspond("Operations, Head", TERMES)


def test_feminin_et_acronymes_non_unifies():
    assert not titre_correspond("Directrice générale", ["directeur général"])
    assert not titre_correspond("Vice President Strategy", TERMES)   # « VP » n'est pas « vice president »
    assert titre_correspond("VP Strategy EMEA", TERMES)


def test_rien_ne_correspond_sans_terme_ou_sans_titre():
    assert not titre_correspond("Directeur général", [])
    assert not titre_correspond("", TERMES)
