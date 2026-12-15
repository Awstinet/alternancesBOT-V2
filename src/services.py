"""Logique métier, indépendante de toute interface. Un bot = une personne :
une seule liste de mots-clefs, une seule LOCATION, un seul historique d'offres."""
import datetime
import logging
import re

from src.datas.databaseHandler import (
    addKeyword as _addKeyword, removeKeyword as _removeKeyword, getKeywords,
    filterNewLinks, markLinksSeen, getCompanyWatches, addCompanyWatch,
    getApplications, changeStatus,
)
from src.scrapers.linkedin import Linkedin
from src.scrapers.helloWork import HelloWork
from src.scrapers.franceTravail import FranceTravail
from src.scrapers.laBonneAlternance import LaBonneAlternance
from src.scrapers.welcomeToTheJungle import WelcomeToTheJungle
from src.scrapers.meteojob import Meteojob
from src.scrapers.companyPage import scrapeCompanyPage, isValidUrl, normalizeText
from src.utils.offerKey import offerKey

from src.config import config

logger = logging.getLogger(__name__)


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
        "labonnealternance": LaBonneAlternance(location=config.LOCATION, token=config.LBA_API_TOKEN),
        "welcometothejungle": WelcomeToTheJungle(location=config.LOCATION, spontaneous=config.WTTJ_SPONTANEOUS),
        "meteojob": Meteojob(Meteojob.BASE_URL, location=config.LOCATION),
    }


def isExcluded(offer: dict) -> bool:
    """Vrai si un mot de EXCLUDED_TERMS apparaît (mot entier) dans le titre ou l'entreprise."""
    text = normalizeText(f"{offer['title']} {offer['company']}")
    return any(re.search(rf"\b{re.escape(normalizeText(term))}\b", text) for term in config.EXCLUDED_TERMS)


def newOffers(offers: list) -> list:
    """Offres jamais remontées, hors offres exclues (écoles...), dédoublonnées, sans lien exclues."""
    byKey = {}
    for offer in offers:
        if offer["link"] and not isExcluded(offer):
            byKey.setdefault(offerKey(offer["link"]), offer)
    return [byKey[k] for k in filterNewLinks(list(byKey))]


def markDelivered(offers: list) -> None:
    """À appeler une fois les offres effectivement remises à l'utilisateur."""
    markLinksSeen([offerKey(o["link"]) for o in offers])


def scrapeKeywords(scrapers: dict):
    """Un cycle de scraping des sites actifs. Génère (site, keyword, nouvellesOffres),
    non marquées : appeler markDelivered une fois remises."""
    keywords = getKeywords()

    for site, scraper in scrapers.items():
        if site not in config.ENABLED_WEBSITES:
            continue
        scraper.location = config.LOCATION  # modifiable à chaud
        if site == "welcometothejungle":
            scraper.spontaneous = config.WTTJ_SPONTANEOUS

        for keyword in keywords:
            try:
                offers = scraper.searchJobs(keyword, config.SCRAPING_MAX_RESULTS)
            except Exception:
                logger.exception("[%s] Erreur sur '%s'", site, keyword)
                if getattr(scraper, "driver", None) is not None:
                    scraper.close()
                continue

            new = newOffers(offers)
            logger.debug("[%s] '%s' : %d offre(s), %d nouvelle(s)", site, keyword, len(offers), len(new))
            if new:
                yield site, keyword, new


def scrapeCompanies():
    """Un cycle sur les pages carrières suivies. Génère (company, nouvellesOffres)."""
    for _, company, url, keywords in getCompanyWatches():
        try:
            offers = scrapeCompanyPage(url, keywords.split(","), company)
        except Exception:
            logger.exception("[Entreprise] Erreur sur '%s' (%s)", company, url)
            continue
        new = newOffers(offers)
        if new:
            yield company, new


def _cleanKeyword(keyword: str) -> str:
    keyword = " ".join(keyword.split())  # espaces superflus
    if not 2 <= len(keyword) <= 100:
        raise ValueError("Le mot-clef doit faire entre 2 et 100 caractères.")
    return keyword


def addKeyword(keyword: str) -> str:
    """Ajoute un mot-clef de recherche. Retourne le mot-clef nettoyé. Lève ValueError si invalide."""
    keyword = _cleanKeyword(keyword)
    _addKeyword(keyword)  # sans effet s'il existe déjà (casse ignorée)
    return keyword


def removeKeyword(keyword: str) -> bool:
    """Retourne False si le mot-clef n'existait pas."""
    return _removeKeyword(" ".join(keyword.split()))


def watchCompany(company: str, url: str, keywords: str) -> None:
    """Valide puis enregistre une page carrière à suivre. Lève ValueError si invalide."""
    url = url.strip()
    keywords = ",".join(k.strip() for k in keywords.split(",") if k.strip())
    if not company.strip():
        raise ValueError("Nom d'entreprise manquant.")
    if not isValidUrl(url):
        raise ValueError("Lien invalide : il doit commencer par http(s)://")
    if not keywords:
        raise ValueError("Renseigne au moins un mot-clef.")
    addCompanyWatch(company.strip(), url, keywords)


def dueRevivals() -> list:
    """Candidatures dont la relance tombe aujourd'hui ; les passe au statut 'revived'.
    Retourne des tuples (entreprise, poste)."""
    today = datetime.date.today().strftime("%d/%m/%Y")
    due = []
    for app in getApplications().itertuples():
        if app.dateRevival == today and app.status != "revived":
            changeStatus(app.id, "revived")
            due.append((app.company, app.post))
    return due
