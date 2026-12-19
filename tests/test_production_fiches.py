"""Tests hors ligne : Claude est remplacé par un faux client, aucune requête ne part."""
import csv
import json

import pytest

from impact.appel_claude import PlafondAtteint, extraire_json, ReponseIllisible
from impact.controle_employeur import controler_employeur
from impact.garde_fou_copie import champs_copies
from impact.lecture_referentiel import lire_referentiel
from impact.production_fiches import produire, REGLAGES_PAR_DEFAUT
from impact.normalisation_fiche import normaliser_extraction
from impact.registre_employeurs import RegistreEmployeurs, cle_employeur
from impact.validation_fiche import valider_extraction

REF = lire_referentiel()

EXTRAIT = {
    "famille_poste": "direction-generale", "niveau": "direction", "rattachement": "conseil-administration",
    "perimetre": "pays", "adjoint": False, "equipe": "21-a-100",
    "missions": ["Piloter la stratégie", "Gérer le budget", "Animer les équipes"],
    "competences": ["Management", "Gestion financière", "Plaidoyer"],
    "resume": "Direction d'une association d'insertion de taille moyenne, sous l'autorité du conseil.",
    "experience_min_ans": 10, "diplome": "bac-plus-5-exige",
    "langues": [{"langue": "anglais", "niveau": "professionnel"}], "deplacements": "occasionnels",
    "employeur_activite": "Association d'insertion par l'activité économique.",
    "secteur_secondaire": None, "labels": [], "taille": "50-a-249",
    "lieu": {"ville": "Lyon", "departement": "Rhône", "region": "Auvergne-Rhône-Alpes", "pays": "France"},
    "teletravail": "partiel", "teletravail_france": "non-precise",
    "salaire": {"min": 70000, "max": 85000, "devise": "EUR", "periode": "annuel"},
    "contrat": "cdi", "temps_travail": "temps-plein", "date_limite": None,
}


class FauxClient:
    """Répond selon l'annonceur lu dans le message ; compte les appels comme le vrai client."""

    def __init__(self, verdicts, max_appels=100, extrait=EXTRAIT):
        self.verdicts, self.max_appels, self.extrait = verdicts, max_appels, extrait
        self.appels = self.jetons_entree = self.jetons_sortie = 0

    def demander_json(self, systeme, message, max_jetons=0, schema=None):
        if self.appels >= self.max_appels:
            raise PlafondAtteint()
        self.appels += 1
        if message.startswith("Annonceur :"):
            nom = message.split("\n")[0].removeprefix("Annonceur : ")
            return dict(self.verdicts[nom])
        return json.loads(json.dumps(self.extrait))


ADMIS = {"est_cabinet": False, "employeur_final": None, "verdict": "admis",
         "secteur": "insertion-emploi-formation", "type_structure": "association", "motif": "Association d'insertion"}
REFUSE = {"est_cabinet": False, "employeur_final": None, "verdict": "refuse",
          "secteur": None, "type_structure": None, "motif": "Éditeur de logiciels"}


ANNONCE = "Description du poste et de la structure. " * 8


def offre(n, annonceur, description=ANNONCE):
    return {"title": f"Directrice générale {n}", "recruiter": annonceur, "location": "Lyon",
            "date_posted": "2026-12-01", "description": description,
            "job_url": f"https://exemple.test/offre/{n}", "site": "exemple"}


def depot(tmp_path, offres, decisions=None):
    (tmp_path / "data" / "impact" / "collecte" / "offres").mkdir(parents=True)
    (tmp_path / "data" / "impact" / "collecte" / "offres" / "offres_2026-12-01.json").write_text(json.dumps(offres), encoding="utf-8")
    if decisions:
        (tmp_path / "config").mkdir()
        (tmp_path / "config" / "employeurs-decides.yml").write_text(decisions, encoding="utf-8")
    return tmp_path


def lancer(chemin, client):
    return produire(chemin, client, REF, dict(REGLAGES_PAR_DEFAUT), "2026-12-19")


def fiches(chemin):
    f = chemin / "data" / "impact" / "fiches" / "fiches_2026-12-19.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else []


def test_referentiel_compte_18_secteurs():
    assert len(REF["secteurs"]) == 18 and len(REF["familles_poste"]) == 15


def test_cle_employeur_ignore_accents_et_forme_juridique():
    assert cle_employeur("Société Générale SA") == cle_employeur("societe generale")


def test_extrait_de_reference_valide():
    assert valider_extraction(EXTRAIT, REF) == []


def test_valeur_hors_liste_refusee():
    assert valider_extraction({**EXTRAIT, "niveau": "cadre", "missions": ["une"]}, REF) == ["niveau", "missions"]


