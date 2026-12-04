"""Tournée de recharge : ordre de passage des zones prioritaires.

Départ de la zone au score le plus élevé, ordre construit au plus proche voisin
puis amélioré par 2-opt (on inverse un segment tant que la tournée raccourcit) :
déterministe et explicable, suffisant pour 10 arrêts. Distances à vol d'oiseau
majorées de 30 % (détour urbain) ; durée estimée pour un utilitaire léger à
15 km/h de moyenne plus 1,5 min par batterie échangée (vélos critiques).
"""
from __future__ import annotations

import math
from typing import Any

DETOUR_FACTOR = 1.3
SPEED_KMH = 15.0
SWAP_MINUTES = 1.5
EARTH_RADIUS_KM = 6371.0

# Centroïdes approximatifs des 20 arrondissements et des communes limitrophes
# desservies : sert uniquement à nommer un arrêt (« 8e », « Boulogne »).
SECTORS: list[tuple[str, float, float]] = [
    ("1er", 48.8625, 2.3364), ("2e", 48.8683, 2.3428), ("3e", 48.8630, 2.3601),
    ("4e", 48.8543, 2.3576), ("5e", 48.8445, 2.3497), ("6e", 48.8491, 2.3328),
    ("7e", 48.8562, 2.3122), ("8e", 48.8727, 2.3125), ("9e", 48.8771, 2.3375),
    ("10e", 48.8761, 2.3608), ("11e", 48.8590, 2.3800), ("12e", 48.8350, 2.4213),
    ("13e", 48.8283, 2.3623), ("14e", 48.8292, 2.3266), ("15e", 48.8401, 2.2928),
    ("16e", 48.8604, 2.2620), ("17e", 48.8873, 2.3067), ("18e", 48.8925, 2.3484),
    ("19e", 48.8871, 2.3848), ("20e", 48.8634, 2.4012),
    ("Boulogne", 48.8352, 2.2410), ("Issy", 48.8240, 2.2700), ("Levallois", 48.8950, 2.2870),
    ("Neuilly", 48.8846, 2.2697), ("Clichy", 48.9044, 2.3059), ("Saint-Ouen", 48.9118, 2.3340),
    ("Saint-Denis", 48.9270, 2.3600), ("Aubervilliers", 48.9145, 2.3820),
    ("Pantin", 48.8943, 2.4090), ("Montreuil", 48.8610, 2.4430), ("Vincennes", 48.8474, 2.4390),
    ("Charenton", 48.8226, 2.4120), ("Ivry", 48.8156, 2.3850), ("Montrouge", 48.8163, 2.3166),
    ("Vanves", 48.8216, 2.2900),
]


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi, d_lambda = phi2 - phi1, math.radians(lon2 - lon1)
    a = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(a))


def sector_name(lat: float, lon: float) -> str:
    return _nearest_sector(lat, lon)[0]


def _nearest_sector(lat: float, lon: float) -> tuple[str, float, float]:
    return min(SECTORS, key=lambda s: haversine_km(lat, lon, s[1], s[2]))


def _direction(lat: float, lon: float, center_lat: float, center_lon: float) -> str:
    d_north = lat - center_lat
    d_east = (lon - center_lon) * math.cos(math.radians(lat))
    if abs(d_north) >= abs(d_east):
        return "nord" if d_north >= 0 else "sud"
    return "est" if d_east >= 0 else "ouest"


def _length(path: list[dict[str, Any]]) -> float:
    return sum(haversine_km(a["lat"], a["lon"], b["lat"], b["lon"])
               for a, b in zip(path, path[1:], strict=False))


def two_opt(path: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Inverse des segments tant que la tournée raccourcit (le départ reste fixe)."""
    best = list(path)
    improved = True
    while improved:
        improved = False
        for i in range(1, len(best) - 1):
            for j in range(i + 1, len(best)):
                candidate = best[:i] + best[i:j + 1][::-1] + best[j + 1:]
                if _length(candidate) < _length(best) - 1e-9:
                    best, improved = candidate, True
    return best


def label_stops(stops: list[dict[str, Any]]) -> None:
    """Nom de secteur ; suffixe directionnel quand plusieurs arrêts partagent un secteur."""
    sectors = [_nearest_sector(s["lat"], s["lon"]) for s in stops]
    counts: dict[str, int] = {}
    for sector in sectors:
        counts[sector[0]] = counts.get(sector[0], 0) + 1
    used: set[str] = set()
    for stop, (name, c_lat, c_lon) in zip(stops, sectors, strict=True):
        label = name
        if counts[name] > 1:
            label = f"{name} {_direction(stop['lat'], stop['lon'], c_lat, c_lon)}"
            base, n = label, 2
            while label in used:
                label, n = f"{base} {n}", n + 1
        used.add(label)
        stop["name"] = label


def plan_route(zones: list[dict[str, Any]]) -> dict[str, Any]:
    """Ordonne les zones (déjà classées par score) en tournée, avec distances et durée."""
    if not zones:
        return {"stops": [], "distance_km": 0.0, "duration_min": 0, "critical": 0, "low": 0}
    remaining = list(zones[1:])
    ordered = [zones[0]]
    while remaining:
        last = ordered[-1]
        nearest = min(remaining, key=lambda z: haversine_km(last["lat"], last["lon"], z["lat"], z["lon"]))
        remaining.remove(nearest)
        ordered.append(nearest)
    ordered = two_opt(ordered)

    stops, total_km, minutes = [], 0.0, 0.0
    for index, zone in enumerate(ordered):
        leg = 0.0
        if index:
            previous = ordered[index - 1]
            leg = haversine_km(previous["lat"], previous["lon"], zone["lat"], zone["lon"]) * DETOUR_FACTOR
        total_km += leg
        minutes += leg / SPEED_KMH * 60 + SWAP_MINUTES * zone["critical"]
        stops.append({
            **zone,
            "order": index + 1,
            "priority_rank": zones.index(zone) + 1,
            "leg_km": round(leg, 2),
        })
    label_stops(stops)
    return {
        "stops": stops,
        "distance_km": round(total_km, 1),
        "duration_min": round(minutes),
        "critical": sum(z["critical"] for z in ordered),
        "low": sum(z["low"] for z in ordered),
    }
