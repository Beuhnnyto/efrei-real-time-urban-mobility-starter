"""Règles métier partagées par l'ETL, l'API et les tests.

Toutes les règles sont volontairement explicites et centralisées ici afin
d'être documentées une seule fois (voir docs/etl.md).
"""
from __future__ import annotations

import math

CRITICAL_BELOW = 20.0
LOW_BELOW = 40.0

# Emprise acceptée : Paris intra-muros + petite couronne desservie par Dott
LAT_MIN, LAT_MAX = 48.75, 48.95
LON_MIN, LON_MAX = 2.15, 2.55


def battery_level(battery_pct: float | None) -> str:
    """Classe de batterie affichée sur le dashboard (critique / faible / correct)."""
    if battery_pct is None or (isinstance(battery_pct, float) and math.isnan(battery_pct)):
        return "unknown"
    if battery_pct < CRITICAL_BELOW:
        return "critical"
    if battery_pct < LOW_BELOW:
        return "low"
    return "ok"


def is_available(is_disabled: bool, is_reserved: bool) -> bool:
    """Disponibilité *estimée* : ni désactivé, ni réservé.

    Ce n'est pas une garantie commerciale : un véhicule peut être hors zone de
    location, en maintenance non signalée, ou sa remontée peut être périmée.
    """
    return not is_disabled and not is_reserved


def vehicle_status(is_disabled: bool, is_reserved: bool) -> str:
    """Statut unique pour la répartition des statuts (désactivé prime sur réservé)."""
    if is_disabled:
        return "disabled"
    if is_reserved:
        return "reserved"
    return "available"


def in_service_area(lat: float, lon: float) -> bool:
    return LAT_MIN <= lat <= LAT_MAX and LON_MIN <= lon <= LON_MAX


def zone_id(lat: float, lon: float, cell_deg: float) -> str:
    """Identifiant de cellule de grille (ligne:colonne) servant aux zones de recharge."""
    row = math.floor((lat - LAT_MIN) / cell_deg)
    col = math.floor((lon - LON_MIN) / cell_deg)
    return f"{row}:{col}"


def zone_center(zone: str, cell_deg: float) -> tuple[float, float]:
    row, col = (int(part) for part in zone.split(":"))
    return (
        round(LAT_MIN + (row + 0.5) * cell_deg, 6),
        round(LON_MIN + (col + 0.5) * cell_deg, 6),
    )
