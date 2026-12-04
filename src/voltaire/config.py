"""Configuration lue exclusivement depuis l'environnement (12-factor).

Aucune valeur sensible n'a de défaut : le mot de passe PostgreSQL doit être
fourni par l'environnement (Secret Kubernetes, fichier .env local non versionné).
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field


def _env(name: str, default: str) -> str:
    return os.environ.get(name, default)


def _env_list(name: str, default: str) -> list[str]:
    return [item.strip() for item in _env(name, default).split(",") if item.strip()]


@dataclass(frozen=True)
class Settings:
    gbfs_discovery_url: str = "https://gbfs.api.ridedott.com/public/v2/paris/gbfs.json"
    weather_url: str = "https://api.open-meteo.com/v1/forecast"
    weather_latitude: float = 48.8566
    weather_longitude: float = 2.3522
    http_timeout: float = 20.0

    postgres_dsn: str = ""

    cassandra_hosts: list[str] = field(default_factory=lambda: ["localhost"])
    cassandra_port: int = 9042
    cassandra_keyspace: str = "voltaire"
    cassandra_datacenter: str = "dc1"
    cassandra_replication_factor: int = 3
    cassandra_vehicle_ttl_days: int = 7

    # Grille des zones de recharge prioritaires (en degrés, ~550 m x 370 m à Paris)
    zone_cell_deg: float = 0.005
    # Au-delà de cet âge, une remontée GPS/batterie est considérée comme périmée
    stale_after_minutes: int = 60

    @classmethod
    def from_env(cls) -> Settings:
        password = os.environ.get("POSTGRES_PASSWORD", "")
        dsn = os.environ.get("POSTGRES_DSN") or (
            f"host={_env('POSTGRES_HOST', 'localhost')} "
            f"port={_env('POSTGRES_PORT', '5432')} "
            f"dbname={_env('POSTGRES_DB', 'voltaire')} "
            f"user={_env('POSTGRES_USER', 'voltaire')} "
            f"password={password}"
        )
        return cls(
            gbfs_discovery_url=_env("GBFS_DISCOVERY_URL", cls.gbfs_discovery_url),
            weather_url=_env("WEATHER_URL", cls.weather_url),
            weather_latitude=float(_env("WEATHER_LATITUDE", str(cls.weather_latitude))),
            weather_longitude=float(_env("WEATHER_LONGITUDE", str(cls.weather_longitude))),
            http_timeout=float(_env("HTTP_TIMEOUT", str(cls.http_timeout))),
            postgres_dsn=dsn,
            cassandra_hosts=_env_list("CASSANDRA_HOSTS", "localhost"),
            cassandra_port=int(_env("CASSANDRA_PORT", str(cls.cassandra_port))),
            cassandra_keyspace=_env("CASSANDRA_KEYSPACE", cls.cassandra_keyspace),
            cassandra_datacenter=_env("CASSANDRA_DC", cls.cassandra_datacenter),
            cassandra_replication_factor=int(
                _env("CASSANDRA_RF", str(cls.cassandra_replication_factor))
            ),
            cassandra_vehicle_ttl_days=int(
                _env("CASSANDRA_VEHICLE_TTL_DAYS", str(cls.cassandra_vehicle_ttl_days))
            ),
            zone_cell_deg=float(_env("ZONE_CELL_DEG", str(cls.zone_cell_deg))),
            stale_after_minutes=int(_env("STALE_AFTER_MINUTES", str(cls.stale_after_minutes))),
        )
