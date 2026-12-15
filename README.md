# alternancesBOT-V2

Back-end personnel de recherche d'alternances. **Un bot = une personne** : il scrape plusieurs sites d'offres selon tes mots-clefs et ta ville, écarte les annonces d'écoles, ne te remonte que les offres jamais vues, surveille des pages carrières d'entreprises, et suit tes candidatures avec rappels de relance.

Il n'y a pas d'interface : `src/main.py` journalise les résultats (console ou logs Docker). Une interface (bot, site web...) peut se brancher sur les fonctions de `src/services.py` et `src/datas/databaseHandler.py`.

## Sites couverts

| Site (`ENABLED_WEBSITES`) | Méthode | Remarques |
|---|---|---|
| `linkedin` | Navigateur Selenium, connexion avec session persistante | Identifiants requis ; peut bloquer avec un CAPTCHA |
| `hellowork` | Page HTML | |
| `francetravail` | Page HTML, offres les plus récentes d'abord | Inclut les offres des sites partenaires ; injoignable depuis certains réseaux |
| `labonnealternance` | API officielle de l'État (`api.apprentissage.beta.gouv.fr`) | Uniquement de l'alternance ; **clé API gratuite requise** (`LBA_API_TOKEN`) |
| `meteojob` | Page HTML (20 offres par page) | Élargit automatiquement aux communes voisines de `LOCATION` |
| `welcometothejungle` | API JSON publique du site, contrats d'apprentissage uniquement | + pages « Candidature spontanée » des entreprises trouvées (`WTTJ_SPONTANEOUS`) |

S'y ajoute la surveillance de **pages carrières d'entreprises** que tu choisis (`services.watchCompany`), vérifiées toutes les `CUSTOM_SCRAPING_INTERVAL_HOURS` heures.

## Fonctionnalités

