import json
import logging
import time

import requests

from src.scrapers.RequestsScraper import DEFAULT_HEADERS

logger = logging.getLogger(__name__)

GEO_API = "https://geo.api.gouv.fr/communes"
# shortcut: API JSON non documentée utilisée par le site pour les visiteurs non connectés ;
# à revoir si elle renvoie 4xx (l'index Algolia du site, lui, est verrouillé par Referer).
API_URL = "https://api.welcometothejungle.com/api/v3"
SITE_URL = "https://www.welcometothejungle.com/fr/companies"
PAGE_SIZE = 10  # taille de page imposée par l'API (pas de paramètre per_page)
SPONTANEOUS_QUERY = "candidature spontanée"


def jobLink(job: dict) -> str:
    """URL publique d'une offre : /fr/companies/<slug entreprise>/jobs/<slug offre>."""
    return f"{SITE_URL}/{job['organization']['slug']}/jobs/{job['slug']}"


def jobToOffer(job: dict) -> dict:
    """Convertit une offre JSON de l'API WTTJ au format commun des scrapers."""
    return {
        "title": job.get("name", ""),
        "company": job["organization"].get("name", ""),
        "location": (job.get("office") or {}).get("city") or "",
        "link": jobLink(job),
    }


def isSpontaneous(job: dict) -> bool:
    """Les candidatures spontanées sont publiées comme de fausses offres « Candidature spontanée »."""
    return job.get("status") == "published" and (
        job.get("slug", "").startswith("candidature-spontanee") or "spontan" in job.get("name", "").lower()
    )


def pickSpontaneous(jobs: list[dict], city: str = "") -> dict | None:
    """Choisit la candidature spontanée publiée de la ville cherchée, sinon la première ; None si aucune."""
    candidates = [job for job in jobs if isSpontaneous(job)]
    for job in candidates:
        if ((job.get("office") or {}).get("city") or "").lower() == city.lower():
            return job
    return candidates[0] if candidates else None


class WelcomeToTheJungle:
    """Offres d'alternance Welcome to the Jungle via l'API publique du site.

    Option `spontaneous` : ajoute après les offres une entrée par entreprise trouvée
    qui accepte les candidatures spontanées (l'utilisateur postule lui-même).
    """

    BASE_URL = "https://www.welcometothejungle.com/fr"

    def __init__(self, baselink: str = "", location: str = "", spontaneous: bool = False):
        self.baselink = baselink or self.BASE_URL
        self.location = location
        self.spontaneous = spontaneous
        self.session = requests.Session()
        self.session.headers.update(DEFAULT_HEADERS)
        self._cities = {}  # nom saisi -> nom officiel de la commune
        self._spontaneous = {}  # slug entreprise -> offre « Candidature spontanée » (ou None)

    def _city(self) -> str:
        """Nom officiel de la ville (geo.api.gouv.fr, mis en cache) ; vide = recherche nationale."""
        if not self.location:
            return ""
        if self.location not in self._cities:
            response = self.session.get(
                GEO_API,
                params={"nom": self.location, "fields": "nom", "boost": "population", "limit": 1},
                timeout=30,
            )
            response.raise_for_status()
            communes = response.json()
            if not communes:
                raise ValueError(f"Ville introuvable : '{self.location}'")
            self._cities[self.location] = communes[0]["nom"]
        return self._cities[self.location]

    def _fetchPage(self, keyword: str, page: int, city: str) -> dict:
        params = {"job_title": keyword, "contract_type[]": "apprenticeship", "page": page}
        if city:
            # shortcut: filtre sur le nom exact de la ville (pas de rayon, ex. Villeurbanne exclue de Lyon),
            # l'API ignore latitude/longitude ; passer à une liste de communes voisines si besoin.
            params["locations"] = json.dumps([{"city": city, "country_code": "FR"}])
        response = self.session.get(f"{API_URL}/public/jobs", params=params, timeout=30)
        response.raise_for_status()
        return response.json()

    def _spontaneousJob(self, orgSlug: str, city: str) -> dict | None:
        """Offre « Candidature spontanée » de l'entreprise (cache par slug, y compris None)."""
        if orgSlug not in self._spontaneous:
            response = self.session.get(
                f"{API_URL}/organizations/{orgSlug}/jobs",
                params={"job_title": SPONTANEOUS_QUERY},
                timeout=30,
            )
            response.raise_for_status()
            self._spontaneous[orgSlug] = pickSpontaneous(response.json().get("data", []), city)
            time.sleep(0.5)  # limiter la fréquence des requêtes
        return self._spontaneous[orgSlug]

    def searchJobs(self, keyword: str, max_results: int = 25, start: int = 0) -> list[dict]:
        city = self._city()  # ValueError si la ville est inconnue
        page = start // PAGE_SIZE + 1
        skip_in_page = start % PAGE_SIZE

        jobs = []
        while len(jobs) < skip_in_page + max_results:
            try:
                data = self._fetchPage(keyword, page, city)
            except requests.RequestException as e:
                logger.warning("[WelcomeToTheJungle] Erreur réseau page %s : %s", page, e)
                break
            jobs.extend(data.get("data", []))
            if not data.get("data") or page >= data.get("metadata", {}).get("page_count", 0):
                break
            page += 1
            time.sleep(0.5)  # limiter la fréquence des requêtes

        jobs = jobs[skip_in_page:skip_in_page + max_results]
        offers = [jobToOffer(job) for job in jobs]
        if self.spontaneous:
            offers.extend(self._spontaneousOffers(jobs, city))
        return offers

    def _spontaneousOffers(self, jobs: list[dict], city: str) -> list[dict]:
        """Une entrée « Candidature spontanée » par entreprise distincte qui en accepte."""
        offers = []
        for slug in dict.fromkeys(job["organization"]["slug"] for job in jobs):
            try:
                job = self._spontaneousJob(slug, city)
            except requests.RequestException as e:
                logger.warning("[WelcomeToTheJungle] Erreur réseau candidature spontanée %s : %s", slug, e)
                continue
            if job:
                offers.append({**jobToOffer(job), "title": "Candidature spontanée"})
        return offers

    def close(self):
        self.session.close()


if __name__ == "__main__":
    from src.config import config

    scraper = WelcomeToTheJungle(location=config.LOCATION, spontaneous=True)
    try:
        offers = scraper.searchJobs("développeur", max_results=10)
        print(f"{len(offers)} résultat(s) :")
        for offer in offers:
            print(offer)
    finally:
        scraper.close()
