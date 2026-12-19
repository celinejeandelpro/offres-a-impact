import json
from datetime import date

from impact.publication_fiches import fiches_a_servir, publier


def ecrire(depot, nom, fiches):
    dossier = depot / "data" / "impact" / "fiches"
    dossier.mkdir(parents=True, exist_ok=True)
    (dossier / nom).write_text(json.dumps(fiches), encoding="utf-8")


def test_seules_les_fiches_de_moins_de_30_jours_sont_servies(tmp_path):
    ecrire(tmp_path, "fiches_2026-12-18.json", [
        {"id": "a", "date_collecte": "2026-11-18"}, {"id": "b", "date_collecte": "2026-11-19"},
        {"id": "c", "date_collecte": "2026-12-18"},
    ])
    assert [f["id"] for f in fiches_a_servir(tmp_path, date(2026, 12, 19))] == ["c", "b"]


def test_une_fiche_reproduite_n_est_servie_qu_une_fois(tmp_path):
    ecrire(tmp_path, "fiches_2026-12-18.json", [{"id": "a", "date_collecte": "2026-12-10", "v": 1}])
    ecrire(tmp_path, "fiches_2026-12-19.json", [{"id": "a", "date_collecte": "2026-12-10", "v": 2}])
    (fiche,) = fiches_a_servir(tmp_path, date(2026, 12, 19))
    assert fiche["v"] == 2


def test_publier_ecrit_fiches_et_referentiel(tmp_path):
    ecrire(tmp_path, "fiches_2026-12-18.json", [{"id": "a", "date_collecte": "2026-12-18"}])
    bilan = publier(tmp_path, tmp_path / "sortie", date(2026, 12, 19))
    assert bilan["fiches_servies"] == 1
    referentiel = json.loads((tmp_path / "sortie" / "referentiel.json").read_text(encoding="utf-8"))
    assert len(referentiel["secteurs"]) == 18 and referentiel["version_application"]
