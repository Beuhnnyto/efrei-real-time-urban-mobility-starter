"""Places de stationnement virtuelles : rattachement des vélos et occupation.

Paris impose de garer les vélos en libre-service sur des emplacements dédiés ;
Dott les publie comme ~13 000 « stations » virtuelles (station_information),
avec une capacité (souvent 3). Les vélos restent publiés en free-floating : on
rattache chaque vélo à la place la plus proche à moins de ``MAX_DISTANCE_M``
(77 % des vélos le sont, mesuré le 04/12/2026) pour estimer les places libres,
l'équivalent des « bornes libres » d'un système à stations.
"""
from __future__ import annotations

import math
from collections import Counter, defaultdict
from collections.abc import Iterable
from typing import Any

from voltaire.etl import rules

MAX_DISTANCE_M = 25.0
GRID_DEG = 0.0005  # ~55 m : on cherche dans la cellule et ses 8 voisines
M_PER_DEG_LAT = 111_320.0


def _meters(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Distance équirectangulaire, exacte à moins de 0,1 % à l'échelle d'une rue."""
    x = (lon2 - lon1) * math.cos(math.radians((lat1 + lat2) / 2)) * M_PER_DEG_LAT
    y = (lat2 - lat1) * M_PER_DEG_LAT
    return math.hypot(x, y)


def valid_spots(stations: Iterable[dict[str, Any]], cell_deg: float) -> list[dict[str, Any]]:
    """Places dans l'emprise de service, avec leur cellule de zone."""
    spots = []
    for station in stations:
        lat, lon = station.get("lat"), station.get("lon")
        if not isinstance(lat, int | float) or not isinstance(lon, int | float):
            continue
        if not rules.in_service_area(lat, lon):
            continue
        spots.append({
            "spot_id": station["spot_id"],
            "lat": float(lat),
            "lon": float(lon),
            "capacity": max(0, int(station.get("capacity") or 0)),
            "zone_id": rules.zone_id(lat, lon, cell_deg),
        })
    return spots


def assign_vehicles(vehicles: list[dict[str, Any]], spots: list[dict[str, Any]],
                    max_distance_m: float = MAX_DISTANCE_M) -> dict[str, str | None]:
    """vehicle_id -> spot_id de la place la plus proche (None au-delà du seuil)."""
    grid: dict[tuple[int, int], list[dict[str, Any]]] = defaultdict(list)
    for spot in spots:
        grid[(math.floor(spot["lat"] / GRID_DEG), math.floor(spot["lon"] / GRID_DEG))].append(spot)

    assignment: dict[str, str | None] = {}
    for vehicle in vehicles:
        row, col = math.floor(vehicle["lat"] / GRID_DEG), math.floor(vehicle["lon"] / GRID_DEG)
        best, best_distance = None, max_distance_m
        for d_row in (-1, 0, 1):
            for d_col in (-1, 0, 1):
                for spot in grid.get((row + d_row, col + d_col), ()):
                    distance = _meters(vehicle["lat"], vehicle["lon"], spot["lat"], spot["lon"])
                    if distance <= best_distance:
                        best, best_distance = spot["spot_id"], distance
        assignment[vehicle["vehicle_id"]] = best
    return assignment


def occupancy(spots: list[dict[str, Any]], assignment: dict[str, str | None]) -> list[dict[str, Any]]:
    """Places avec ``occupied`` (vélos rattachés, plafonné à la capacité) et ``free``."""
    counts = Counter(spot_id for spot_id in assignment.values() if spot_id)
    result = []
    for spot in spots:
        parked = counts.get(spot["spot_id"], 0)
        occupied = min(parked, spot["capacity"])
        result.append({**spot, "parked": parked, "occupied": occupied,
                       "free": spot["capacity"] - occupied})
    return result


def summarize(spots: list[dict[str, Any]], assignment: dict[str, str | None]) -> dict[str, Any]:
    """Synthèse flotte : places, capacité, places libres, vélos garés hors place."""
    attached = sum(1 for spot_id in assignment.values() if spot_id)
    capacity = sum(s["capacity"] for s in spots)
    occupied = sum(s.get("occupied", 0) for s in spots)
    return {
        "spots": len(spots),
        "capacity": capacity,
        "occupied": occupied,
        "free": capacity - occupied,
        "vehicles_on_spot": attached,
        "vehicles_off_spot": len(assignment) - attached,
        "occupancy_rate": round(100 * occupied / capacity, 1) if capacity else 0.0,
    }
