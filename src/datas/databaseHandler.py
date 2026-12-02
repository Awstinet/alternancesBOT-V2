import sqlite3
import os
import pandas 
import datetime

# Chemin d'accès de la base de données
dbPath = os.path.join(os.path.dirname(__file__), "database.db")   

def connectDB():
    return sqlite3.connect(dbPath)


def initDB() -> None:
    """Crée les tables / index manquants (script idempotent, ne supprime rien)."""
    conn = connectDB()
    with open(os.path.join(os.path.dirname(__file__), "script.sql"), encoding="utf-8") as f:
        conn.executescript(f.read())
    conn.commit()
    conn.close()


def getAllFilters() -> dict:
    """Fonction qui permet de voir tous les filtres de la base de données."""
    conn = connectDB()
    query = """SELECT id, nom FROM filtres;"""
    filters = pandas.read_sql_query(query, conn)
    conn.close()
    return filters.set_index("id")["nom"].to_dict()


def addFilterTo(userID: int, filterID: int) -> None:
    """Filtre qui permet à un utilisateur d'ajouter un filtre à son profil."""
    conn = connectDB()
    # L'unicité (userID, filterID) est garantie par l'index ux_usersFilters.
    conn.execute("INSERT OR IGNORE INTO usersFilters (userID, filterID) VALUES (?, ?);", (userID, filterID))
    conn.commit()
    conn.close()

def getUserFiltersID(userID: int) -> None:
    """Fonction qui permet de récupérer l'identifiant de tous les filtres qu'un utilisateur a choisi."""
    conn = connectDB()
    query = f"""SELECT usersFilters.id AS identify, nom FROM usersFilters JOIN filtres ON usersFilters.filterID = filtres.id WHERE userID = ?;"""
    filters = pandas.read_sql_query(query, conn, params=(userID,))
    conn.close()
    return filters.set_index("identify")["nom"].to_dict()

def deleterFilterTo(id: int) -> None:
    """Fonction qui permet à un utilisateur de supprimer un des filtres qu'ils ont en possession."""
    conn = connectDB()
    cursor = conn.cursor()
    query = f"""DELETE FROM usersFilters WHERE id = {id};"""
    cursor.execute(query)
    conn.commit()
    cursor.close()
    conn.close()

def getAllMembersWithFilter(filter1: str) -> dict:
    """Fonction qui permet de récupérer l'identifiant de tous les utilisateurs intéressés par le filtre mis en paramètre."""
    conn = connectDB()
    query = """SELECT userID FROM usersFilters WHERE filterID IN (SELECT id FROM filtres WHERE nom = ?);"""
    members = pandas.read_sql_query(query, conn, params=(filter1,))
    conn.close()
    return members.to_dict()

def getUserFilters(userID: int) -> dict:
    """Fonction qui permet de récupérer tous les filtres qu'un utilisateur a choisi."""
    conn = connectDB()
    query = """SELECT filtres.nom FROM filtres WHERE filtres.id IN (SELECT usersFilters.filterId FROM usersFilters WHERE userId = ?);"""
    filters = pandas.read_sql_query(query, conn, params=(userID,))
    conn.close()
    return filters.to_dict()

def addUserApplication(userID: int, company: str, post: str, revivalDays: int = 3):
    """Fonction qui permet d'ajouter une offre à laquelle un utilisateur a postulé."""
    today = datetime.date.today()
    revivalDate = today + datetime.timedelta(days=revivalDays)
    conn = connectDB()
    conn.execute(
        "INSERT INTO usersApplications (idUser, company, post, dateApply, dateRevival, status) VALUES (?, ?, ?, ?, ?, 'applied');",
        (userID, company, post, today.strftime("%d/%m/%Y"), revivalDate.strftime("%d/%m/%Y")),
    )
    conn.commit()
    conn.close()

def deleteUserApplication(appID: int):
    """Fonction qui permet de supprimer une offre à l'aide de son identifiant"""
    conn = connectDB()
    cursor = conn.cursor()
    query = f"""DELETE FROM usersApplications WHERE id = {appID};"""
    cursor.execute(query)
    conn.commit()
    cursor.close()
    conn.close()

STATUS_LABELS = {
    "applied": "Candidature envoyée",
    "revived": "Relancé",
    "interview": "Entretien",
    "accepted": "Accepté",
    "refused": "Refusé",
}


def exportApplicationsCSV(userID: int):
    """Candidatures de l'utilisateur en CSV (bytes), ou None s'il n'en a aucune.
    ";" + BOM UTF-8 : Excel (FR) l'ouvre directement avec les bons accents et colonnes."""
    df = getUserApplications(userID)
    if len(df) == 0:
        return None
    df = df.drop(columns=["idUser"]).rename(columns={
        "company": "Entreprise", "post": "Poste", "dateApply": "Date de candidature",
        "dateRevival": "Date de relance", "status": "Statut",
    })
    df["Statut"] = df["Statut"].map(lambda s: STATUS_LABELS.get(s, "Inconnu"))
    return df.to_csv(index=False, sep=";").encode("utf-8-sig")


