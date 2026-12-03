# alternancesBOT-V2

Back-end de recherche d'alternances : il scrape des sites d'offres d'emploi selon les mots-clefs suivis par chaque utilisateur, ne lui remonte que les offres qu'il n'a jamais vues, surveille des pages carrières d'entreprises, et gère un suivi de candidatures avec rappels de relance.

Il n'y a pas d'interface : `src/main.py` affiche les résultats dans la console. Une interface (bot, site web...) peut se brancher sur les fonctions de `src/services.py` et `src/datas/databaseHandler.py`.

## Fonctionnalités

| Fonctionnalité | Où |
|---|---|
| Scraping **LinkedIn** (navigateur Selenium, connexion avec session persistante) | `src/scrapers/linkedin.py`, `Scraper.py` |
| Scraping **HelloWork** (requêtes HTTP, sans navigateur) | `src/scrapers/helloWork.py`, `RequestsScraper.py` |
| Scraping **France Travail** (ex-Pôle emploi, requêtes HTTP, offres les plus récentes d'abord) | `src/scrapers/franceTravail.py` |
| Surveillance de **pages carrières d'entreprises** : liens dont le texte contient un mot-clef | `src/scrapers/companyPage.py` |
| **Mots-clefs personnels** : chaque utilisateur crée ses mots-clefs et s'en désabonne. Un mot-clef déjà créé par quelqu'un d'autre est réutilisé, sans doublon | `services.addUserKeyword` / `removeUserKeyword` / `getUserKeywords` |
| Recherche **par utilisateur** : seuls les mots-clefs suivis par quelqu'un sont scrapés, puis routés vers leurs abonnés | `services.scrapeSubscriptions` |
| **Anti-doublons** : une offre n'est jamais remontée deux fois à la même personne | `services.newOffersFor` / `markDelivered` |
| **Suivi des candidatures** (statuts, date de relance) et **relances du jour** | `databaseHandler`, `services.dueRevivals` |
| **Export CSV** des candidatures (s'ouvre directement dans Excel) | `databaseHandler.exportApplicationsCSV` |
| **Réglages modifiables à chaud**, enregistrés en base et prioritaires sur le `.env` | `config.setConfigValue` + `databaseHandler.setSetting` |

## Comment ça marche

```
src/
├── main.py              Boucle principale (console)
├── services.py          Logique métier : cycles de scraping, anti-doublons, relances
├── config.py            Lecture du .env + réglages modifiables à chaud
├── datas/
│   ├── databaseHandler.py   Accès SQLite (filtres, candidatures, offres envoyées, réglages...)
│   ├── script.sql           Schéma, appliqué à chaque démarrage (IF NOT EXISTS, ne supprime rien)
│   └── database.db          Base SQLite (non versionnée)
├── scrapers/            Un fichier par site ; tous renvoient des offres {title, company, location, link}
└── utils/               offerKey (clef anti-doublon), navigateur par défaut, raccourcisseur de lien
```

**Au démarrage**, `main.py` crée les tables manquantes (`initDB`), puis applique les réglages enregistrés en base (`applyOverrides`).

**Ensuite, en boucle** :

1. **Scraping des sites**, toutes les `SCRAPING_INTERVAL_MINUTES` minutes et seulement si `TOGGLE_SCRAPING` vaut `true`.
   - Pour chaque site de `ENABLED_WEBSITES` et chaque mot-clef suivi par au moins un utilisateur, le bot récupère jusqu'à `SCRAPING_MAX_RESULTS` offres.
   - Chaque abonné reçoit uniquement les offres qu'il n'a jamais reçues.
   - Ces offres sont ensuite marquées comme remises.
2. **Pages entreprises**, toutes les `CUSTOM_SCRAPING_INTERVAL_HOURS` heures : même principe, pour les pages carrières suivies par chaque utilisateur.
3. **Relances**, une fois par jour : les candidatures dont la date de relance est aujourd'hui sont affichées, puis passent au statut « Relancé ».

**Anti-doublons** : chaque offre est identifiée par son lien, sans le fragment `#...`. Pour LinkedIn, les paramètres `?...` sont aussi retirés, parce que ce sont des paramètres de tracking qui changent à chaque visite.

### Base de données

| Table | Contenu |
|---|---|
| `filtres` | Mots-clefs de recherche disponibles |
| `usersFilters` | Quel utilisateur suit quel mot-clef |
| `usersApplications` | Candidatures : entreprise, poste, dates, statut (`applied`, `revived`, `interview`, `accepted`, `refused`) |
| `postedOffers` | Offres déjà remises à chaque utilisateur (anti-doublons) |
| `companyWatches` | Pages carrières suivies : entreprise, URL, mots-clefs |
| `settings` | Réglages modifiés à chaud |

Les identifiants utilisateur sont des entiers libres. Ceux déjà en base sont d'anciens ID Discord.

## Installation

Il faut Python 3.10 ou plus récent (le projet est développé en 3.11). Pour LinkedIn, il faut aussi un navigateur Chromium : Chrome, Edge, Brave...

```powershell
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

### Configuration

Crée un fichier `.env` à la racine du projet. Les valeurs de `.env.local`, s'il existe, prennent le dessus sur celles de `.env`.

```ini
# Scraping
TOGGLE_SCRAPING=true                  # active le scraping
SCRAPING_INTERVAL_MINUTES=60          # minutes entre 2 scrapings des sites
SCRAPING_MAX_RESULTS=10               # offres max par mot-clef et par site
ENABLED_WEBSITES=linkedin,hellowork,francetravail
LOCATION=Paris                        # ville de recherche, pour tous les sites
CUSTOM_SCRAPING_INTERVAL_HOURS=12     # heures entre 2 vérifications des pages entreprises

# Candidatures
DAYS_BEFORE_REVIVAL=3                 # jours avant la relance

# LinkedIn
LINKEDIN_LOGIN=ton@email.fr
LINKEDIN_PASSWORD=...
```

Toutes ces variables sont facultatives, sauf les identifiants LinkedIn si tu actives ce site. Les valeurs ci-dessus sont celles par défaut, sauf `TOGGLE_SCRAPING`, qui vaut `false` par défaut.

Ne versionne pas ce fichier : il contient des mots de passe.

## Lancement

Les imports sont de la forme `from src.xxx import ...`. Il faut donc **toujours lancer depuis la racine du projet** :

```powershell
python -m src.main
```

Pour tester un scraper seul :

```powershell
python -m src.scrapers.helloWork
```
```powershell
python -m src.scrapers.linkedin
```
```powershell
python -m src.scrapers.franceTravail
```

Pour lancer les tests :

```powershell
python tests/test_features.py
```

La première exécution remonte toutes les offres trouvées, puisque l'historique anti-doublons est vide.

### Utiliser le back-end depuis une autre interface

```python
from src.config import setConfigValue
from src.datas import databaseHandler as db
from src import services

db.initDB()
services.addUserKeyword(user_id, "alternance développeur")   # crée le mot-clef si besoin + abonne
services.removeUserKeyword(user_id, "alternance développeur")
services.getUserKeywords(user_id)                    # ['alternance développeur', ...]
services.watchCompany(user_id, "Airbus", "https://...", "alternance, apprenti")
db.addUserApplication(user_id, "Airbus", "Dev Python", revivalDays=3)
csv_bytes = db.exportApplicationsCSV(user_id)

setConfigValue("LOCATION", "Lyon"); db.setSetting("LOCATION", "Lyon")   # réglage à chaud

scrapers = services.buildScrapers()
for user_id, site, keyword, offers in services.scrapeSubscriptions(scrapers):
    ...                                              # envoyer les offres à l'utilisateur
    services.markDelivered(user_id, offers)
```

## Limites connues

- **France Travail** :
  - certains réseaux (box) n'arrivent pas du tout à joindre le site, et il met parfois 15 à 20 s à répondre (délai max : 30 s) ;
  - certaines offres sont anonymes : leur champ entreprise est vide ;
  - la ville de `LOCATION` est convertie en code INSEE via [geo.api.gouv.fr](https://geo.api.gouv.fr), avec un rayon de 10 km ;
  - si la ville est inconnue, le site est sauté et l'erreur est affichée.
- **Pages entreprises** :
  - seul le HTML statique est lu, donc les pages générées en JavaScript (Workday, Taleo...) ne renvoient rien ;
  - n'importe quelle URL http(s) est acceptée, y compris une adresse du réseau local.
- **LinkedIn** peut bloquer la connexion automatique avec un CAPTCHA.
- `src/scrapers/indeed.py` est vide.

## À faire

- Une interface (bot ou web) branchée sur `services.py`.
- Analyser les descriptions avec une IA pour dire si une offre correspond au profil de l'utilisateur.
- Scraper Indeed.
