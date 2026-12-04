"""Calculs d'indicateurs purs (sans I/O), utilisés par le pipeline et par l'API."""
from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping
from statistics import fmean
from typing import Any

from voltaire.etl import rules

Vehicle = Mapping[str, Any]

BATTERY_BUCKET = 10
RANGE_BUCKET_KM = 10
RANGE_MAX_KM = 80


def _mean(values: Iterable[float | None]) -> float | None:
    numbers = [v for v in values if v is not None]
    return round(fmean(numbers), 1) if numbers else None


def compute_kpis(vehicles: list[Vehicle]) -> dict[str, Any]:
    total = len(vehicles)
    available = sum(1 for v in vehicles if v["is_available"])
    return {
        "total": total,
        "available": available,
        "availability_rate": round(100 * available / total, 1) if total else 0.0,
        "avg_battery_pct": _mean(v["battery_pct"] for v in vehicles),
        "critical": sum(1 for v in vehicles if v["battery_level"] == "critical"),
        "disabled": sum(1 for v in vehicles if v["is_disabled"]),
        "reserved": sum(1 for v in vehicles if v["is_reserved"]),
        "avg_range_km": _mean(v["range_km"] for v in vehicles),
        "stale": sum(1 for v in vehicles if v.get("is_stale")),
    }


def battery_distribution(vehicles: list[Vehicle]) -> list[dict[str, Any]]:
    """Histogramme par tranches de 10 % ; chaque tranche porte sa classe de couleur."""
    counts = Counter(
        min(int(v["battery_pct"] // BATTERY_BUCKET), 9)
        for v in vehicles if v["battery_pct"] is not None
    )
    return [
        {
            "label": f"{i * BATTERY_BUCKET}-{(i + 1) * BATTERY_BUCKET}%",
            "count": counts.get(i, 0),
            "level": rules.battery_level(i * BATTERY_BUCKET),
        }
        for i in range(10)
    ]


def range_distribution(vehicles: list[Vehicle]) -> list[dict[str, Any]]:
    last = RANGE_MAX_KM // RANGE_BUCKET_KM
    counts = Counter(
        min(int(v["range_km"] // RANGE_BUCKET_KM), last)
        for v in vehicles if v["range_km"] is not None
    )
    buckets = []
    for i in range(last + 1):
        label = (f"{i * RANGE_BUCKET_KM}-{(i + 1) * RANGE_BUCKET_KM} km" if i < last
                 else f"{RANGE_MAX_KM}+ km")
        buckets.append({"label": label, "count": counts.get(i, 0)})
    return buckets


def status_breakdown(vehicles: list[Vehicle]) -> list[dict[str, Any]]:
    counts = Counter(v["status"] for v in vehicles)
    return [{"status": s, "count": counts.get(s, 0)} for s in ("available", "reserved", "disabled")]


def recharge_zones(vehicles: list[Vehicle], cell_deg: float, limit: int = 10) -> list[dict]:
    """Classement des cellules où une tournée de recharge rapporte le plus.

    Score = véhicules critiques + 0,5 x véhicules faibles. Les cellules sans
    véhicule critique ni faible sont ignorées.
    """
    cells: dict[str, dict[str, Any]] = defaultdict(
        lambda: {"vehicles": 0, "critical": 0, "low": 0, "batteries": []}
    )
    for v in vehicles:
        cell = cells[v["zone_id"]]
        cell["vehicles"] += 1
        cell["critical"] += v["battery_level"] == "critical"
        cell["low"] += v["battery_level"] == "low"
        cell["batteries"].append(v["battery_pct"])

    ranked = []
    for zone, cell in cells.items():
        score = cell["critical"] + 0.5 * cell["low"]
        if score == 0:
            continue
        lat, lon = rules.zone_center(zone, cell_deg)
        ranked.append({
            "zone_id": zone,
            "lat": lat,
            "lon": lon,
            "vehicles": cell["vehicles"],
            "critical": cell["critical"],
            "low": cell["low"],
            "avg_battery_pct": _mean(cell["batteries"]),
            "score": score,
        })
    ranked.sort(key=lambda z: (-z["score"], z["zone_id"]))
    return ranked[:limit]