def getUserApplications(userID: int):
    """Fonction qui permet de récupérer toutes les informations relatives aux offres à laquelle un utilisateur a postulé."""
    conn=connectDB()
    query= """SELECT * FROM usersApplications WHERE idUser = ?;"""
    applications = pandas.read_sql_query(query, conn, params=(userID,))
    conn.close()
    return applications

def getRevivalDates():
    conn = connectDB()
    query = """SELECT idUser, dateRevival FROM usersApplications"""
    revivalDates = pandas.read_sql_query(query, conn)
    conn.close()
    return revivalDates

def changeStatus(applicationID: int, newStatus: str):
    conn = connectDB()
    cursor = conn.cursor()
    cursor.execute("UPDATE usersApplications SET status = ? WHERE id = ?;", (newStatus, applicationID))
    conn.commit()
    cursor.close()
    conn.close()


# ---------- Filtres (admin) & abonnements ----------

def addFilter(name: str) -> bool:
    """Crée un filtre s'il n'existe pas déjà (insensible à la casse). Retourne True si créé."""
    conn = connectDB()
    exists = conn.execute("SELECT 1 FROM filtres WHERE lower(nom) = lower(?);", (name,)).fetchone()
    if not exists:
        conn.execute("INSERT INTO filtres (nom) VALUES (?);", (name,))
        conn.commit()
    conn.close()
    return not exists


def deleteFilter(name: str) -> bool:
    """Supprime un filtre et tous les abonnements associés. Retourne True si trouvé."""
    conn = connectDB()
    row = conn.execute("SELECT id FROM filtres WHERE lower(nom) = lower(?);", (name,)).fetchone()
    if row:
        conn.execute("DELETE FROM usersFilters WHERE filterID = ?;", (row[0],))
        conn.execute("DELETE FROM filtres WHERE id = ?;", (row[0],))
        conn.commit()
    conn.close()
    return row is not None


def getFilterID(name: str):
    """Identifiant du filtre (insensible à la casse), ou None s'il n'existe pas."""
    conn = connectDB()
    row = conn.execute("SELECT id FROM filtres WHERE lower(nom) = lower(?);", (name,)).fetchone()
    conn.close()
    return row[0] if row else None


def removeFilterFrom(userID: int, filterID: int) -> bool:
    """Désabonne l'utilisateur d'un filtre. Retourne True s'il y était abonné."""
    conn = connectDB()
    deleted = conn.execute("DELETE FROM usersFilters WHERE userID = ? AND filterID = ?;", (userID, filterID)).rowcount
    conn.commit()
    conn.close()
    return deleted > 0


def getSubscriptions() -> dict:
    """{mot-clef: [userID, ...]} — uniquement les filtres auxquels au moins un utilisateur est abonné."""
    conn = connectDB()
    rows = conn.execute(
        "SELECT filtres.nom, usersFilters.userID FROM usersFilters JOIN filtres ON usersFilters.filterID = filtres.id;"
    ).fetchall()
    conn.close()
    subs = {}
    for keyword, userID in rows:
        subs.setdefault(keyword, []).append(userID)
    return subs


# ---------- Offres déjà postées ----------

def filterNewLinks(userID: int, links: list) -> list:
    """Retourne les liens (dans l'ordre) qui n'ont pas encore été envoyés à cet utilisateur."""
    conn = connectDB()
    posted = {row[0] for row in conn.execute("SELECT link FROM postedOffers WHERE userID = ?;", (userID,))}
    conn.close()
    return [link for link in links if link not in posted]


def markLinksPosted(userID: int, links: list) -> None:
    conn = connectDB()
    today = datetime.date.today().strftime("%d/%m/%Y")
    conn.executemany(
        "INSERT OR IGNORE INTO postedOffers (userID, link, datePosted) VALUES (?, ?, ?);",
        [(userID, link, today) for link in links],
    )
    conn.commit()
    conn.close()


# ---------- Réglages admin ----------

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

def addCompanyWatch(userID: int, company: str, url: str, keywords: str) -> None:
    conn = connectDB()
    conn.execute(
        "INSERT INTO companyWatches (userID, company, url, keywords) VALUES (?, ?, ?, ?);",
        (userID, company, url, keywords),
    )
    conn.commit()
    conn.close()


def getCompanyWatches(userID: int = None) -> list:
    """Liste de tuples (id, userID, company, url, keywords) — d'un utilisateur, ou de tous."""
    conn = connectDB()
    if userID is None:
        rows = conn.execute("SELECT id, userID, company, url, keywords FROM companyWatches;").fetchall()
    else:
        rows = conn.execute(
            "SELECT id, userID, company, url, keywords FROM companyWatches WHERE userID = ?;", (userID,)
        ).fetchall()
    conn.close()
    return rows


def deleteCompanyWatch(watchID: int, userID: int) -> None:
    conn = connectDB()
    conn.execute("DELETE FROM companyWatches WHERE id = ? AND userID = ?;", (watchID, userID))
    conn.commit()
    conn.close()