| Fonctionnalité | Où |
|---|---|
| **Mots-clefs** de recherche (ajout / suppression, sans doublon, casse ignorée) | `services.addKeyword` / `removeKeyword`, `databaseHandler.getKeywords` |
| **Filtre anti-écoles** : offre ignorée si un mot de `EXCLUDED_TERMS` est dans son titre ou son entreprise | `services.isExcluded` |
| **Anti-doublons** : une offre n'est jamais remontée deux fois | `services.newOffers` / `markDelivered` |
| **Candidatures spontanées** Welcome to the Jungle | `scrapers/welcomeToTheJungle.py` |
| **Suivi des candidatures** (statuts, date de relance) et **relances du jour** | `databaseHandler`, `services.dueRevivals` |
| **Export CSV** des candidatures (s'ouvre directement dans Excel) | `databaseHandler.exportApplicationsCSV` |
| **Réglages modifiables à chaud**, enregistrés en base et prioritaires sur le `.env` | `config.setConfigValue` + `databaseHandler.setSetting` |
| **Logs** horodatés (niveau `LOG_LEVEL`) | module `logging` |
| **Docker** (Chromium sans fenêtre inclus) | `Dockerfile`, `docker-compose.yml` |

## Comment ça marche

```
src/
├── main.py              Boucle principale
├── services.py          Logique métier : cycles de scraping, filtre écoles, anti-doublons, relances
├── config.py            Lecture du .env + réglages modifiables à chaud
├── datas/
│   ├── databaseHandler.py   Accès SQLite
│   ├── script.sql           Schéma, appliqué à chaque démarrage (IF NOT EXISTS, ne supprime rien)
│   └── database.db          Base SQLite (non versionnée ; dans DATA_DIR)
├── scrapers/            Un fichier par site ; tous renvoient des offres {title, company, location, link}
└── utils/               offerKey (clef anti-doublon), navigateur par défaut, raccourcisseur de lien
```

**Au démarrage**, `main.py` crée les tables manquantes (`initDB`), puis applique les réglages enregistrés en base (`applyOverrides`).

**Ensuite, en boucle** :

1. **Scraping des sites**, toutes les `SCRAPING_INTERVAL_MINUTES` minutes et seulement si `TOGGLE_SCRAPING` vaut `true`.
   - Pour chaque site de `ENABLED_WEBSITES` et chaque mot-clef, le bot récupère jusqu'à `SCRAPING_MAX_RESULTS` offres autour de `LOCATION`.
   - Les annonces d'écoles et les offres déjà vues sont écartées ; les nouvelles sont journalisées puis marquées comme vues.
   - Un site en erreur (réseau, ville inconnue...) est journalisé et sauté, sans bloquer les autres.
2. **Pages entreprises**, toutes les `CUSTOM_SCRAPING_INTERVAL_HOURS` heures : même principe.
3. **Relances**, une fois par jour : les candidatures dont la date de relance est aujourd'hui sont journalisées, puis passent au statut « Relancé ».

**Anti-doublons** : chaque offre est identifiée par son lien, sans le fragment `#...`. Pour LinkedIn, les paramètres `?...` sont aussi retirés (paramètres de tracking qui changent à chaque visite).

**Filtre anti-écoles** : beaucoup d'« offres » d'alternance sont des publicités d'écoles qui recrutent des élèves (« Formation Développeur en alternance », ISCOD, Studi CFA...). Les mots de `EXCLUDED_TERMS` sont cherchés comme mots entiers, sans tenir compte des accents ni de la casse : « formation » n'écarte pas « informatique ». Ajoute les écoles qui passent encore à travers.

**Localisation** : la ville de `LOCATION` est convertie au besoin via [geo.api.gouv.fr](https://geo.api.gouv.fr) (code INSEE pour France Travail, coordonnées pour La bonne alternance). Rayons : 10 km (France Travail), 30 km (La bonne alternance), ville exacte (Welcome to the Jungle).

### Base de données

| Table | Contenu |
|---|---|
| `keywords` | Mots-clefs de recherche |
| `applications` | Candidatures : entreprise, poste, dates, statut (`applied`, `revived`, `interview`, `accepted`, `refused`) |
| `seenOffers` | Offres déjà remontées (anti-doublons) |
| `companyWatches` | Pages carrières suivies : entreprise, URL, mots-clefs |
| `settings` | Réglages modifiés à chaud |

Migration : une base de l'ancienne version multi-utilisateurs est reprise automatiquement au premier démarrage (mots-clefs effectivement suivis + candidatures). Ses anciennes tables (`users`, `filtres`, `usersFilters`, `usersApplications`) sont laissées telles quelles et peuvent être supprimées à la main.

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
ENABLED_WEBSITES=linkedin,hellowork,francetravail,labonnealternance,welcometothejungle,meteojob
LOCATION=Paris                        # ta ville de recherche, pour tous les sites
CUSTOM_SCRAPING_INTERVAL_HOURS=12     # heures entre 2 vérifications des pages entreprises

# Filtrage
EXCLUDED_TERMS=formation,école,school,academy,cfa,iscod,studi,openclassrooms,eemi
WTTJ_SPONTANEOUS=true                 # Welcome to the Jungle : remonter aussi les candidatures spontanées

# Candidatures
DAYS_BEFORE_REVIVAL=3                 # jours avant la relance

# Comptes / clés
LINKEDIN_LOGIN=ton@email.fr
LINKEDIN_PASSWORD=...
LBA_API_TOKEN=...                     # clé de production : https://api.apprentissage.beta.gouv.fr/compte/profil

# Technique
LOG_LEVEL=INFO                        # DEBUG pour voir le détail de chaque recherche
DATA_DIR=                             # dossier de la base + profils navigateur (défaut : src/datas)
HEADLESS=false                        # true = navigateur sans fenêtre (serveur)
```

Toutes ces variables sont facultatives. Les valeurs ci-dessus sont celles par défaut, sauf `TOGGLE_SCRAPING` (`false` par défaut) et les identifiants. Sans `LBA_API_TOKEN`, La bonne alternance est simplement sautée.

Ne versionne pas ce fichier : il contient des mots de passe.

## Lancement

### En local

Les imports sont de la forme `from src.xxx import ...`. Il faut donc **toujours lancer depuis la racine du projet** :

```powershell
python -m src.main
```

Pour tester un scraper seul :

```powershell
python -m src.scrapers.helloWork
```
```powershell
python -m src.scrapers.franceTravail
```
```powershell
python -m src.scrapers.welcomeToTheJungle
```
```powershell
python -m src.scrapers.meteojob
```
```powershell
python -m src.scrapers.laBonneAlternance
```
```powershell
python -m src.scrapers.linkedin
```

Pour lancer les tests :

```powershell
python tests/test_features.py
```

La première exécution remonte toutes les offres trouvées, puisque l'historique anti-doublons est vide.

### Avec Docker

```powershell
docker compose up -d --build
```
```powershell
docker compose logs -f
```

- La configuration est lue depuis `.env` et `.env.local` (non copiés dans l'image).
- La base et la session LinkedIn sont stockées dans `./data` (volume). Pour reprendre une base existante, copie `src/datas/database.db` dans `./data/` avant le premier lancement.
- LinkedIn tourne sans fenêtre (`HEADLESS=true`) : en cas de CAPTCHA, connecte-toi une fois en local pour créer la session, puis copie `src/datas/browser_profiles` dans `./data/`.

### Utiliser le back-end depuis une autre interface

```python
from src.config import setConfigValue
from src.datas import databaseHandler as db
from src import services

db.initDB()
services.addKeyword("alternance développeur")
services.removeKeyword("alternance développeur")
db.getKeywords()                                     # ['alternance développeur', ...]
services.watchCompany("Airbus", "https://...", "alternance, apprenti")
db.addApplication("Airbus", "Dev Python", revivalDays=3)
csv_bytes = db.exportApplicationsCSV()

setConfigValue("LOCATION", "Lyon"); db.setSetting("LOCATION", "Lyon")   # réglage à chaud

scrapers = services.buildScrapers()
for site, keyword, offers in services.scrapeKeywords(scrapers):
    ...                                              # afficher / envoyer les offres
    services.markDelivered(offers)
```

## Limites connues

- **France Travail** : injoignable depuis certains réseaux (box), et met parfois 15 à 20 s à répondre (délai max : 30 s). Certaines offres sont anonymes (entreprise vide).
- **La bonne alternance** : l'API ne prend pas de mot-clef libre ; il est converti en codes métier (ROME), ce qui peut élargir les résultats (« développeur » ramène aussi du support informatique).
- **Welcome to the Jungle** :
  - API non documentée : elle peut changer sans prévenir ;
  - filtre sur la ville exacte (Villeurbanne n'apparaît pas pour Lyon) ;
  - seules les entreprises qui publient une offre « Candidature spontanée » sont détectées.
- **APEC** n'est pas couvert : le site est protégé par un anti-robot (DataDome) qui bloque toute recherche automatisée.
- **Pages entreprises** : seul le HTML statique est lu (les pages générées en JavaScript, comme Workday, ne renvoient rien) ; n'importe quelle URL http(s) est acceptée, y compris du réseau local.
- **LinkedIn** peut bloquer la connexion automatique avec un CAPTCHA.
- `src/scrapers/indeed.py` est vide.

## À faire

- Scraper Indeed.
