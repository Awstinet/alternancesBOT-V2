"""Auto-vérifs du scraper Welcome to the Jungle, sans réseau. Lancer : python tests/test_welcomeToTheJungle.py (ou pytest)."""
import os
import sys

import requests

# Racine du projet dans le path pour permettre aussi : python tests/test_welcomeToTheJungle.py
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.scrapers import welcomeToTheJungle as wttj  # noqa: E402
from src.scrapers.welcomeToTheJungle import WelcomeToTheJungle, jobToOffer, pickSpontaneous  # noqa: E402


def _job(name, slug, orgName, orgSlug, city, status="published", contract="apprenticeship"):
    return {"name": name, "status": status, "slug": slug, "organization": {"name": orgName, "slug": orgSlug},
            "contract_type": contract, "office": {"city": city, "country_code": "FR"}}


# Extraits réduits de vraies réponses (« alternance » à Lyon, 04/12/2026).
SEARCH = {"data": [
    _job("Alternance - Chargé.e de communication et marketing",
         "alternance-charge-e-de-communication-et-marketing_villeurbanne", "Zig Software France", "activinov", "Lyon"),
    _job("Alternance – Chargé(e) de Communication ", "alternance-charge-de-communication_lyon",
         "L'Express Connect", "what-the-franchise", "Lyon"),
    _job("Alternance chargé d'affaires BTP H/F", "alternance-charge-d-affaires-btp-h-f_lyon", "BATIBIG", "batibig", "Lyon"),
    _job("Alternance Marketing Digital & Acquisition", "alternance-growth-acquisition_lyon",
         "L'Express Connect", "what-the-franchise", "Lyon"),
    _job("Alternant ADV H/F", "alternant-adv-h-f_lyon", "BATIBIG", "batibig", "Lyon"),
], "metadata": {"total": 5, "page": 1, "per_page": 10, "page_count": 1}}

ORG_JOBS = {
    "batibig": [_job("Candidature spontanée", "candidature-spontanee_clichy", "BATIBIG", "batibig", "Clichy",
                     contract="full_time")],
    "activinov": [],
    "what-the-franchise": [],
}

CYBERCITE = [
    _job("Candidature spontanée", "candidature-spontanee_villeurbanne", "Isoskèle", "cybercite", "Villeurbanne"),
    _job("Candidature spontanée", "candidature-spontanee_nantes", "Isoskèle", "cybercite", "Nantes"),
]


class _Response:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        pass

    def json(self):
        return self.payload


def _scraper(calls, communes=({"nom": "Lyon"},), failSearch=False):
    """Scraper dont session.get répond selon l'URL, sans réseau."""
    scraper = WelcomeToTheJungle(location="lyon", spontaneous=True)

    def fakeGet(url, params=None, timeout=None):
        calls.append(url)
        if url == wttj.GEO_API:
            return _Response(list(communes))
        if url.endswith("/public/jobs"):
            if failSearch:
                raise requests.ConnectionError("hors ligne")
            assert params["contract_type[]"] == "apprenticeship"
            assert '"city": "Lyon"' in params["locations"]  # nom officiel renvoyé par geo.api.gouv.fr
            return _Response(SEARCH)
        slug = url.split("/organizations/")[1].split("/")[0]
        return _Response({"data": ORG_JOBS[slug]})

    scraper.session.get = fakeGet
    return scraper


wttj.time.sleep = lambda _s: None  # pas d'attente pendant les tests


def test_jobToOffer():
    assert jobToOffer(SEARCH["data"][2]) == {
        "title": "Alternance chargé d'affaires BTP H/F",
        "company": "BATIBIG",
        "location": "Lyon",
        "link": "https://www.welcometothejungle.com/fr/companies/batibig/jobs/alternance-charge-d-affaires-btp-h-f_lyon",
    }


def test_pickSpontaneous():
    assert pickSpontaneous(CYBERCITE, "Nantes")["slug"] == "candidature-spontanee_nantes"
    assert pickSpontaneous(CYBERCITE, "Lyon")["slug"] == "candidature-spontanee_villeurbanne"  # à défaut, la 1re
    assert pickSpontaneous([{**CYBERCITE[0], "status": "archived"}]) is None
    assert pickSpontaneous(SEARCH["data"]) is None  # offres classiques ignorées


def test_searchJobs_spontaneous():
    calls = []
    scraper = _scraper(calls)
    offers = scraper.searchJobs("alternance", max_results=25)
    assert len(offers) == 6
    assert all(set(o) == {"title", "company", "location", "link"} for o in offers)
    assert offers[-1] == {
        "title": "Candidature spontanée",
        "company": "BATIBIG",
        "location": "Clichy",
        "link": "https://www.welcometothejungle.com/fr/companies/batibig/jobs/candidature-spontanee_clichy",
    }
    # une seule recherche par entreprise distincte, puis cache (ville comprise)
    assert sum("/organizations/" in c for c in calls) == 3
    calls.clear()
    assert scraper.searchJobs("alternance") == offers
    assert not any("/organizations/" in c or c == wttj.GEO_API for c in calls)

    scraper.spontaneous = False
    assert len(scraper.searchJobs("alternance")) == 5


def test_start_and_max_results():
    scraper = _scraper([])
    scraper.spontaneous = False
    offers = scraper.searchJobs("alternance", max_results=2, start=1)
    assert [o["title"] for o in offers] == [SEARCH["data"][1]["name"], SEARCH["data"][2]["name"]]


def test_unknown_city():
    scraper = _scraper([], communes=())
    try:
        scraper.searchJobs("alternance")
        raise AssertionError("ValueError attendue")
    except ValueError:
        pass


def test_network_error():
    assert _scraper([], failSearch=True).searchJobs("alternance") == []


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print(f"OK {name}")
