import unicodedata
from urllib.parse import urljoin, urlsplit

import requests
from bs4 import BeautifulSoup

from src.scrapers.RequestsScraper import DEFAULT_HEADERS


def normalizeText(text: str) -> str:
    """Minuscules sans accents, pour que « developpeur » matche « Développeur »."""
    text = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in text if not unicodedata.combining(c))


def isValidUrl(url: str) -> bool:
    parts = urlsplit(url.strip())
    return parts.scheme in ("http", "https") and bool(parts.netloc)


def findMatchingLinks(html: str, baseUrl: str, keywords: list, company: str = "") -> list:
    """Offres = liens <a> de la page dont le texte contient au moins un mot-clef."""
    wanted = [normalizeText(k) for k in keywords if k.strip()]
    soup = BeautifulSoup(html, "html.parser")
    offers, seen = [], set()
    for a in soup.find_all("a", href=True):
        text = " ".join(a.get_text(" ", strip=True).split())
        link = urljoin(baseUrl, a["href"]).split("#")[0]
        if not text or link in seen or not isValidUrl(link):
            continue
        if any(k in normalizeText(text) for k in wanted):
            seen.add(link)
            offers.append({"title": text[:256], "company": company, "location": "", "link": link})
    return offers


def scrapeCompanyPage(url: str, keywords: list, company: str = "") -> list:
    # shortcut: HTML statique uniquement — les pages carrières rendues en JS (Workday,
    # Taleo, SmartRecruiters...) ne renverront rien ; passer par Selenium si besoin.
    response = requests.get(url, headers=DEFAULT_HEADERS, timeout=20)
    response.raise_for_status()
    return findMatchingLinks(response.text, response.url, keywords, company)
