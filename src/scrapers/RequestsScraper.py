import logging
import time
from urllib.parse import quote_plus, urljoin

import requests
from bs4 import BeautifulSoup

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "fr-FR,fr;q=0.9",
}

logger = logging.getLogger(__name__)


class RequestsScraper:
    """Base générique pour scraper un site d'offres d'emploi accessible en HTTP
    pur (pas de navigateur, pas de connexion nécessaire). Chaque site dérive
    cette classe et se contente de renseigner les attributs de classe
    ci-dessous (URL et sélecteurs CSS) : toute la logique (requêtes,
    pagination, extraction, retry réseau) est portée par cette classe.
    """

    BASE_URL = ""
    SEARCH_URL_TEMPLATE = ""  # peut contenir {keyword}, {location}, {page}, {start} et {end} (index d'offres)
    PAGE_SIZE = 25
    FIRST_PAGE = 1

    CARD_SELECTOR = ""

    TITLE_SELECTOR = ""
    COMPANY_SELECTOR = ""
    LOCATION_SELECTOR = ""
    LINK_SELECTOR = ""
    LINK_ATTR = "href"

    def __init__(self, baselink: str, location: str = ""):
        self.baselink = baselink
        self.location = location
        self.session = requests.Session()
        self.session.headers.update(DEFAULT_HEADERS)

    def _fetchPage(self, keyword: str, page: int):
        if not self.SEARCH_URL_TEMPLATE or not self.CARD_SELECTOR:
            raise NotImplementedError(
                f"{type(self).__name__} doit définir SEARCH_URL_TEMPLATE et CARD_SELECTOR."
            )

        url = self.SEARCH_URL_TEMPLATE.format(
            keyword=quote_plus(keyword),
            location=quote_plus(self._locationParam()),
            page=page,
            start=(page - self.FIRST_PAGE) * self.PAGE_SIZE,
            end=(page - self.FIRST_PAGE + 1) * self.PAGE_SIZE - 1,
        )
        response = self.session.get(url, timeout=30)  # France Travail met parfois 15-20 s à répondre
        response.raise_for_status()

        soup = BeautifulSoup(response.text, "html.parser")
        return soup.select(self.CARD_SELECTOR)

    def _locationParam(self) -> str:
        """Valeur de localisation envoyée au site (surchargée si le site attend un code)."""
        return self.location

    def searchJobs(self, keyword: str, max_results: int = 25, start: int = 0):
        page = start // self.PAGE_SIZE + self.FIRST_PAGE
        skip_in_page = start % self.PAGE_SIZE

        offers = []
        while len(offers) < skip_in_page + max_results:
            try:
                cards = self._fetchPage(keyword, page)
            except requests.RequestException as e:
                logger.warning("[%s] Erreur réseau page %s : %s", type(self).__name__, page, e)
                break

            if not cards:
                break

            offers.extend(self._extractOffer(card) for card in cards)
            page += 1
            time.sleep(0.5)  # limiter la fréquence des requêtes

        return offers[skip_in_page:skip_in_page + max_results]

    def _extractOffer(self, card) -> dict:
        return {
            "title": self._text_or_empty(card, self.TITLE_SELECTOR),
            "company": self._text_or_empty(card, self.COMPANY_SELECTOR),
            "location": self._text_or_empty(card, self.LOCATION_SELECTOR),
            "link": self._attr_or_empty(card, self.LINK_SELECTOR, self.LINK_ATTR),
        }

    def _text_or_empty(self, card, selector: str) -> str:
        if not selector:
            return ""
        el = card.select_one(selector)
        return el.get_text(strip=True) if el else ""

    def _attr_or_empty(self, card, selector: str, attr: str) -> str:
        if not selector:
            return ""
        el = card.select_one(selector) if selector else card
        if not el or not el.has_attr(attr):
            return ""
        value = el[attr]
        if attr == "href":
            value = urljoin(self.BASE_URL or self.baselink, value)
        return value

    def close(self):
        self.session.close()
