from urllib.parse import urlsplit, urlunsplit


def offerKey(link: str) -> str:
    """Clef de dédoublonnage : sans fragment, et sans query pour LinkedIn
    (ses paramètres de tracking changent à chaque scraping)."""
    parts = urlsplit(link)
    query = "" if "linkedin.com" in parts.netloc else parts.query
    return urlunsplit((parts.scheme, parts.netloc, parts.path, query, ""))
