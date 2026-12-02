"""Auto-vérifs des nouvelles fonctionnalités. Lancer : python tests/test_features.py (ou pytest)."""
import os
import shutil
import sqlite3
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from datas import databaseHandler as db  # noqa: E402
from scrapers.companyPage import findMatchingLinks, isValidUrl  # noqa: E402
from utils.offerKey import offerKey  # noqa: E402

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
        # Plus de dépassement d'entier avec un ID Discord à 19 chiffres + filtre >= 10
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


if __name__ == "__main__":
    test_database()
    test_offer_key()
    test_company_page()
    print("OK")
