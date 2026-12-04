"""Zones réglementées (geofencing GBFS) simplifiées pour la carte.

Le flux publie ~580 multipolygones avec leurs règles. On les classe en trois
calques lisibles et on arrondit les coordonnées (5 décimales ≈ 1 m) pour alléger
la réponse de l'API :

- ``service`` : la zone de service (la plus grande, stationnement sur place obligatoire) ;
- ``no_ride`` : circulation interdite (parcs, esplanades) ;
- ``slow`` : vitesse limitée, avec la limite en km/h.
"""
from __future__ import annotations

from typing import Any

PRECISION = 5


def _round_coords(value: Any) -> Any:
    if isinstance(value, list):
        if value and all(isinstance(v, int | float) for v in value):
            return [round(v, PRECISION) for v in value]
        return [_round_coords(v) for v in value]
    return value


def _area(feature: dict[str, Any]) -> float:
    """Aire approximative (degrés²) de l'anneau extérieur de chaque polygone."""
    total = 0.0
    for polygon in feature.get("geometry", {}).get("coordinates", []):
        ring = polygon[0] if polygon else []
        total += abs(sum(ring[i][0] * ring[i + 1][1] - ring[i + 1][0] * ring[i][1]
                         for i in range(len(ring) - 1))) / 2
    return total


def classify(feature: dict[str, Any], is_service: bool) -> tuple[str, int | None] | None:
    if is_service:
        return "service", None
    rules = (feature.get("properties") or {}).get("rules") or [{}]
    rule = rules[0] if isinstance(rules[0], dict) else {}
    if rule.get("ride_allowed") is False and rule.get("ride_through_allowed") is False:
        return "no_ride", None
    speed = rule.get("maximum_speed_kph")
    if isinstance(speed, int | float) and speed < 20:
        return "slow", int(speed)
    return None


def simplify(collection: dict[str, Any] | None) -> dict[str, Any]:
    """FeatureCollection allégée : un ``kind`` (et ``max_kph``) par zone, bbox de service."""
    features = [f for f in (collection or {}).get("features", [])
                if isinstance(f, dict) and (f.get("geometry") or {}).get("type") == "MultiPolygon"]
    if not features:
        return {"type": "FeatureCollection", "features": [], "bounds": None}
    service = max(features, key=_area)
    simplified = []
    for feature in features:
        kind = classify(feature, feature is service)
        if kind is None:
            continue
        properties: dict[str, Any] = {"kind": kind[0]}
        if kind[1] is not None:
            properties["max_kph"] = kind[1]
        simplified.append({
            "type": "Feature",
            "properties": properties,
            "geometry": {"type": "MultiPolygon",
                         "coordinates": _round_coords(feature["geometry"]["coordinates"])},
        })
    lons = [p[0] for poly in service["geometry"]["coordinates"] for p in poly[0]]
    lats = [p[1] for poly in service["geometry"]["coordinates"] for p in poly[0]]
    return {
        "type": "FeatureCollection",
        "features": simplified,
        # [[sud, ouest], [nord, est]] : bornes strictes de la carte
        "bounds": [[round(min(lats), PRECISION), round(min(lons), PRECISION)],
                   [round(max(lats), PRECISION), round(max(lons), PRECISION)]],
    }
