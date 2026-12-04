from src.scrapers.RequestsScraper import RequestsScraper


class HelloWork(RequestsScraper):

    BASE_URL = "https://www.hellowork.com"
    SEARCH_URL_TEMPLATE = "https://www.hellowork.com/fr-fr/emploi/recherche.html?k={keyword}&l={location}&p={page}"
    PAGE_SIZE = 30

    CARD_SELECTOR = "[data-cy='serpCard']"
    TITLE_SELECTOR = "a[data-cy='offerTitle'] h3 span:nth-of-type(1)"
    COMPANY_SELECTOR = "a[data-cy='offerTitle'] h3 span:nth-of-type(2)"
    LOCATION_SELECTOR = "[data-cy='localisationCard']"
    LINK_SELECTOR = "a[data-cy='offerTitle']"
    LINK_ATTR = "href"


if __name__ == "__main__":
    from src.config import config

    helloWorkScraper = HelloWork("https://www.hellowork.com", location=config.LOCATION)
    try:
        offers = helloWorkScraper.searchJobs("stage informatique", max_results=25)
        print(f"{len(offers)} offre(s) trouvée(s) :")
        for offer in offers:
            print(offer)
    finally:
        helloWorkScraper.close()
