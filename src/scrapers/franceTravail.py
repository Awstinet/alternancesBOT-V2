from src.scrapers.RequestsScraper import RequestsScraper

GEO_API = "https://geo.api.gouv.fr/communes"


class FranceTravail(RequestsScraper):
    """Offres France Travail (ex-Pôle emploi), triées des plus récentes aux plus anciennes (tri=1).

    Le paramètre `lieux` attend un code INSEE de commune, pas un nom de ville :
    la ville de LOCATION est convertie via l'API publique geo.api.gouv.fr.
    """

    BASE_URL = "https://candidat.francetravail.fr"
    SEARCH_URL_TEMPLATE = (
        "https://candidat.francetravail.fr/offres/recherche"
        "?motsCles={keyword}&lieux={location}&rayon=10&offresPartenaires=true&range={start}-{end}&tri=1"
    )
    PAGE_SIZE = 20
    FIRST_PAGE = 0

    CARD_SELECTOR = "li.result"
    TITLE_SELECTOR = ".media-heading-title"
    COMPANY_SELECTOR = "p.subtext"
    LOCATION_SELECTOR = "p.subtext span"
    LINK_SELECTOR = "a.media"
    LINK_ATTR = "href"

    def _extractOffer(self, card) -> dict:
        offer = super()._extractOffer(card)
        # <p class="subtext">Entreprise - <span>69 - Lyon</span></p> : l'entreprise est le texte hors <span>
        subtext = card.select_one(self.COMPANY_SELECTOR)
        company = subtext.find(string=True, recursive=False) if subtext else None
        offer["company"] = company.strip().rstrip("-").strip() if company else ""
        return offer

    def __init__(self, baselink: str, location: str = ""):
        super().__init__(baselink, location)
        self._codes = {}  # nom de ville -> code INSEE

    def _locationParam(self) -> str:
        """Code INSEE de la ville (mis en cache par nom) ; vide = recherche nationale."""
        if not self.location:
            return ""
        cache = self._codes
        if self.location not in cache:
            response = self.session.get(
                GEO_API,
                params={"nom": self.location, "fields": "code", "boost": "population", "limit": 1},
                timeout=10,
            )
            response.raise_for_status()
            communes = response.json()
            if not communes:
                raise ValueError(f"Ville introuvable : '{self.location}'")
            cache[self.location] = communes[0]["code"]
        return cache[self.location]


if __name__ == "__main__":
    from src.config import config

    scraper = FranceTravail(FranceTravail.BASE_URL, location=config.LOCATION)
    try:
        offers = scraper.searchJobs("alternance informatique", max_results=10)
        print(f"{len(offers)} offre(s) trouvée(s) :")
        for offer in offers:
            print(offer)
    finally:
        scraper.close()
