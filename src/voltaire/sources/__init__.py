"""Clients des sources ouvertes (adaptés des clients du starter kit EFREI)."""
from __future__ import annotations

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

USER_AGENT = "Voltaire-EFREI-M2DE2/1.0 (+https://github.com/)"


def build_session(retries: int = 3) -> requests.Session:
    """Session HTTP avec relances exponentielles sur erreurs réseau et 429/5xx."""
    session = requests.Session()
    retry = Retry(
        total=retries,
        backoff_factor=1.0,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=frozenset({"GET"}),
        respect_retry_after_header=True,
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    session.headers["User-Agent"] = USER_AGENT
    return session
