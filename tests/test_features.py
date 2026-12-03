"""Auto-vérifs des nouvelles fonctionnalités. Lancer : python tests/test_features.py (ou pytest)."""
import os
import shutil
import sqlite3
import sys
import tempfile

# Racine du projet dans le path pour permettre aussi : python tests/test_features.py
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.datas import databaseHandler as db  # noqa: E402
from src.scrapers.companyPage import findMatchingLinks, isValidUrl  # noqa: E402
from src.utils.offerKey import offerKey  # noqa: E402

# Ancien schéma (celui de la BDD en production avant cette version).
LEGACY_SCHEMA = """
CREATE TABLE filtres (id INTEGER PRIMARY KEY, nom TEXT NOT NULL);
CREATE TABLE users (id INTEGER PRIMARY KEY, name TEXT);
CREATE TABLE usersFilters (id INTEGER PRIMARY KEY, userID INTEGER NOT NULL, filterID INTEGER NOT NULL);
CREATE TABLE usersApplications (id INTEGER PRIMARY KEY, idUser INTEGER, company TEXT NOT NULL, post TEXT NOT NULL,
    dateApply TEXT NOT NULL, dateRevival TEXT NOT NULL, status TEXT NOT NULL);
INSERT INTO filtres (id, nom) VALUES (7, 'alternance');
INSERT INTO usersFilters VALUES (5651984352595149257, 565198435259514925, 7);
"""


def _temp_db():
    tmp = tempfile.mkdtemp()
    db.dbPath = os.path.join(tmp, "test.db")
    conn = sqlite3.connect(db.dbPath)
    conn.executescript(LEGACY_SCHEMA)
    conn.close()
    db.initDB()
    db.initDB()  # idempotent
    return tmp


def test_database():
    tmp = _temp_db()
    try:
        big_user = 1234567890123456789
        # Plus de dépassement d'entier avec un ID utilisateur à 19 chiffres + filtre >= 10
        db.addFilter("développeur python")
        assert not db.addFilter("Développeur Python"), "doublon insensible à la casse"
        for i in range(10):
            db.addFilter(f"f{i}")
        fid = max(db.getAllFilters())
        assert fid >= 10
        db.addFilterTo(big_user, fid)
        db.addFilterTo(big_user, fid)  # ignoré
        db.addFilterTo(big_user, 7)
        subs = db.getSubscriptions()
        assert subs["alternance"] == [565198435259514925, big_user]
        assert subs[db.getAllFilters()[fid]] == [big_user]
        assert "développeur python" not in subs, "filtre sans abonné non scrapé"

        assert db.deleteFilter("ALTERNANCE")
        assert "alternance" not in db.getSubscriptions()

        # Dédoublonnage par utilisateur
        assert db.filterNewLinks(1, ["a", "b"]) == ["a", "b"]
        db.markLinksPosted(1, ["a"])
        db.markLinksPosted(1, ["a"])
        assert db.filterNewLinks(1, ["a", "b"]) == ["b"]
        assert db.filterNewLinks(2, ["a"]) == ["a"], "un autre utilisateur reçoit quand même l'offre"

        # Candidature avec guillemets (anciennement injection SQL) + délai de relance
        db.addUserApplication(big_user, 'L"Oréal', "Dev'", revivalDays=5)
        app = db.getUserApplications(big_user).iloc[0]
        assert app["company"] == 'L"Oréal' and app["post"] == "Dev'"

        db.setSetting("LOCATION", "Lyon")
        db.setSetting("LOCATION", "Nice")
        assert db.getSettings() == {"LOCATION": "Nice"}

        db.addCompanyWatch(big_user, "ACME", "https://acme.fr/jobs", "alternance,dev")
        (wid, *_), = db.getCompanyWatches(big_user)
        db.deleteCompanyWatch(wid, 42)  # pas le propriétaire : rien
        assert len(db.getCompanyWatches()) == 1
        db.deleteCompanyWatch(wid, big_user)
        assert db.getCompanyWatches() == []
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_offer_key():
    assert offerKey("https://www.linkedin.com/jobs/view/123/?trackingId=x&refId=y") == "https://www.linkedin.com/jobs/view/123/"
    assert offerKey("https://site.fr/offre?id=9#top") == "https://site.fr/offre?id=9"


