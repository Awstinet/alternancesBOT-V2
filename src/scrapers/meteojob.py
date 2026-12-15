from src.scrapers.RequestsScraper import RequestsScraper


class Meteojob(RequestsScraper):
    """Offres Meteojob (page de résultats rendue côté serveur, 20 offres par page).

    La localisation est un nom de ville : Meteojob élargit tout seul aux communes voisines.
    """

    BASE_URL = "https://www.meteojob.com"
    SEARCH_URL_TEMPLATE = "https://www.meteojob.com/jobs?what={keyword}&where={location}&page={page}"
    PAGE_SIZE = 20

    CARD_SELECTOR = "article.cc-job-offer"
    TITLE_SELECTOR = "h2 a"
    COMPANY_SELECTOR = "h2 ~ p"
    LOCATION_SELECTOR = "span:has(> svg.lucide-map-pin)"  # répété en version mobile : le 1er suffit
    LINK_SELECTOR = "h2 a"
    LINK_ATTR = "href"


if __name__ == "__main__":
    from src.config import config

    scraper = Meteojob(Meteojob.BASE_URL, location=config.LOCATION)
    try:
        offers = scraper.searchJobs("alternance développeur", max_results=25)
        print(f"{len(offers)} offre(s) trouvée(s) :")
        for offer in offers:
            print(offer)
    finally:
        scraper.close()
