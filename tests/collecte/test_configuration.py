"""La configuration (config/*.yml) se lit et reste cohérente avec le code."""
from veille import exclusion_intitules, lecture_config as config, sources


def test_les_recherches_sont_chargees():
    assert len(config.RECHERCHES) > 10
    assert all({"term", "ft"} <= set(r) for r in config.RECHERCHES)


def test_toutes_les_sources_du_code_sont_dans_sources_yml():
    cles_code = {"indeed", "linkedin"} | {cle for cle, _, _ in sources.FETCHERS}
    assert cles_code == set(config._ACTIVES), "config/sources.yml et veille/sources/__init__.py ne listent pas les mêmes sources"


def test_les_plafonds_visent_des_sources_existantes_et_se_lisent():
    cles = set(config._ACTIVES)
    assert set(config._PLAFONDS) <= cles, set(config._PLAFONDS) - cles
    assert config.plafond("indeed", "resultats_par_recherche", 0) == 40
    assert config.plafond("source_inconnue", "max_pages", 7) == 7      # absent : valeur par défaut


def test_pre_tri_ecarte_stage_junior_assistant():
    for titre in ("Stage chef de projet", "Responsable junior", "Assistante de direction", "Alternance direction financière"):
        assert exclusion_intitules.intitule_exclu(titre), titre


def test_pre_tri_garde_les_postes_de_direction():
    for titre in ("Directeur général", "COO", "Head of Operations", "Directeur de la transformation", "early stage COO"):
        assert not exclusion_intitules.intitule_exclu(titre), titre


def test_aucune_exclusion_par_metier():
    # Outil public : seul le niveau de poste est filtré, jamais la fonction.
    for titre in ("Consultant senior", "Ingénieur logiciel", "Directeur commercial", "Directrice des achats"):
        assert not exclusion_intitules.intitule_exclu(titre), titre


def test_collecte_sur_la_france_entiere():
    assert config.ZONE_NATIONALE and config.ZONE_PARIS == "France" and not config.ZONE_TELETRAVAIL