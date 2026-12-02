from .RequestsScraper import RequestsScraper


class FranceTravail(RequestsScraper):
    """Offres France Travail (ex-Pôle emploi).

    shortcut: sélecteurs CSS écrits sans avoir pu charger la page (connexion refusée
    depuis l'environnement de dev) — à vérifier avec `python -m scrapers.franceTravail`
    avant d'ajouter "francetravail" à ENABLED_WEBSITES.
    shortcut: pas de filtre de localisation (le paramètre `lieux` attend un code
    commune/département, pas un nom de ville) — recherche nationale.
    """

    BASE_URL = "https://candidat.francetravail.fr"
    SEARCH_URL_TEMPLATE = (
        "https://candidat.francetravail.fr/offres/recherche"
        "?motsCles={keyword}&offresPartenaires=true&range={start}-{end}&tri=1"
    )
    PAGE_SIZE = 20
    FIRST_PAGE = 0

    CARD_SELECTOR = "li.result"
    TITLE_SELECTOR = ".media-heading-title"
    COMPANY_SELECTOR = "p.subtext"
    LOCATION_SELECTOR = "p.subtext span"
    LINK_SELECTOR = "a.media"
    LINK_ATTR = "href"


if __name__ == "__main__":
    scraper = FranceTravail(FranceTravail.BASE_URL)
    try:
        offers = scraper.searchJobs("alternance informatique", max_results=10)
        print(f"{len(offers)} offre(s) trouvée(s) :")
        for offer in offers:
            print(offer)
    finally:
        scraper.close()
