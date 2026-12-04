-- Exécuté à chaque démarrage par initDB() : uniquement des IF NOT EXISTS, jamais de DROP.
-- Un bot = une personne : aucune table n'a de notion d'utilisateur.

-- Mots-clefs de recherche
CREATE TABLE IF NOT EXISTS keywords (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    keyword TEXT NOT NULL UNIQUE COLLATE NOCASE
);

-- Candidatures envoyées
CREATE TABLE IF NOT EXISTS applications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company TEXT NOT NULL,
    post TEXT NOT NULL,
    dateApply TEXT NOT NULL,
    dateRevival TEXT NOT NULL,
    status TEXT NOT NULL
);

-- Offres déjà remontées (évite de remonter 2 fois le même lien)
CREATE TABLE IF NOT EXISTS seenOffers (
    link TEXT PRIMARY KEY,
    dateSeen TEXT NOT NULL
);

-- Réglages modifiés à chaud (prennent le pas sur le .env)
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

-- Pages carrières d'entreprises surveillées
CREATE TABLE IF NOT EXISTS companyWatches (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company TEXT NOT NULL,
    url TEXT NOT NULL,
    keywords TEXT NOT NULL
);
