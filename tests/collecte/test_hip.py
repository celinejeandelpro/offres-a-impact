"""Source HIP : lecture de la liste d'offres dans la page du job board."""
from pathlib import Path

from veille.sources import collecte_hip as hip

PAGE = (Path(__file__).parent / "pages_exemples" / "hip_job_board.html").read_text(encoding="utf-8")


class _Reponse:
    status_code = 200
    text = PAGE

    def raise_for_status(self):
        pass


class _Ctx:
    max_desc = 2500
    searches = [{"term": "managing director", "ft": False}]
    erreurs: list = []
    ok_n = None

    def since(self, source):
        from datetime import datetime, timezone
        return datetime(2000, 1, 1, tzinfo=timezone.utc)

    def ok(self, source, n):
        self.ok_n = n

    def error(self, source, note="", fatal=False):
        self.erreurs.append(note)


def test_extraction_par_l_analyseur_html():
    roles = hip._hip_extract_roles(PAGE)
    assert [r["title"] for r in roles] == ["Managing Director", "Junior Intern"]


def test_extraction_de_secours_par_expression_reguliere(monkeypatch):
    # L'analyseur HTML ne trouve rien : la lecture de secours prend le relais.
    monkeypatch.setattr(hip, "BeautifulSoup", lambda *a, **k: type("B", (), {"find": lambda self, *x: None})())
    roles = hip._hip_extract_roles(PAGE)
    assert len(roles) == 2


def test_page_sans_liste_donne_none():
    assert hip._hip_extract_roles("<html><title>Just a moment</title></html>") is None


def test_fetch_garde_la_direction_europe_et_ecarte_le_junior(monkeypatch):
    monkeypatch.setattr(hip, "get", lambda session, url, **kw: _Reponse())
    ctx = _Ctx()
    offres = hip.fetch_hip(ctx)
    assert [o["title"] for o in offres] == ["Managing Director"]
    assert ctx.ok_n == 2


class _ReponseSansListe(_Reponse):
    text = "<html><title>Job Board | High Impact Professionals</title><hip-job-board logos-data='{}'></hip-job-board></html>"


def test_liste_absente_de_la_page_lue_par_navigateur(monkeypatch):
    # Depuis le 02/12/2026, la liste est ajoutée par un script : lecture par navigateur.
    monkeypatch.setattr(hip, "get", lambda session, url, **kw: _ReponseSansListe())
    monkeypatch.setattr(hip, "_hip_roles_par_navigateur", lambda: hip._hip_extract_roles(PAGE))
    ctx = _Ctx()
    offres = hip.fetch_hip(ctx)
    assert [o["title"] for o in offres] == ["Managing Director"] and ctx.ok_n == 2


def test_echec_du_navigateur_est_une_erreur(monkeypatch):
    monkeypatch.setattr(hip, "get", lambda session, url, **kw: _ReponseSansListe())

    def echec():
        raise TimeoutError("roles-data jamais ajouté")

    monkeypatch.setattr(hip, "_hip_roles_par_navigateur", echec)
    ctx = _Ctx()
    ctx.erreurs = []
    assert hip.fetch_hip(ctx) == []
    assert "navigateur : TimeoutError" in ctx.erreurs[0]
