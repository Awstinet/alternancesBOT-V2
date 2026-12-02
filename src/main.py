"""Exécution en console (depuis la racine du projet : python -m src.main) :
scrape, affiche les nouvelles offres et les relances du jour.
Une future interface (web, bot...) n'a qu'à remplacer les print par son propre envoi."""
import time

from src.config import config, applyOverrides
from src.datas.databaseHandler import initDB, getSettings
from src.services import buildScrapers, scrapeSubscriptions, scrapeCompanies, markDelivered, dueRevivals


def _print_offers(header: str, offers: list) -> None:
    print(f"\n=== {header} ({len(offers)})")
    for o in offers:
        print(" - " + " | ".join(part for part in (o["title"], o["company"], o["location"], o["link"]) if part))


def main():
    initDB()
    applyOverrides(getSettings())
    scrapers = buildScrapers()
    lastCompanies = lastRevivals = 0.0

    try:
        while True:
            now = time.time()

            if config.TOGGLE_SCRAPING:
                for userID, site, keyword, offers in scrapeSubscriptions(scrapers):
                    _print_offers(f'[{userID}] {site} — "{keyword}"', offers)
                    markDelivered(userID, offers)

                if now - lastCompanies >= config.CUSTOM_SCRAPING_INTERVAL_HOURS * 3600:
                    lastCompanies = now
                    for userID, company, offers in scrapeCompanies():
                        _print_offers(f"[{userID}] {company}", offers)
                        markDelivered(userID, offers)

            if now - lastRevivals >= 24 * 3600:
                lastRevivals = now
                for userID, company, post in dueRevivals():
                    print(f"[{userID}] Relance à faire auprès de {company} pour le poste de {post}")

            time.sleep(config.SCRAPING_INTERVAL_MINUTES * 60)
    finally:
        for scraper in scrapers.values():
            scraper.close()


if __name__ == "__main__":
    main()
