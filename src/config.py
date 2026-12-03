import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

_ROOT = Path(__file__).resolve().parent.parent

load_dotenv(_ROOT / ".env")
load_dotenv(_ROOT / ".env.local", override=True)


def _require(key: str) -> str:
    value = os.getenv(key)
    if not value:
        raise EnvironmentError(
            f"[CONFIG] Variable d'environnement obligatoire manquante : '{key}'\n"
        )
    return value


def _require_int(key: str) -> int:
    raw = _require(key)
    try:
        return int(raw)
    except ValueError:
        raise EnvironmentError(
            f"[CONFIG] '{key}' doit être un entier, valeur reçue : '{raw}'"
        )


def _optional(key: str, default: str = "") -> str: return os.getenv(key, default)


def _optional_int(key: str, default: int) -> int:
    raw = os.getenv(key)
    if raw is None:
        return default
    try:
        return int(raw)
    except ValueError:
        raise EnvironmentError(
            f"[CONFIG] '{key}' doit être un entier, valeur reçue : '{raw}'"
        )


def _optional_bool(key: str, default: bool = False) -> bool:
    raw = os.getenv(key)
    if raw is None:
        return default
    return raw.strip().lower() in ("true", "1", "yes")


def _optional_list(key: str, default: list[str] | None = None, sep: str = ",") -> list[str]:
    raw = os.getenv(key)
    if not raw:
        return default or []
    return [item.strip() for item in raw.split(sep) if item.strip()]


@dataclass
class Config:

    SCRAPING_INTERVAL_MINUTES: int
    SCRAPING_MAX_RESULTS: int
    LOCATION: str
    TOGGLE_SCRAPING: bool

    ENABLED_WEBSITES: list[str]
    CUSTOM_SCRAPING_INTERVAL_HOURS: int
    
    DAYS_BEFORE_REVIVAL: int
    
    LINKEDIN_LOGIN: str
    LINKEDIN_PASSWORD: str


def _build_config() -> Config:
    return Config(
        SCRAPING_INTERVAL_MINUTES=_optional_int("SCRAPING_INTERVAL_MINUTES", default=60),
        SCRAPING_MAX_RESULTS=_optional_int("SCRAPING_MAX_RESULTS", default=10),
        LOCATION=_optional("LOCATION", default=_optional("DEFAULT_LOCATION", default="Paris")),
        TOGGLE_SCRAPING=_optional_bool("TOGGLE_SCRAPING", default=False),

        ENABLED_WEBSITES=_optional_list("ENABLED_WEBSITES", default=["linkedin", "hellowork", "francetravail"]),
        CUSTOM_SCRAPING_INTERVAL_HOURS=_optional_int("CUSTOM_SCRAPING_INTERVAL_HOURS", default=12),
        
        DAYS_BEFORE_REVIVAL=_optional_int("DAYS_BEFORE_REVIVAL", default=3),
        
        LINKEDIN_LOGIN=_optional("LINKEDIN_LOGIN", default="None"),
        LINKEDIN_PASSWORD=_optional("LINKEDIN_PASSWORD", default="None"),
    )
    

config = _build_config()


# Réglages modifiables à chaud (persistés en BDD via setSetting, prioritaires sur le .env).
EDITABLE_KEYS = {
    "LOCATION": "Ville de recherche, appliquée à tous les sites",
    "SCRAPING_INTERVAL_MINUTES": "Minutes entre 2 scrapings des sites",
    "SCRAPING_MAX_RESULTS": "Nombre max d'offres par mot-clef et par site",
    "TOGGLE_SCRAPING": "Active / désactive le scraping (true / false)",
    "ENABLED_WEBSITES": "Sites actifs, séparés par des virgules (linkedin, hellowork, francetravail)",
    "DAYS_BEFORE_REVIVAL": "Jours entre une candidature et sa relance",
    "CUSTOM_SCRAPING_INTERVAL_HOURS": "Heures entre 2 vérifications des pages entreprises",
}


def setConfigValue(key: str, raw: str):
    """Convertit `raw` au type du champ, l'applique à `config` et retourne la valeur.
    Lève ValueError si la clé n'est pas modifiable ou la valeur invalide."""
    if key not in EDITABLE_KEYS:
        raise ValueError(f"'{key}' n'est pas modifiable.")
    current = getattr(config, key)
    if isinstance(current, bool):
        value = raw.strip().lower() in ("true", "1", "yes", "oui", "on")
    elif isinstance(current, int):
        value = int(raw)
        if value <= 0:
            raise ValueError(f"'{key}' doit être un entier strictement positif.")
    elif isinstance(current, list):
        value = [item.strip().lower() for item in raw.split(",") if item.strip()]
    else:
        value = raw.strip()
    setattr(config, key, value)
    return value


def applyOverrides(overrides: dict) -> None:
    """Applique les réglages enregistrés en BDD ; ignore (avec un log) ceux devenus invalides."""
    for key, raw in overrides.items():
        try:
            setConfigValue(key, raw)
        except ValueError as e:
            print(f"[CONFIG] Réglage '{key}' ignoré : {e}")
