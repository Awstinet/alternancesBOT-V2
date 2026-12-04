import logging

import requests

from src.scrapers.RequestsScraper import DEFAULT_HEADERS

logger = logging.getLogger(__name__)

GEO_API = "https://geo.api.gouv.fr/communes"
# Correspondance mot-clef -> codes ROME (route publique du site, sans clé)
ROME_API = "https://labonnealternance.apprentissage.beta.gouv.fr/api/rome"
# API officielle (clé requise) : https://api.apprentissage.beta.gouv.fr/compte/profil
SEARCH_API = "https://api.apprentissage.beta.gouv.fr/api/job/v1/search"

RADIUS_KM = 30
ROME_LABELS = 3  # nb de métiers retenus : l'API /rome ne trie pas par pertinence (« Maintenance » avant « Développement web »)
MAX_ROMES = 20


def romesFromLabels(data: dict) -> list[str]:
    """Union (sans doublon, ordre conservé) des codes ROME des premiers métiers renvoyés par /api/rome."""
    romes = []
    jobs = [e for e in data.get("labelsAndRomes", []) if e.get("type") == "job"][:ROME_LABELS]
    for entry in jobs:
        for rome in entry.get("romes", []):
            if rome not in romes:
                romes.append(rome)
    # shortcut: plafond arbitraire (l'API ne documente pas de limite), à revoir si l'API refuse ou tronque
    return romes[:MAX_ROMES]


def offerFromJob(job: dict) -> dict:
    """Convertit une offre (`jobs[]` de /job/v1/search) au format du projet."""
    workplace = job.get("workplace") or {}
    return {
        "title": (job.get("offer") or {}).get("title") or "",
        "company": workplace.get("name") or workplace.get("brand") or workplace.get("legal_name") or "",
        "location": (workplace.get("location") or {}).get("address") or "",
        "link": (job.get("apply") or {}).get("url") or "",
    }


class LaBonneAlternance:
    """Offres d'alternance de La bonne alternance via l'API officielle api.apprentissage.beta.gouv.fr.

    L'API ne prend pas de mot-clef libre : il est converti en codes ROME, et la ville
    en coordonnées (geo.api.gouv.fr). Seules les offres (`jobs`) sont gardées, pas les
    « entreprises susceptibles de recruter » (`recruiters`).
    """

    BASE_URL = "https://labonnealternance.apprentissage.beta.gouv.fr"

    def __init__(self, baselink: str = "", location: str = "", token: str = ""):
        self.baselink = baselink or self.BASE_URL
        self.location = location
        self.token = token
        self.session = requests.Session()
        self.session.headers.update(DEFAULT_HEADERS)
        self._coords = {}  # nom de ville -> (latitude, longitude)
        self._romes = {}  # mot-clef -> codes ROME

    def _coordsParam(self) -> dict:
        """Coordonnées de la ville (mises en cache par nom) ; vide = recherche nationale."""
        if not self.location:
            return {}
        if self.location not in self._coords:
            response = self.session.get(
                GEO_API,
                params={"nom": self.location, "fields": "code,centre", "boost": "population", "limit": 1},
                timeout=30,
            )
            response.raise_for_status()
            communes = response.json()
            if not communes:
                raise ValueError(f"Ville introuvable : '{self.location}'")
            lon, lat = communes[0]["centre"]["coordinates"]  # GeoJSON : [longitude, latitude]
            self._coords[self.location] = (lat, lon)
        lat, lon = self._coords[self.location]
        return {"latitude": lat, "longitude": lon, "radius": RADIUS_KM}

    def _romesFor(self, keyword: str) -> list[str]:
        if keyword not in self._romes:
            response = self.session.get(ROME_API, params={"title": keyword}, timeout=30)
            response.raise_for_status()
            self._romes[keyword] = romesFromLabels(response.json())
        return self._romes[keyword]

    def searchJobs(self, keyword: str, max_results: int = 25, start: int = 0) -> list[dict]:
        if not self.token:
            logger.warning("[LaBonneAlternance] Pas de clé API (LBA_API_TOKEN) : recherche ignorée.")
            return []

        try:
            romes = self._romesFor(keyword)
            if not romes:
                logger.info("[LaBonneAlternance] Aucun code ROME pour '%s'.", keyword)
                return []
            # L'API renvoie tout en une réponse (150 offres max par source) : pas de pagination, on découpe
            response = self.session.get(
                SEARCH_API,
                params={"romes": ",".join(romes), **self._coordsParam()},
                headers={"Authorization": f"Bearer {self.token}"},  # jamais dans session.headers (fuite vers geo.api)
                timeout=30,
            )
            response.raise_for_status()
            jobs = response.json().get("jobs", [])
        except requests.RequestException as e:
            logger.error("[LaBonneAlternance] Erreur réseau : %s", e)
            return []

        return [offerFromJob(job) for job in jobs[start:start + max_results]]

    def close(self):
        self.session.close()


if __name__ == "__main__":
    from src.config import config

    scraper = LaBonneAlternance(location=config.LOCATION, token=config.LBA_API_TOKEN)
    try:
        offers = scraper.searchJobs("développeur", max_results=10)
        print(f"{len(offers)} offre(s) trouvée(s) :")
        for offer in offers:
            print(offer)
    finally:
        scraper.close()
