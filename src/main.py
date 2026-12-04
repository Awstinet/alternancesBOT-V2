"""Exécution (depuis la racine du projet : python -m src.main) : scrape en boucle et
journalise les nouvelles offres et les relances du jour.
Une future interface (web, bot...) n'a qu'à remplacer les logs par son propre envoi."""
import logging
import time

from src.config import config, applyOverrides
from src.datas.databaseHandler import initDB, getSettings
from src.services import buildScrapers, scrapeKeywords, scrapeCompanies, markDelivered, dueRevivals

logger = logging.getLogger("alternancesbot")


def _logOffers(header: str, offers: list) -> None:
    logger.info("%s : %d nouvelle(s) offre(s)\n%s", header, len(offers), "\n".join(
        " - " + " | ".join(part for part in (o["title"], o["company"], o["location"], o["link"]) if part)
        for o in offers
    ))


def main():
    logging.basicConfig(
        level=config.LOG_LEVEL,
        format="%(asctime)s %(levelname)-7s %(name)s : %(message)s",
        datefmt="%d/%m/%Y %H:%M:%S",
    )
    initDB()
    applyOverrides(getSettings())
    logger.info("Démarrage — ville : %s, sites : %s", config.LOCATION, ", ".join(config.ENABLED_WEBSITES))

    scrapers = buildScrapers()
    lastCompanies = lastRevivals = 0.0

    try:
        while True:
            now = time.time()

            if config.TOGGLE_SCRAPING:
                for site, keyword, offers in scrapeKeywords(scrapers):
                    _logOffers(f'{site} — "{keyword}"', offers)
                    markDelivered(offers)

                if now - lastCompanies >= config.CUSTOM_SCRAPING_INTERVAL_HOURS * 3600:
                    lastCompanies = now
                    for company, offers in scrapeCompanies():
                        _logOffers(company, offers)
                        markDelivered(offers)
            else:
                logger.info("Scraping désactivé (TOGGLE_SCRAPING=false)")

            if now - lastRevivals >= 24 * 3600:
                lastRevivals = now
                for company, post in dueRevivals():
                    logger.info("Relance à faire auprès de %s pour le poste de %s", company, post)

            time.sleep(config.SCRAPING_INTERVAL_MINUTES * 60)
    finally:
        for scraper in scrapers.values():
            scraper.close()


if __name__ == "__main__":
    main()
