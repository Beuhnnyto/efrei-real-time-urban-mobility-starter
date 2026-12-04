"""Couches de persistance : PostgreSQL (état courant) et Cassandra (historique)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

Availability = Literal["all", "available", "unavailable"]


@dataclass(frozen=True)
class VehicleFilters:
    battery_min: float | None = None
    battery_max: float | None = None
    range_min_km: float | None = None
    availability: Availability = "all"
    vehicle_type: str | None = None
