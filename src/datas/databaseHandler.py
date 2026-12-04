import datetime
import logging
import os
import sqlite3

import pandas

from src.config import config

logger = logging.getLogger(__name__)

# Chemin d'accès de la base de données (DATA_DIR : dossier monté en volume sous Docker)
dbPath = os.path.join(config.DATA_DIR, "database.db")


def connectDB():
    return sqlite3.connect(dbPath)


def initDB() -> None:
    """Crée les tables manquantes (script idempotent, ne supprime rien), puis migre
    une seule fois les données de l'ancienne version multi-utilisateurs."""
    os.makedirs(os.path.dirname(dbPath), exist_ok=True)
    conn = connectDB()
    tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table';")}
    with open(os.path.join(os.path.dirname(__file__), "script.sql"), encoding="utf-8") as f:
        conn.executescript(f.read())
    if "keywords" not in tables and "usersFilters" in tables:
        _migrateFromMultiUser(conn)
    conn.commit()
    conn.close()


def _migrateFromMultiUser(conn) -> None:
    """Reprend les mots-clefs réellement suivis et les candidatures. Les anciennes tables
    (users, filtres, usersFilters, usersApplications) sont laissées telles quelles."""
    conn.execute(
        "INSERT OR IGNORE INTO keywords (keyword) "
        "SELECT DISTINCT filtres.nom FROM usersFilters JOIN filtres ON usersFilters.filterID = filtres.id;"
    )
    conn.execute(
        "INSERT INTO applications (company, post, dateApply, dateRevival, status) "
        "SELECT company, post, dateApply, dateRevival, status FROM usersApplications ORDER BY id;"
    )
    logger.info("Base migrée vers le fonctionnement mono-utilisateur.")


# ---------- Mots-clefs ----------

def addKeyword(keyword: str) -> bool:
    """Ajoute un mot-clef (casse ignorée). Retourne False s'il existait déjà."""
    conn = connectDB()
    added = conn.execute("INSERT OR IGNORE INTO keywords (keyword) VALUES (?);", (keyword,)).rowcount
    conn.commit()
    conn.close()
    return added > 0


def removeKeyword(keyword: str) -> bool:
    """Supprime un mot-clef (casse ignorée). Retourne False s'il n'existait pas."""
    conn = connectDB()
    deleted = conn.execute("DELETE FROM keywords WHERE keyword = ?;", (keyword,)).rowcount
    conn.commit()
    conn.close()
    return deleted > 0


def getKeywords() -> list:
    conn = connectDB()
    rows = conn.execute("SELECT keyword FROM keywords ORDER BY keyword;").fetchall()
    conn.close()
    return [row[0] for row in rows]


# ---------- Candidatures ----------

STATUS_LABELS = {
    "applied": "Candidature envoyée",
    "revived": "Relancé",
    "interview": "Entretien",
    "accepted": "Accepté",
    "refused": "Refusé",
}


def addApplication(company: str, post: str, revivalDays: int = 3) -> None:
    today = datetime.date.today()
    revivalDate = today + datetime.timedelta(days=revivalDays)
    conn = connectDB()
    conn.execute(
        "INSERT INTO applications (company, post, dateApply, dateRevival, status) VALUES (?, ?, ?, ?, 'applied');",
        (company, post, today.strftime("%d/%m/%Y"), revivalDate.strftime("%d/%m/%Y")),
    )
    conn.commit()
    conn.close()


def deleteApplication(appID: int) -> None:
    conn = connectDB()
    conn.execute("DELETE FROM applications WHERE id = ?;", (appID,))
    conn.commit()
    conn.close()


def getApplications():
    """DataFrame (id, company, post, dateApply, dateRevival, status)."""
    conn = connectDB()
    applications = pandas.read_sql_query("SELECT * FROM applications;", conn)
    conn.close()
    return applications


def changeStatus(applicationID: int, newStatus: str) -> None:
    conn = connectDB()
    conn.execute("UPDATE applications SET status = ? WHERE id = ?;", (newStatus, applicationID))
    conn.commit()
    conn.close()


def exportApplicationsCSV():
    """Candidatures en CSV (bytes), ou None s'il n'y en a aucune.
    ";" + BOM UTF-8 : Excel (FR) l'ouvre directement avec les bons accents et colonnes."""
    df = getApplications()
    if len(df) == 0:
        return None
    df = df.rename(columns={
        "company": "Entreprise", "post": "Poste", "dateApply": "Date de candidature",
        "dateRevival": "Date de relance", "status": "Statut",
    })
    df["Statut"] = df["Statut"].map(lambda s: STATUS_LABELS.get(s, "Inconnu"))
    return df.to_csv(index=False, sep=";").encode("utf-8-sig")


# ---------- Offres déjà remontées ----------

def filterNewLinks(links: list) -> list:
    """Retourne les liens (dans l'ordre) jamais remontés."""
    conn = connectDB()
    seen = {row[0] for row in conn.execute("SELECT link FROM seenOffers;")}
    conn.close()
    return [link for link in links if link not in seen]


def markLinksSeen(links: list) -> None:
    conn = connectDB()
    today = datetime.date.today().strftime("%d/%m/%Y")
    conn.executemany(
        "INSERT OR IGNORE INTO seenOffers (link, dateSeen) VALUES (?, ?);",
        [(link, today) for link in links],
    )
    conn.commit()
    conn.close()


# ---------- Réglages ----------

def getSettings() -> dict:
    conn = connectDB()
    rows = conn.execute("SELECT key, value FROM settings;").fetchall()
    conn.close()
    return dict(rows)


def setSetting(key: str, value: str) -> None:
    conn = connectDB()
    conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?);", (key, value))
    conn.commit()
    conn.close()


# ---------- Pages carrières surveillées ----------

def addCompanyWatch(company: str, url: str, keywords: str) -> None:
    conn = connectDB()
    conn.execute("INSERT INTO companyWatches (company, url, keywords) VALUES (?, ?, ?);", (company, url, keywords))
    conn.commit()
    conn.close()


def getCompanyWatches() -> list:
    """Liste de tuples (id, company, url, keywords)."""
    conn = connectDB()
    rows = conn.execute("SELECT id, company, url, keywords FROM companyWatches;").fetchall()
    conn.close()
    return rows


def deleteCompanyWatch(watchID: int) -> None:
    conn = connectDB()
    conn.execute("DELETE FROM companyWatches WHERE id = ?;", (watchID,))
    conn.commit()
    conn.close()
