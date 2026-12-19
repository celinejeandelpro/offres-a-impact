"""LinkedIn : la page d'une offre n'est ouverte que si son intitulé correspond à un mot-clé."""
from types import SimpleNamespace

from bs4 import BeautifulSoup
from jobspy.linkedin import LinkedIn

from veille.sources import collecte_jobspy


def _carte(titre):
    html = (f'<li><h3 class="base-search-card__title">{titre}</h3>'
            '<h4 class="base-search-card__subtitle"><a href="https://exemple.org/c">Acme</a></h4>'
            '<span class="job-search-card__location">Paris, France</span><time datetime="2026-11-06"></time></li>')
    return BeautifulSoup(html, "html.parser")


def _linkedin():
    appels = []
    session = SimpleNamespace(get=lambda url: appels.append(url) or (_ for _ in ()).throw(RuntimeError("hors test")))
    ln = LinkedIn.__new__(LinkedIn)
    ln.scraper_input = SimpleNamespace(fetch_description=True, description_format=None, country_indeed=None)
    ln.base_url = "https://exemple.org"
    ln.session = session
    ln.log = SimpleNamespace(warning=lambda *a, **k: None)
    return ln, appels


def test_la_page_n_est_ouverte_que_pour_un_titre_retenu(monkeypatch):
    monkeypatch.setattr(collecte_jobspy, "_MOTS_CLES", ["directeur général"])
    monkeypatch.setattr(collecte_jobspy.reglages, "LINKEDIN_ATTENTE_FICHE_SECONDES", (0, 0))
    collecte_jobspy._reinitialiser_fiches()
    ln, appels = _linkedin()
    offre = ln._process_job(_carte("Chargé de communication"), "1")
    assert appels == [] and offre.title == "Chargé de communication"
    # La page de l'offre retenue est refusée (exception) : elle est relancée une fois,
    # puis l'offre est gardée sans description et comptée comme refusée.
    offre = ln._process_job(_carte("Directeur général"), "2")
    assert appels == ["https://exemple.org/jobs/view/2"] * 2
    assert offre.title == "Directeur général" and collecte_jobspy._fiches_refusees["n"] == 1


def test_les_reprises_de_pages_sont_plafonnees(monkeypatch):
    monkeypatch.setattr(collecte_jobspy, "_MOTS_CLES", ["directeur général"])
    monkeypatch.setattr(collecte_jobspy.reglages, "LINKEDIN_ATTENTE_FICHE_SECONDES", (0, 0))
    monkeypatch.setattr(collecte_jobspy.reglages, "LINKEDIN_REPRISES_FICHES_MAX", 1)
    collecte_jobspy._reinitialiser_fiches()
    ln, appels = _linkedin()
    ln._process_job(_carte("Directeur général"), "1")
    ln._process_job(_carte("Directeur général"), "2")
    assert len(appels) == 3                      # 2 + 1 seule reprise
    assert collecte_jobspy._fiches_refusees["n"] == 2


def test_une_page_deja_lue_n_est_pas_rouverte(monkeypatch):
    monkeypatch.setattr(collecte_jobspy, "_MOTS_CLES", ["directeur général"])
    collecte_jobspy._reinitialiser_fiches()
    appels = []
    monkeypatch.setattr(collecte_jobspy, "_original_fetch_details",
                        lambda self, job_id: appels.append(job_id) or {"description": f"texte {job_id}"})
    ln, _ = _linkedin()
    # La même offre trouvée par trois recherches : sa page n'est lue qu'une fois.
    for _ in range(3):
        offre = ln._process_job(_carte("Directeur général"), "7")
    assert appels == ["7"] and offre.description == "texte 7"
    assert collecte_jobspy._fiches_refusees["evitees"] == 2


def test_une_page_refusee_n_est_pas_redemandee_sans_fin(monkeypatch):
    monkeypatch.setattr(collecte_jobspy, "_MOTS_CLES", ["directeur général"])
    monkeypatch.setattr(collecte_jobspy.reglages, "LINKEDIN_ATTENTE_FICHE_SECONDES", (0, 0))
    collecte_jobspy._reinitialiser_fiches()
    ln, appels = _linkedin()
    for _ in range(3):
        ln._process_job(_carte("Directeur général"), "8")
    assert len(appels) == 2                      # 1re demande + 1 reprise, puis plus rien
    assert collecte_jobspy._fiches_refusees["n"] == 1   # comptée une seule fois