def test_seul_l_employeur_admis_est_servi(tmp_path):
    d = depot(tmp_path, [offre(1, "Asso Insertion"), offre(2, "Logiciels SA")])
    bilan = lancer(d, FauxClient({"Asso Insertion": ADMIS, "Logiciels SA": REFUSE}))
    assert bilan["resultats"] == {"fiche": 1, "refuse": 1}
    (fiche,) = fiches(d)
    assert fiche["employeur"] == "Asso Insertion" and fiche["secteur"] == "insertion-emploi-formation"
    assert "description" not in fiche


def test_employeur_juge_une_seule_fois(tmp_path):
    d = depot(tmp_path, [offre(1, "Logiciels SA"), offre(2, "Logiciels SA"), offre(3, "Logiciels SA")])
    client = FauxClient({"Logiciels SA": REFUSE})
    lancer(d, client)
    assert client.appels == 1


def test_doute_non_servi_et_liste_a_trancher(tmp_path):
    doute = {**REFUSE, "verdict": "doute", "motif": "Activité incertaine"}
    d = depot(tmp_path, [offre(1, "Mystère")])
    bilan = lancer(d, FauxClient({"Mystère": doute}))
    assert fiches(d) == [] and bilan["employeurs_en_doute"] == 1
    lignes = list(csv.DictReader(open(d / "data" / "impact" / "a-trancher.csv", encoding="utf-8")))
    assert lignes[0]["nom"] == "Mystère"


def test_admis_sans_secteur_valide_devient_doute():
    client = FauxClient({"X": {**ADMIS, "secteur": "mode"}})
    assert controler_employeur(client, REF, offre(1, "X"))["verdict"] == "doute"


def test_decision_de_celine_prime_sans_appel(tmp_path):
    d = depot(tmp_path, [offre(1, "Asso Insertion")], "refuses:\n  - Asso Insertion\n")
    client = FauxClient({"Asso Insertion": ADMIS})
    bilan = lancer(d, client)
    assert client.appels == 0 and bilan["resultats"] == {"refuse": 1}


def test_cabinet_juge_l_employeur_final(tmp_path):
    cabinet = {**ADMIS, "est_cabinet": True, "employeur_final": "Asso Insertion"}
    sans_client = {**REFUSE, "est_cabinet": True, "employeur_final": None, "verdict": "admis"}
    d = depot(tmp_path, [offre(1, "Cabinet A"), offre(2, "Cabinet B")])
    bilan = lancer(d, FauxClient({"Cabinet A": cabinet, "Cabinet B": sans_client}))
    assert bilan["resultats"] == {"fiche": 1, "doute": 1}
    assert fiches(d)[0]["employeur"] == "Asso Insertion"
    registre = RegistreEmployeurs(d / "data" / "impact" / "employeurs.csv")
    assert registre.chercher("Cabinet A")["verdict"] == "cabinet"


def test_offre_hors_niveau_non_servie(tmp_path):
    d = depot(tmp_path, [offre(1, "Asso Insertion")])
    client = FauxClient({"Asso Insertion": ADMIS}, extrait={**EXTRAIT, "niveau": "confirme"})
    assert lancer(d, client)["resultats"] == {"hors-niveau": 1}


def test_fiche_qui_recopie_l_annonce_est_refusee(tmp_path):
    annonce = "Vous pilotez la stratégie de l'association et vous animez une équipe de trente personnes réparties sur trois sites, en lien étroit avec le conseil d'administration et les financeurs publics du territoire, dans le respect du projet associatif."
    d = depot(tmp_path, [offre(1, "Asso Insertion", annonce)])
    client = FauxClient({"Asso Insertion": ADMIS}, extrait={**EXTRAIT, "resume": annonce})
    assert lancer(d, client)["resultats"] == {"copie": 1} and fiches(d) == []


def test_garde_fou_tolere_onze_mots():
    annonce = "un deux trois quatre cinq six sept huit neuf dix onze douze treize"
    assert champs_copies({"resume": "un deux trois quatre cinq six sept huit neuf dix onze"}, annonce) == []
    assert champs_copies({"resume": annonce, "intitule": annonce}, annonce) == ["resume"]


def test_plafond_reporte_le_reste_puis_reprend(tmp_path):
    d = depot(tmp_path, [offre(n, f"Employeur {n}") for n in range(1, 5)])
    verdicts = {f"Employeur {n}": REFUSE for n in range(1, 5)}
    bilan = lancer(d, FauxClient(verdicts, max_appels=2))
    assert bilan["resultats"] == {"refuse": 2, "reportees": 2}
    bilan = lancer(d, FauxClient(verdicts))
    assert bilan["offres_a_traiter"] == 2 and bilan["resultats"] == {"refuse": 2}


def test_extraire_json_tolere_un_texte_autour():
    assert extraire_json('Voici : {"a": 1} fin') == {"a": 1}
    with pytest.raises(ReponseIllisible):
        extraire_json("pas de json")


def test_offre_sans_annonce_ecartee_sans_appel(tmp_path):
    d = depot(tmp_path, [offre(1, "Asso Insertion", "")])
    client = FauxClient({"Asso Insertion": ADMIS})
    assert lancer(d, client)["resultats"] == {"sans-annonce": 1} and client.appels == 0


