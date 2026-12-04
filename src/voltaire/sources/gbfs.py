"""Lecture du flux GBFS 2.3 publié par Dott pour Paris.

Le flux de découverte (gbfs.json) est multilingue : les flux sont rangés sous
``data.<langue>.feeds``. Flux lus :

- ``free_bike_status`` (obligatoire) : véhicules géolocalisés LOUABLES. Dott n'y
  publie jamais de véhicule désactivé ou réservé, et l'identifiant change après
  chaque trajet (confidentialité GBFS 2.x) ;
- ``vehicle_types`` : facteur de forme, autonomie maximale ;
- ``station_information`` + ``station_status`` : ~13 000 places de stationnement
  virtuelles avec leur capacité (Paris impose de garer les vélos sur ces places) ;
- ``geofencing_zones`` : zone de service, zones interdites, zones à vitesse limitée ;
- ``system_pricing_plans`` : tarif.

Les flux annexes sont facultatifs : leur absence n'empêche pas la collecte.
Le champ ``ttl`` indique la fréquence de rafraîchissement conseillée ; le
collecteur s'y conforme.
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
    stations: list[dict[str, Any]] = field(default_factory=list)
    geofencing: dict[str, Any] | None = None
    pricing: list[dict[str, Any]] = field(default_factory=list)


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
        for vtype in self._optional_list(feeds, "vehicle_types", "vehicle_types"):
            if isinstance(vtype, dict) and vtype.get("vehicle_type_id"):
                vehicle_types[str(vtype["vehicle_type_id"])] = vtype

        ttl = status.get("ttl")
        return GbfsSnapshot(
            vehicles=bikes,
            vehicle_types=vehicle_types,
            last_updated=status.get("last_updated"),
            ttl=ttl if isinstance(ttl, int) and ttl > 0 else 300,
            stations=self._stations(feeds),
            geofencing=self._geofencing(feeds),
            pricing=self._optional_list(feeds, "system_pricing_plans", "plans"),
        )

    def _optional(self, feeds: dict[str, str], name: str) -> dict[str, Any] | None:
        """Flux annexe : None s'il est absent ou en erreur (enrichissement facultatif)."""
        if name not in feeds:
            return None
        try:
            return self._get_json(feeds[name])
        except GBFSError:
            return None

    def _optional_list(self, feeds: dict[str, str], name: str, key: str) -> list[Any]:
        payload = self._optional(feeds, name)
        items = ((payload or {}).get("data") or {}).get(key)
        return items if isinstance(items, list) else []

    def _stations(self, feeds: dict[str, str]) -> list[dict[str, Any]]:
        """Fusionne information (position, capacité) et statut (location/retour autorisés)."""
        status = {s.get("station_id"): s
                  for s in self._optional_list(feeds, "station_status", "stations")
                  if isinstance(s, dict)}
        merged = []
        for info in self._optional_list(feeds, "station_information", "stations"):
            if not isinstance(info, dict) or not info.get("station_id"):
                continue
            state = status.get(info["station_id"], {})
            capacity = info.get("vehicle_capacity") or {}
            merged.append({
                "spot_id": str(info["station_id"]),
                "lat": info.get("lat"),
                "lon": info.get("lon"),
                "capacity": sum(v for v in capacity.values() if isinstance(v, int))
                if isinstance(capacity, dict) else 0,
                "is_returning": bool(state.get("is_returning", True)),
                "is_renting": bool(state.get("is_renting", True)),
            })
        return merged

    def _geofencing(self, feeds: dict[str, str]) -> dict[str, Any] | None:
        payload = self._optional(feeds, "geofencing_zones")
        zones = ((payload or {}).get("data") or {}).get("geofencing_zones")
        if isinstance(zones, dict) and isinstance(zones.get("features"), list):
            return zones
        return None
