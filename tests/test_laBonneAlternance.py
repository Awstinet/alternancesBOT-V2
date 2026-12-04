"""Auto-vérifs du scraper La bonne alternance (hors réseau). Lancer : python tests/test_laBonneAlternance.py (ou pytest)."""
import os
import sys

import requests

# Racine du projet dans le path pour permettre aussi : python tests/test_laBonneAlternance.py
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.scrapers.laBonneAlternance import LaBonneAlternance, offerFromJob, romesFromLabels  # noqa: E402

# Réponse RÉELLE (tronquée) de /api/rome?title=développeur
ROME_RESPONSE = {
    "labelsAndRomes": [
        {"label": "Maintenance, installation et assistance informatique", "romes": ["H1101", "H1106", "I1401"], "type": "job"},
        {"label": "Développement web, intégration", "romes": ["M1805", "M1855", "H1101"], "type": "job"},
        {"label": "Analyse de données, data", "romes": ["H1215", "M1805"], "type": "job"},
        {"label": "Conception de jeux vidéos", "romes": ["L1510"], "type": "job"},
    ],
    "labelsAndRomesForDiplomas": [
        {"label": "CONCEPTEUR DEVELOPPEUR D'APPLICATIONS", "romes": ["M1802"], "type": "diploma"},
    ],
}

# Offre construite d'après le schéma OpenAPI JobOfferRead (pas de clé API pour obtenir une vraie réponse)
JOB = {
    "identifier": {"id": "664752a2ebe24062b758c641", "partner_label": "La bonne alternance"},
    "workplace": {
        "name": "ACME Lyon",
        "brand": None,
        "legal_name": "ACME SAS",
        "location": {"address": "10 Rue de la République 69001 Lyon"},
    },
    "apply": {"url": "https://labonnealternance.apprentissage.beta.gouv.fr/recherche-apprentissage?display=list&page=fiche&type=matcha&itemId=664752a2ebe24062b758c641"},
    "offer": {"title": "Développeur web en alternance"},
}


def test_romes_union_des_premiers_metiers():
    # Les 3 premiers métiers, sans doublon ni diplôme : « Développement web » (2e) est bien inclus
    assert romesFromLabels(ROME_RESPONSE) == ["H1101", "H1106", "I1401", "M1805", "M1855", "H1215"]
    assert romesFromLabels({}) == []


def test_offer_from_job():
    assert offerFromJob(JOB) == {
        "title": "Développeur web en alternance",
        "company": "ACME Lyon",
        "location": "10 Rue de la République 69001 Lyon",
        "link": JOB["apply"]["url"],
    }
    # Champs nullables : repli sur la raison sociale, chaînes vides sinon
    sparse = {"workplace": {"name": None, "legal_name": "ACME SAS", "location": None}, "apply": None, "offer": {}}
    assert offerFromJob(sparse) == {"title": "", "company": "ACME SAS", "location": "", "link": ""}


class _Resp:
    def __init__(self, data):
        self._data = data

    def raise_for_status(self):
        pass

    def json(self):
        return self._data


def test_sans_token_aucune_requete():
    scraper = LaBonneAlternance(location="Lyon")

    def fail(*args, **kwargs):
        raise AssertionError("aucune requête attendue sans token")

    scraper.session.get = fail
    assert scraper.searchJobs("développeur") == []


def test_recherche_simulee():
    scraper = LaBonneAlternance(location="Lyon", token="t")
    calls = []

    def fake_get(url, params=None, headers=None, timeout=None):
        calls.append((url, params, headers))
        if "geo.api" in url:
            return _Resp([{"code": "69123", "centre": {"type": "Point", "coordinates": [4.8351, 45.758]}}])
        if url.endswith("/api/rome"):
            return _Resp(ROME_RESPONSE)
        return _Resp({"jobs": [JOB, {**JOB, "offer": {"title": "Autre"}}], "recruiters": [{"x": 1}], "warnings": []})

    scraper.session.get = fake_get
    offers = scraper.searchJobs("développeur", max_results=1, start=1)
    assert [o["title"] for o in offers] == ["Autre"]  # recruiters ignorés, découpage start/max_results
    search = calls[-1]
    assert search[1]["latitude"] == 45.758 and search[1]["longitude"] == 4.8351  # [lon, lat] bien inversé
    assert search[2] == {"Authorization": "Bearer t"}
    assert "Authorization" not in scraper.session.headers  # le token ne part pas vers geo.api / le site

    # Caches : une 2e recherche ne refait ni la géoloc ni la conversion ROME
    calls.clear()
    scraper.searchJobs("développeur")
    assert len(calls) == 1


def test_ville_inconnue():
    scraper = LaBonneAlternance(location="Xyzzyville", token="t")
    scraper.session.get = lambda url, **kw: _Resp([] if "geo.api" in url else ROME_RESPONSE)
    try:
        scraper.searchJobs("développeur")
    except ValueError:
        return
    raise AssertionError("ValueError attendue")


def test_erreur_reseau():
    scraper = LaBonneAlternance(location="Lyon", token="t")

    def boom(*args, **kwargs):
        raise requests.ConnectionError("hors ligne")

    scraper.session.get = boom
    assert scraper.searchJobs("développeur") == []


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print(f"OK  {name}")
    print("Tous les tests passent.")