def test_normalisation_rattrape_sans_inventer():
    brut = {**EXTRAIT, "teletravail": "hybride", "resume": "Phrase une. " * 60, "experience_min_ans": 10.0,
            "labels": ["b-corp", "autre"], "salaire": {"min": "70k", "max": None, "devise": "EUR", "periode": "annuel"},
            "missions": ["a b", "c d", "e f", "g h", "i j", "k l", "m n"], "date_limite": "fin janvier"}
    propre, corriges = normaliser_extraction(brut, REF)
    assert valider_extraction(propre, REF) == []
    assert propre["teletravail"] == "non-precise" and propre["salaire"] is None and propre["date_limite"] is None
    assert propre["labels"] == ["b-corp"] and len(propre["missions"]) == 5 and len(propre["resume"]) <= 400
    assert propre["experience_min_ans"] == 10 and "teletravail" in corriges


def test_niveau_inconnu_reste_invalide(tmp_path):
    d = depot(tmp_path, [offre(1, "Asso Insertion")])
    client = FauxClient({"Asso Insertion": ADMIS}, extrait={**EXTRAIT, "niveau": "cadre dirigeant"})
    bilan = lancer(d, client)
    assert bilan["resultats"] == {"invalide": 1} and bilan["champs_invalides"] == {"niveau": 1}


def test_client_decrit_sans_son_nom_reste_en_doute(tmp_path):
    anonyme = {**ADMIS, "est_cabinet": True, "employeur_final": "Un bailleur social"}
    d = depot(tmp_path, [offre(1, "Cabinet A")])
    assert lancer(d, FauxClient({"Cabinet A": anonyme}))["resultats"] == {"doute": 1}


def test_schemas_reprennent_les_listes_du_referentiel():
    from impact.controle_employeur import schema_controle
    from impact.extraction_fiche import schema_extraction
    assert schema_controle(REF)["properties"]["verdict"]["enum"] == ["admis", "refuse", "doute"]
    assert len(schema_controle(REF)["properties"]["secteur"]["enum"]) == 19
    extraction = schema_extraction(REF)
    assert extraction["properties"]["niveau"]["enum"] == REF["niveaux"]
    assert set(extraction["required"]) == set(extraction["properties"])


def test_decision_de_refus_retire_les_fiches_deja_servies(tmp_path):
    d = depot(tmp_path, [offre(1, "Asso Insertion")])
    lancer(d, FauxClient({"Asso Insertion": ADMIS}))
    assert len(fiches(d)) == 1
    (d / "config").mkdir()
    (d / "config" / "employeurs-decides.yml").write_text("refuses:\n  - Asso Insertion\n", encoding="utf-8")
    bilan = lancer(d, FauxClient({}))
    assert fiches(d) == [] and bilan["decisions_appliquees"]["fiches_retirees"] == 1


def test_decision_d_admission_remet_les_offres_en_file(tmp_path):
    d = depot(tmp_path, [offre(1, "Logiciels SA")])
    assert lancer(d, FauxClient({"Logiciels SA": REFUSE}))["resultats"] == {"refuse": 1}
    (d / "config").mkdir()
    (d / "config" / "employeurs-decides.yml").write_text(
        "admis:\n  - nom: Logiciels SA\n    secteur: climat-energie\n    type_structure: entreprise\n", encoding="utf-8")
    bilan = lancer(d, FauxClient({}))
    assert bilan["resultats"] == {"fiche": 1} and fiches(d)[0]["secteur"] == "climat-energie"


def test_site_de_confiance_admet_et_nomme_l_employeur_final(tmp_path):
    decisions = "sites_de_confiance:\n  - nom: Site Emploi\n    secteur: citoyennete-service-public\n    type_structure: etablissement-public-ou-collectivite\n"
    d = depot(tmp_path, [offre(1, "Site Emploi"), offre(2, "Site Emploi")], decisions)
    nomme = {**ADMIS, "est_cabinet": True, "employeur_final": "Asso Insertion"}
    client = FauxClient({"Site Emploi": nomme})
    assert lancer(d, client)["resultats"] == {"fiche": 2}
    assert {f["employeur"] for f in fiches(d)} == {"Asso Insertion"}
    anonyme = {**REFUSE, "est_cabinet": True, "employeur_final": None}
    d2 = depot(tmp_path / "b", [offre(3, "Site Emploi")], decisions)
    lancer(d2, FauxClient({"Site Emploi": anonyme}))
    (fiche,) = fiches(d2)
    assert fiche["employeur"] == "Site Emploi" and fiche["secteur"] == "citoyennete-service-public"


def test_entreprise_en_service_public_refusee():
    client = FauxClient({"Club": {**ADMIS, "secteur": "citoyennete-service-public", "type_structure": "entreprise"}})
    assert controler_employeur(client, REF, offre(1, "Club"))["verdict"] == "refuse"
