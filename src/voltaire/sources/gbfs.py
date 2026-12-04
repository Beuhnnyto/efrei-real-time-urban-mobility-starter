"""Lecture du flux GBFS 2.3 publié par Dott pour Paris.

Le flux de découverte (gbfs.json) est multilingue : les flux sont rangés sous
``data.<langue>.feeds``. On lit ``free_bike_status`` (véhicules géolocalisés)
et ``vehicle_types`` (facteur de forme, autonomie maximale) pour enrichir les
véhicules. Le champ ``ttl`` du flux indique la fréquence de rafraîchissement
conseillée par l'opérateur ; le collecteur s'y conforme.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import requests

from voltaire.sources import build_session


class GBFSError(RuntimeError):
    """Flux GBFS indisponible ou de structure inattendue."""


@dataclass
class GbfsSnapshot:
    vehicles: list[dict[str, Any]]
    vehicle_types: dict[str, dict[str, Any]] = field(default_factory=dict)
    last_updated: int | None = None
    ttl: int = 300


class GbfsClient:
    def __init__(
        self,
        discovery_url: str,
        session: requests.Session | None = None,
        timeout: float = 20.0,
    ) -> None:
        self.discovery_url = discovery_url
        self.session = session or build_session()
        self.timeout = timeout

    def _get_json(self, url: str) -> dict[str, Any]:
        try:
            response = self.session.get(url, timeout=self.timeout)
            response.raise_for_status()
            payload = response.json()
        except requests.RequestException as exc:
            raise GBFSError(f"Impossible de récupérer {url} : {exc}") from exc
        except ValueError as exc:
            raise GBFSError(f"Réponse non JSON pour {url}") from exc
        if not isinstance(payload, dict):
            raise GBFSError(f"Format JSON inattendu pour {url}")
        return payload

    def discover_feeds(self) -> dict[str, str]:
        data = self._get_json(self.discovery_url).get("data")
        if not isinstance(data, dict):
            raise GBFSError("Champ 'data' absent du flux de découverte")
        feeds = data.get("feeds")
        if feeds is None:
            # Structure multilingue : on prend la première langue qui publie des flux
            feeds = next(
                (lang["feeds"] for lang in data.values()
                 if isinstance(lang, dict) and "feeds" in lang),
                None,
            )
        if not isinstance(feeds, list):
            raise GBFSError("Aucune liste 'feeds' dans le flux de découverte")
        return {
            str(feed["name"]): str(feed["url"])
            for feed in feeds
            if isinstance(feed, dict) and feed.get("name") and feed.get("url")
        }

    def fetch_snapshot(self) -> GbfsSnapshot:
        feeds = self.discover_feeds()
        if "free_bike_status" not in feeds:
            raise GBFSError(f"Flux free_bike_status absent (flux : {sorted(feeds)})")

        status = self._get_json(feeds["free_bike_status"])
        bikes = (status.get("data") or {}).get("bikes")
        if not isinstance(bikes, list):
            raise GBFSError("Champ data.bikes absent ou invalide")

        vehicle_types: dict[str, dict[str, Any]] = {}
        if "vehicle_types" in feeds:
            try:
                types_payload = self._get_json(feeds["vehicle_types"])
                for vtype in (types_payload.get("data") or {}).get("vehicle_types") or []:
                    if isinstance(vtype, dict) and vtype.get("vehicle_type_id"):
                        vehicle_types[str(vtype["vehicle_type_id"])] = vtype
            except GBFSError:
                # L'enrichissement est optionnel : on continue sans les types
                vehicle_types = {}

        ttl = status.get("ttl")
        return GbfsSnapshot(
            vehicles=bikes,
            vehicle_types=vehicle_types,
            last_updated=status.get("last_updated"),
            ttl=ttl if isinstance(ttl, int) and ttl > 0 else 300,
        )