def test_company_page():
    html = """
    <a href="/jobs/1">Alternance Développeur Web</a>
    <a href="/jobs/1#apply">Alternance Développeur Web</a>
    <a href="https://other.fr/x">Stage marketing</a>
    <a href="javascript:void(0)">Alternance</a>
    <a href="/jobs/2"> CDI <b>developpeur</b> backend </a>
    """
    offers = findMatchingLinks(html, "https://acme.fr/careers", ["alternance", "développeur"], "ACME")
    assert [o["link"] for o in offers] == ["https://acme.fr/jobs/1", "https://acme.fr/jobs/2"]
    assert offers[1]["title"] == "CDI developpeur backend"
    assert offers[0]["company"] == "ACME"
    assert isValidUrl("https://a.fr") and not isValidUrl("file:///etc/passwd") and not isValidUrl("acme.fr")


def test_services():
    import datetime
    from src import services

    tmp = _temp_db()
    try:
        offers = [
            {"title": "A", "company": "", "location": "", "link": "https://www.linkedin.com/jobs/view/1/?trk=a"},
            {"title": "A bis", "company": "", "location": "", "link": "https://www.linkedin.com/jobs/view/1/?trk=b"},
            {"title": "Sans lien", "company": "", "location": "", "link": ""},
        ]
        new = services.newOffersFor(1, offers)
        assert [o["title"] for o in new] == ["A"]
        services.markDelivered(1, new)
        assert services.newOffersFor(1, offers) == []

        for bad in [("", "https://a.fr", "x"), ("ACME", "ftp://a.fr", "x"), ("ACME", "https://a.fr", " , ")]:
            try:
                services.watchCompany(1, *bad)
                raise AssertionError(f"aurait dû échouer : {bad}")
            except ValueError:
                pass
        services.watchCompany(1, " ACME ", " https://a.fr ", " alternance , dev ,")
        assert db.getCompanyWatches(1)[0][2:] == ("ACME", "https://a.fr", "alternance,dev")

        db.addUserApplication(7, "ACME", "Dev", revivalDays=0)  # relance aujourd'hui
        db.addUserApplication(7, "Other", "Ops", revivalDays=3)
        assert services.dueRevivals() == [(7, "ACME", "Dev")]
        assert services.dueRevivals() == [], "une relance n'est remontée qu'une fois"

        assert db.exportApplicationsCSV(999) is None
        csv = db.exportApplicationsCSV(7).decode("utf-8-sig")
        assert csv.splitlines()[0] == "id;Entreprise;Poste;Date de candidature;Date de relance;Statut"
        assert "ACME;Dev;" in csv and ";Relancé" in csv and ";Candidature envoyée" in csv
        assert datetime.date.today().strftime("%d/%m/%Y") in csv
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_location_all_sites():
    from src.scrapers.franceTravail import FranceTravail
    from src.scrapers.helloWork import HelloWork
    from src.scrapers.linkedin import Linkedin

    url = Linkedin.SEARCH_URL_TEMPLATE.format(keyword="dev", location="Saint-%C3%89tienne", start=0)
    assert "&location=Saint-%C3%89tienne&" in url

    class FakeResponse:
        def __init__(self, data=None, text=""):
            self.data, self.text = data, text
        def raise_for_status(self):
            pass
        def json(self):
            return self.data

    calls = []

    def fake_get(url, params=None, timeout=None):
        calls.append((url, params))
        if "geo.api.gouv.fr" in url:
            return FakeResponse([{"code": "69123"}] if params["nom"] == "Lyon" else [])
        return FakeResponse(text="<html></html>")

    for cls in (HelloWork, FranceTravail):
        scraper = cls(cls.BASE_URL, location="Lyon")
        scraper.session.get = fake_get
        scraper.searchJobs("alternance", max_results=5)
        scraper.searchJobs("dev", max_results=5)

    hellowork_urls = [u for u, _ in calls if "hellowork" in u]
    assert all("&l=Lyon&" in u for u in hellowork_urls)
    ft_urls = [u for u, _ in calls if "francetravail" in u]
    assert ft_urls and all("&lieux=69123&" in u for u in ft_urls), ft_urls
    assert sum("geo.api" in u for u, _ in calls) == 1, "code INSEE mis en cache"

    unknown = FranceTravail(FranceTravail.BASE_URL, location="Nulle-Part")
    unknown.session.get = fake_get
    try:
        unknown.searchJobs("dev")
        raise AssertionError("ville inconnue : doit lever une erreur plutôt que chercher partout")
    except ValueError:
        pass
    national = FranceTravail(FranceTravail.BASE_URL)
    national.session.get = fake_get
    national.searchJobs("dev", max_results=1)
    assert "&lieux=&" in calls[-1][0]


