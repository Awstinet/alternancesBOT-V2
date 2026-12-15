"""Auto-vérifs. Lancer : python tests/test_features.py (ou pytest)."""
import datetime
import os
import shutil
import sqlite3
import sys
import tempfile

# Racine du projet dans le path pour permettre aussi : python tests/test_features.py
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src import services  # noqa: E402
from src.config import config  # noqa: E402
from src.datas import databaseHandler as db  # noqa: E402
from src.scrapers.companyPage import findMatchingLinks, isValidUrl  # noqa: E402
from src.utils.offerKey import offerKey  # noqa: E402

# Schéma de l'ancienne version multi-utilisateurs (celui de la vraie base avant migration).
LEGACY_SCHEMA = """
CREATE TABLE filtres (id INTEGER PRIMARY KEY, nom TEXT NOT NULL);
CREATE TABLE users (id INTEGER PRIMARY KEY, name TEXT);
CREATE TABLE usersFilters (id INTEGER PRIMARY KEY, userID INTEGER NOT NULL, filterID INTEGER NOT NULL);
CREATE TABLE usersApplications (id INTEGER PRIMARY KEY, idUser INTEGER, company TEXT NOT NULL, post TEXT NOT NULL,
    dateApply TEXT NOT NULL, dateRevival TEXT NOT NULL, status TEXT NOT NULL);
INSERT INTO filtres VALUES (6, 'alternance'), (7, 'ingénieur logiciel');
INSERT INTO usersFilters VALUES (5651984352595149257, 565198435259514925, 7);
INSERT INTO usersApplications VALUES (1, 565198435259514925, 'UPEC', 'Technicien', '01/12/2026', '04/12/2026', 'applied');
"""


def _temp_db(legacy: bool = False):
    tmp = tempfile.mkdtemp()
    db.dbPath = os.path.join(tmp, "test.db")
    if legacy:
        conn = sqlite3.connect(db.dbPath)
        conn.executescript(LEGACY_SCHEMA)
        conn.close()
    db.initDB()
    db.initDB()  # idempotent : la migration ne doit pas se rejouer
    return tmp


def test_migration():
    tmp = _temp_db(legacy=True)
    try:
        assert db.getKeywords() == ["ingénieur logiciel"], "seul le mot-clef réellement suivi est repris"
        apps = db.getApplications()
        assert len(apps) == 1 and apps.iloc[0]["company"] == "UPEC"
        tables = {r[0] for r in sqlite3.connect(db.dbPath).execute("SELECT name FROM sqlite_master")}
        assert {"filtres", "usersFilters", "usersApplications"} <= tables, "anciennes tables conservées"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_keywords():
    tmp = _temp_db()
    try:
        assert services.addKeyword("  Alternance   Data  ") == "Alternance Data"
        services.addKeyword("alternance data")  # même mot-clef, casse différente : pas de doublon
        services.addKeyword("dev python")
        assert db.getKeywords() == ["Alternance Data", "dev python"]
        for bad in ["", "   ", "a", "x" * 101]:
            try:
                services.addKeyword(bad)
                raise AssertionError(f"aurait dû échouer : {bad!r}")
            except ValueError:
                pass
        assert services.removeKeyword("alternance  DATA")
        assert not services.removeKeyword("alternance data")
        assert db.getKeywords() == ["dev python"]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_new_offers_dedup_and_exclusion():
    tmp = _temp_db()
    try:
        offer = lambda title, link, company="": {"title": title, "company": company, "location": "", "link": link}
        offers = [
            offer("Dev alternance", "https://www.linkedin.com/jobs/view/1/?trk=a"),
            offer("Dev alternance bis", "https://www.linkedin.com/jobs/view/1/?trk=b"),  # même offre
            offer("Sans lien", ""),
            offer("Formation Développeur en alternance", "https://x.fr/2"),               # pub d'école
            offer("Technicien support", "https://x.fr/3", company="2i Academy"),
            offer("Alternance - Chargé de projet", "https://x.fr/4", company="École Polytechnique"),
            offer("Développeur informatique", "https://x.fr/5", company="Capgemini"),      # « informatique » ≠ « formation »
        ]
        new = services.newOffers(offers)
        assert [o["link"] for o in new] == ["https://www.linkedin.com/jobs/view/1/?trk=a", "https://x.fr/5"], new
        services.markDelivered(new)
        assert services.newOffers(offers) == []

        old = config.EXCLUDED_TERMS
        try:
            config.EXCLUDED_TERMS = []
            assert len(services.newOffers(offers)) == 3, "liste vide : plus rien d'exclu"
        finally:
            config.EXCLUDED_TERMS = old
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_applications_revivals_export():
    tmp = _temp_db()
    try:
        db.addApplication('L"Oréal', "Dev'", revivalDays=0)  # relance aujourd'hui, guillemets OK
        db.addApplication("Other", "Ops", revivalDays=3)
        assert services.dueRevivals() == [('L"Oréal', "Dev'")]
        assert services.dueRevivals() == [], "une relance n'est remontée qu'une fois"
        csv = db.exportApplicationsCSV().decode("utf-8-sig")
        assert csv.splitlines()[0] == "id;Entreprise;Poste;Date de candidature;Date de relance;Statut"
        assert ";Relancé" in csv and ";Candidature envoyée" in csv
        assert datetime.date.today().strftime("%d/%m/%Y") in csv
        for row in db.getApplications().itertuples():
            db.deleteApplication(row.id)
        assert db.exportApplicationsCSV() is None
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_settings_and_companies():
    tmp = _temp_db()
    try:
        db.setSetting("LOCATION", "Lyon")
        db.setSetting("LOCATION", "Nice")
        assert db.getSettings() == {"LOCATION": "Nice"}

        for bad in [("", "https://a.fr", "x"), ("ACME", "ftp://a.fr", "x"), ("ACME", "https://a.fr", " , ")]:
            try:
                services.watchCompany(*bad)
                raise AssertionError(f"aurait dû échouer : {bad}")
            except ValueError:
                pass
        services.watchCompany(" ACME ", " https://a.fr ", " alternance , dev ,")
        (wid, *rest), = db.getCompanyWatches()
        assert tuple(rest) == ("ACME", "https://a.fr", "alternance,dev")
        db.deleteCompanyWatch(wid)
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




def test_meteojob_extraction():
    from bs4 import BeautifulSoup
    from src.scrapers.meteojob import Meteojob

    # Structure réelle d'une carte (relevée le 15/12/2026) ; la localisation y figure 2 fois (mobile + bureau).
    html = """
    <article class="d-flex cc-job-offer cc-job-offer-list-item__card"><div>
      <h2 class="mb-0"><a class="cc-job-offer-list-item__link" href="/jobs/48586718">Developpeur Web H/F -  Alternance - NSA</a></h2>
      <p class="d-inline-block">One business School</p></div>
      <span class="loc"><svg class="lucide cc-icon lucide-map-pin"></svg>Vaulx-en-Velin (69)</span>
      <span class="loc"><svg class="lucide cc-icon lucide-map-pin"></svg>Vaulx-en-Velin (69)</span>
    </article>
    """
    mj = Meteojob(Meteojob.BASE_URL)
    offers = [mj._extractOffer(c) for c in BeautifulSoup(html, "html.parser").select(mj.CARD_SELECTOR)]
    assert offers == [{"title": "Developpeur Web H/F -  Alternance - NSA", "company": "One business School",
                       "location": "Vaulx-en-Velin (69)", "link": "https://www.meteojob.com/jobs/48586718"}], offers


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
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
    print("OK")
