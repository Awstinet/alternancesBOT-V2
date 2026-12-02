"""Logique métier, indépendante de toute interface (Discord, web, CLI...)."""
import datetime

from src.datas.databaseHandler import (
    getSubscriptions, filterNewLinks, markLinksPosted, getCompanyWatches, addCompanyWatch,
    getRevivalDates, getUserApplications, changeStatus,
    addFilter, getFilterID, addFilterTo, removeFilterFrom, getUserFiltersID,
)
from src.scrapers.linkedin import Linkedin
from src.scrapers.helloWork import HelloWork
from src.scrapers.franceTravail import FranceTravail
from src.scrapers.companyPage import scrapeCompanyPage, isValidUrl
from src.utils.offerKey import offerKey

from src.config import config


def buildScrapers() -> dict:
    return {
        "linkedin": Linkedin(
            "https://www.linkedin.com/jobs/search/",
            config.LINKEDIN_LOGIN,
            config.LINKEDIN_PASSWORD,
            location=config.LOCATION,
        ),
        "hellowork": HelloWork("https://www.hellowork.com", location=config.LOCATION),
        "francetravail": FranceTravail(FranceTravail.BASE_URL, location=config.LOCATION),
    }


def newOffersFor(userID: int, offers: list) -> list:
    """Offres jamais remises à cet utilisateur (dédoublonnées, sans lien exclues)."""
    byKey = {}
    for offer in offers:
        if offer["link"]:
            byKey.setdefault(offerKey(offer["link"]), offer)
    return [byKey[k] for k in filterNewLinks(userID, list(byKey))]


def markDelivered(userID: int, offers: list) -> None:
    """À appeler une fois les offres effectivement remises à l'utilisateur."""
    markLinksPosted(userID, [offerKey(o["link"]) for o in offers])


def scrapeSubscriptions(scrapers: dict):
    """Un cycle de scraping des sites actifs. Chaque mot-clef suivi n'est scrapé qu'une fois.
    Génère (userID, site, keyword, nouvellesOffres) — non marquées : appeler markDelivered."""
    subscriptions = getSubscriptions()

    for site, scraper in scrapers.items():
        if site not in config.ENABLED_WEBSITES:
            continue
        scraper.location = config.LOCATION  # modifiable à chaud

        for keyword, userIDs in subscriptions.items():
            try:
                offers = scraper.searchJobs(keyword, config.SCRAPING_MAX_RESULTS)
            except Exception as e:
                print(f"[Scraping {site}] Erreur sur '{keyword}' : {e}")
                if getattr(scraper, "driver", None) is not None:
                    scraper.close()
                continue

            for userID in userIDs:
                new = newOffersFor(userID, offers)
                if new:
                    yield userID, site, keyword, new


def scrapeCompanies():
    """Un cycle sur les pages carrières suivies. Génère (userID, company, nouvellesOffres)."""
    for _, userID, company, url, keywords in getCompanyWatches():
        try:
            offers = scrapeCompanyPage(url, keywords.split(","), company)
        except Exception as e:
            print(f"[Scraping entreprise] Erreur sur '{company}' ({url}) : {e}")
            continue
        new = newOffersFor(userID, offers)
        if new:
            yield userID, company, new


def _cleanKeyword(keyword: str) -> str:
    keyword = " ".join(keyword.split())  # espaces superflus
    if not 2 <= len(keyword) <= 100:
        raise ValueError("Le mot-clef doit faire entre 2 et 100 caractères.")
    return keyword


def addUserKeyword(userID: int, keyword: str) -> str:
    """L'utilisateur crée (ou reprend, si un autre l'a déjà créé) un mot-clef et s'y abonne.
    Retourne le mot-clef tel qu'enregistré. Lève ValueError si invalide."""
    keyword = _cleanKeyword(keyword)
    addFilter(keyword)  # sans effet si le mot-clef existe déjà (casse ignorée)
    addFilterTo(userID, getFilterID(keyword))
    return keyword


def removeUserKeyword(userID: int, keyword: str) -> bool:
    """Désabonne l'utilisateur. Le mot-clef reste en base (d'autres peuvent le suivre) mais
    n'est plus scrapé s'il n'a plus d'abonné. Retourne False s'il n'y était pas abonné."""
    filterID = getFilterID(" ".join(keyword.split()))
    return filterID is not None and removeFilterFrom(userID, filterID)


def getUserKeywords(userID: int) -> list:
    return sorted(getUserFiltersID(userID).values(), key=str.lower)


def watchCompany(userID: int, company: str, url: str, keywords: str) -> None:
    """Valide puis enregistre une page carrière à suivre. Lève ValueError si invalide."""
    url = url.strip()
    keywords = ",".join(k.strip() for k in keywords.split(",") if k.strip())
    if not company.strip():
        raise ValueError("Nom d'entreprise manquant.")
    if not isValidUrl(url):
        raise ValueError("Lien invalide : il doit commencer par http(s)://")
    if not keywords:
        raise ValueError("Renseigne au moins un mot-clef.")
    addCompanyWatch(userID, company.strip(), url, keywords)


def dueRevivals() -> list:
    """Candidatures dont la relance tombe aujourd'hui ; les passe au statut 'revived'.
    Retourne des tuples (userID, entreprise, poste)."""
    today = datetime.date.today().strftime("%d/%m/%Y")
    due = []
    for userID in {row[0] for row in getRevivalDates().values if row[1] == today}:
        for app in getUserApplications(userID).values:
            if app[5] == today and app[6] != "revived":
                changeStatus(app[0], "revived")
                due.append((userID, app[2], app[3]))
    return due