def test_user_keywords():
    from src import services

    tmp = _temp_db()
    try:
        assert services.addUserKeyword(1, "  Alternance   Data  ") == "Alternance Data"
        services.addUserKeyword(1, "alternance data")  # même mot-clef, casse différente : pas de doublon
        services.addUserKeyword(2, "ALTERNANCE DATA")  # un autre utilisateur reprend le même filtre
        services.addUserKeyword(2, "dev python")
        assert sum(n.lower() == "alternance data" for n in db.getAllFilters().values()) == 1
        assert services.getUserKeywords(1) == ["Alternance Data"]
        assert services.getUserKeywords(2) == ["Alternance Data", "dev python"]
        assert db.getSubscriptions()["Alternance Data"] == [1, 2]

        for bad in ["", "   ", "a", "x" * 101]:
            try:
                services.addUserKeyword(1, bad)
                raise AssertionError(f"aurait dû échouer : {bad!r}")
            except ValueError:
                pass

        assert services.removeUserKeyword(1, "alternance  DATA")
        assert not services.removeUserKeyword(1, "alternance data"), "déjà désabonné"
        assert not services.removeUserKeyword(1, "inconnu")
        assert services.getUserKeywords(1) == []
        assert db.getSubscriptions()["Alternance Data"] == [2], "l'autre utilisateur garde son abonnement"
        services.removeUserKeyword(2, "dev python")
        assert "dev python" not in db.getSubscriptions(), "plus d'abonné : plus scrapé"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_france_travail_extraction():
    from bs4 import BeautifulSoup
    from src.scrapers.franceTravail import FranceTravail

    # Structure réelle d'une carte (relevée le 03/12/2026), avec et sans entreprise affichée.
    html = """
    <li class="result"><a class="media" href="/offres/recherche/detail/9420215"><div class="media-body">
      <h2 class="t4 media-heading"><span class="media-heading-title">Analyste d'exploitation (H/F)</span></h2>
      <p class="subtext" translate="no">Amiltone
     - <span>69 - Lyon 1er Arrondissement</span></p></div></a></li>
    <li class="result"><a class="media" href="/offres/recherche/detail/123ABC"><div class="media-body">
      <h2><span class="media-heading-title">Alternance dev</span></h2>
      <p class="subtext" translate="no"><span>91 - Massy</span></p></div></a></li>
    """
    ft = FranceTravail(FranceTravail.BASE_URL)
    offers = [ft._extractOffer(c) for c in BeautifulSoup(html, "html.parser").select(ft.CARD_SELECTOR)]
    assert offers == [
        {"title": "Analyste d'exploitation (H/F)", "company": "Amiltone", "location": "69 - Lyon 1er Arrondissement",
         "link": "https://candidat.francetravail.fr/offres/recherche/detail/9420215"},
        {"title": "Alternance dev", "company": "", "location": "91 - Massy",
         "link": "https://candidat.francetravail.fr/offres/recherche/detail/123ABC"},
    ], offers


if __name__ == "__main__":
    test_france_travail_extraction()
    test_user_keywords()
    test_location_all_sites()
    test_services()
    test_database()
    test_offer_key()
    test_company_page()
    print("OK")
