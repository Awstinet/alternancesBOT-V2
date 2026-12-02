-- Exécuté à chaque démarrage par initDB() : uniquement des IF NOT EXISTS, jamais de DROP.

-- 1. Table des utilisateurs
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT
);

-- 2. Table des filtres disponibles
CREATE TABLE IF NOT EXISTS filtres (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nom TEXT NOT NULL
);

-- 3. Table de liaison entre les utilisateurs et leurs filtres
CREATE TABLE IF NOT EXISTS usersFilters (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    userID INTEGER NOT NULL,
    filterID INTEGER NOT NULL,
    FOREIGN KEY (userID) REFERENCES users (id),
    FOREIGN KEY (filterID) REFERENCES filtres (id)
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_usersFilters ON usersFilters (userID, filterID);

-- 4. Table principale des candidatures
CREATE TABLE IF NOT EXISTS usersApplications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    idUser INTEGER,
    company TEXT NOT NULL,
    post TEXT NOT NULL,
    dateApply TEXT NOT NULL,
    dateRevival TEXT NOT NULL,
    status TEXT NOT NULL,
    FOREIGN KEY (idUser) REFERENCES users (id)
);

-- 5. Offres déjà envoyées à un utilisateur (évite de poster 2 fois le même lien)
CREATE TABLE IF NOT EXISTS postedOffers (
    userID INTEGER NOT NULL,
    link TEXT NOT NULL,
    datePosted TEXT NOT NULL,
    PRIMARY KEY (userID, link)
);

-- 6. Réglages modifiés via les commandes admin (prennent le pas sur le .env)
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

-- 7. Pages carrières d'entreprises surveillées par un utilisateur
CREATE TABLE IF NOT EXISTS companyWatches (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    userID INTEGER NOT NULL,
    company TEXT NOT NULL,
    url TEXT NOT NULL,
    keywords TEXT NOT NULL
);
