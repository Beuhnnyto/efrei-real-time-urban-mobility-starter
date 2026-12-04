"""Conditions météo courantes à Paris via Open-Meteo (sans clé API)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import requests

from voltaire.sources import build_session

CURRENT_FIELDS = ("temperature_2m", "relative_humidity_2m", "precipitation", "wind_speed_10m")


class WeatherAPIError(RuntimeError):
    """Open-Meteo indisponible ou réponse invalide."""


@dataclass(frozen=True)
class Weather:
    observed_at: str | None
    temperature_c: float | None
    humidity_pct: float | None
    precipitation_mm: float | None
    wind_kmh: float | None


def _as_float(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


class WeatherClient:
    def __init__(
        self,
        url: str,
        latitude: float,
        longitude: float,
        session: requests.Session | None = None,
        timeout: float = 20.0,
    ) -> None:
        self.url = url
        self.latitude = latitude
        self.longitude = longitude
        self.session = session or build_session()
        self.timeout = timeout

    def current(self) -> Weather:
        params = {
            "latitude": self.latitude,
            "longitude": self.longitude,
            "current": ",".join(CURRENT_FIELDS),
            "timezone": "Europe/Paris",
        }
        try:
            response = self.session.get(self.url, params=params, timeout=self.timeout)
            response.raise_for_status()
            payload = response.json()
        except requests.RequestException as exc:
            raise WeatherAPIError(f"Open-Meteo injoignable : {exc}") from exc
        except ValueError as exc:
            raise WeatherAPIError("Réponse Open-Meteo non JSON") from exc

        current = payload.get("current") if isinstance(payload, dict) else None
        if not isinstance(current, dict):
            raise WeatherAPIError("Champ 'current' absent de la réponse Open-Meteo")
        return Weather(
            observed_at=current.get("time"),
            temperature_c=_as_float(current.get("temperature_2m")),
            humidity_pct=_as_float(current.get("relative_humidity_2m")),
            precipitation_mm=_as_float(current.get("precipitation")),
            wind_kmh=_as_float(current.get("wind_speed_10m")),
        )
