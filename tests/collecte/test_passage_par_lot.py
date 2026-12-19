"""Collecte LinkedIn à part, en lots : sélection des sources, des mots-clés et de l'état par variables d'environnement."""
import importlib

from veille import lecture_config


def _recharger(monkeypatch, **env):
    for nom in ("VEILLE_SOURCES", "VEILLE_SOURCES_EXCLUES", "VEILLE_LOT"):
        monkeypatch.delenv(nom, raising=False)
    for nom, valeur in env.items():
        monkeypatch.setenv(nom, valeur)
    return importlib.reload(lecture_config)


def test_sans_variable_collecte_complete(monkeypatch):
    cfg = _recharger(monkeypatch)
    assert cfg.source_active("linkedin") and cfg.source_active("indeed")
    assert cfg.recherches_du_lot(cfg.RECHERCHES) == cfg.RECHERCHES
    assert cfg.cle_etat("linkedin") == "linkedin"
    assert cfg.BILAN_FILE.name == "bilan_dernier_passage.json"
    importlib.reload(lecture_config)


def test_collecte_principale_sans_linkedin(monkeypatch):
    cfg = _recharger(monkeypatch, VEILLE_SOURCES_EXCLUES="linkedin")
    assert not cfg.source_active("linkedin")
    assert cfg.source_active("indeed") and cfg.source_active("france_travail")
    assert cfg.BILAN_FILE.name == "bilan_dernier_passage.json"
    _recharger(monkeypatch)


def test_lots_linkedin_couvrent_tous_les_mots_cles_une_fois(monkeypatch):
    cfg = _recharger(monkeypatch, VEILLE_SOURCES="linkedin", VEILLE_LOT="1/2")
    assert cfg.source_active("linkedin") and not cfg.source_active("indeed")
    lot1 = [r["term"] for r in cfg.recherches_du_lot(cfg.RECHERCHES)]
    assert cfg.cle_etat("linkedin") == "linkedin_lot1"
    assert cfg.BILAN_FILE.name == "bilan_dernier_passage_linkedin-lot1.json"
    cfg = _recharger(monkeypatch, VEILLE_SOURCES="linkedin", VEILLE_LOT="2/2")
    lot2 = [r["term"] for r in cfg.recherches_du_lot(cfg.RECHERCHES)]
    tous = [r["term"] for r in cfg.RECHERCHES]
    assert sorted(lot1 + lot2) == sorted(tous) and not set(lot1) & set(lot2)
    assert cfg.cle_etat("linkedin") == "linkedin_lot2"
    _recharger(monkeypatch)
