"""Blocages LinkedIn (code 429) : détection, reprise, date de dernier succès non avancée, alerte."""
from datetime import datetime, timedelta, timezone

import pandas as pd

from veille import suivi_sources
from veille.sources import collecte_jobspy


def _df(n, erreur=None, debut=0):
    df = pd.DataFrame({"title": [f"Directeur général {i}" for i in range(debut, debut + n)],
                       "company": ["Acme"] * n,
                       "job_url": [f"https://www.linkedin.com/jobs/view/{i}" for i in range(debut, debut + n)]})
    df.attrs = {"errors": {"linkedin": erreur} if erreur else {}, "warnings": {}}
    return df


class _Ctx:
    searches = [{"term": "directeur général", "ft": True}]

    def __init__(self):
        self.ok_calls, self.bloque_calls = [], []
        self._stats = {"reprises": 0, "descriptions_refusees": 0}

    def since(self, source):
        return datetime.now(timezone.utc) - timedelta(hours=5)

    def ok(self, source, n):
        self.ok_calls.append((source, n))

    def bloque(self, source, n, note=""):
        self.bloque_calls.append((source, n))

    def error(self, source, note="", fatal=False):
        raise AssertionError(note)

    def plafond(self, source, detail=""):
        pass

    def stats(self, source):
        return self._stats


def _preparer(monkeypatch, reponses, budget_minutes=15):
    """Une seule recherche (Paris) sur LinkedIn ; scrape_jobs renvoie successivement `reponses`."""
    monkeypatch.setattr(collecte_jobspy, "SITES", ["linkedin"])
    monkeypatch.setattr(collecte_jobspy, "REMOTE_CONFIG", {})
    # Deux passages par mot-clé, pour éprouver l'enchaînement après un blocage (la collecte publique
    # n'en fait qu'un : voir test_la_collecte_publique_fait_un_seul_passage).
    monkeypatch.setattr(collecte_jobspy, "PASSAGES", [("Paris", {}), ("télétravail", {})])
    attentes = []
    monkeypatch.setattr(collecte_jobspy.time, "sleep", lambda s: attentes.append(s))
    monkeypatch.setattr(collecte_jobspy.reglages, "LINKEDIN_BUDGET_REPRISES_MINUTES", budget_minutes)
    appels = []

    def faux_scrape(**parametres):
        appels.append(parametres)
        return reponses[len(appels) - 1]

    monkeypatch.setattr(collecte_jobspy, "scrape_jobs", faux_scrape)
    return appels, attentes


def test_recherche_bloquee_puis_reprise_reussie(monkeypatch):
    # Deux passages (Paris, télétravail) : le premier bloqué puis repris avec succès.
    reponses = [_df(10, "response status code 429 (blocked: use a proxy)"), _df(25), _df(5)]
    appels, attentes = _preparer(monkeypatch, reponses)
    ctx = _Ctx()
    dfs = collecte_jobspy.fetch_jobspy(ctx)
    assert len(appels) == 3
    assert ctx.bloque_calls == [] and ctx.ok_calls == [("linkedin", 25), ("linkedin", 5)]
    assert ctx._stats["reprises"] == 1
    assert len(dfs[0]) == 25                     # 10 premières offres + 25 de la reprise, sans doublon
    assert collecte_jobspy.reglages.LINKEDIN_ATTENTE_REPRISE_SECONDES in attentes
    assert len(attentes) == 2                    # attente de reprise + pause avant la 2e recherche


def test_recherche_toujours_bloquee_est_comptee(monkeypatch):
    erreur = "response status code 429 (blocked: use a proxy)"
    reponses = [_df(10, erreur), _df(20, erreur, debut=5), _df(3)]
    _preparer(monkeypatch, reponses)
    ctx = _Ctx()
    dfs = collecte_jobspy.fetch_jobspy(ctx)
    assert ctx.bloque_calls == [("linkedin", 25)]    # offres des deux essais réunies (0-24)
    assert ctx.ok_calls == [("linkedin", 3)]
    assert len(dfs[0]) == 25


def test_sans_budget_pas_de_reprise(monkeypatch):
    reponses = [_df(0, "response status code 429 (blocked: use a proxy)"), _df(3)]
    appels, attentes = _preparer(monkeypatch, reponses, budget_minutes=0)
    ctx = _Ctx()
    collecte_jobspy.fetch_jobspy(ctx)
    assert len(appels) == 2 and ctx.bloque_calls == [("linkedin", 0)] and ctx._stats["reprises"] == 0


def test_une_fin_de_resultats_normale_n_est_pas_un_blocage():
    assert collecte_jobspy._erreur_blocage(_df(0), "linkedin") == ""
    assert collecte_jobspy._erreur_blocage(_df(4, "unexpected page with no jobs (blocked?)"), "linkedin")


def _stats_vierges(monkeypatch):
    stats = {"linkedin": {"requetes": 0, "erreurs": 0, "offres": 0, "echec_total": False, "note": "",
                          "bloquees": 0, "reprises": 0, "descriptions_refusees": 0}}
    monkeypatch.setattr(suivi_sources, "SOURCE_STATS", stats)
    return stats


def test_source_bloquee_en_partie_est_incomplete_pas_en_echec(monkeypatch):
    _stats_vierges(monkeypatch)
    suivi_sources.record_ok("linkedin", 30)
    suivi_sources.record_blocked("linkedin", 10, "recherche bloquée")
    assert suivi_sources.source_incomplete("linkedin")
    assert not suivi_sources.source_failed("linkedin")


def test_source_entierement_bloquee_est_en_echec(monkeypatch):
    _stats_vierges(monkeypatch)
    suivi_sources.record_blocked("linkedin", 0, "recherche bloquée")
    assert suivi_sources.source_failed("linkedin")
    assert not suivi_sources.source_incomplete("linkedin")


def test_alerte_si_plus_de_la_moitie_des_recherches_bloquees(monkeypatch):
    stats = _stats_vierges(monkeypatch)
    stats["linkedin"].update(requetes=172, bloquees=83)
    assert suivi_sources.sources_incompletes_a_alerter(["linkedin"]) == []
    stats["linkedin"].update(bloquees=90)
    assert suivi_sources.sources_incompletes_a_alerter(["linkedin"]) == ["linkedin"]


def test_date_gardee_seulement_si_recente(monkeypatch):
    def runs(heures):
        return lambda: {"linkedin": (suivi_sources.RUN_STARTED_AT - timedelta(hours=heures)).isoformat()}

    monkeypatch.setattr(suivi_sources, "_load_last_runs", runs(24))
    assert suivi_sources.incompletes_a_reprendre(["linkedin"]) == ["linkedin"]
    monkeypatch.setattr(suivi_sources, "_load_last_runs", runs(50))
    assert suivi_sources.incompletes_a_reprendre(["linkedin"]) == []


def test_la_collecte_publique_fait_un_seul_passage():
    # France entière : pas de second passage « télétravail », ces offres viennent avec le premier.
    assert collecte_jobspy.PASSAGES == [("France", {})]
