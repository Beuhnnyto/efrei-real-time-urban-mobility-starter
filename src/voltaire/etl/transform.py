"""Nettoyage, validation et normalisation des véhicules GBFS avec Pandas.

Entrée : liste brute ``data.bikes`` du flux free_bike_status.
Sortie : DataFrame normalisé + rapport qualité (lignes rejetées par motif).

Transformations (détaillées dans docs/etl.md) :
- identifiant obligatoire, doublons supprimés (on garde la remontée la plus récente) ;
- coordonnées numériques et dans l'emprise de service ;
- batterie normalisée en % : l'échelle est détectée par lot (max <= 1 => fraction) ;
- autonomie convertie de mètres en km, valeurs négatives rejetées ;
- dates ``last_reported`` (epoch s) converties en UTC, dates futures rejetées,
  remontées plus vieilles que ``stale_after_minutes`` marquées ``is_stale`` ;
- enrichissement par le référentiel vehicle_types (forme, autonomie max).
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

import pandas as pd

from voltaire.etl import rules

OUTPUT_COLUMNS = [
    "vehicle_id",
    "vehicle_type",
    "form_factor",
    "lat",
    "lon",
    "battery_pct",
    "range_km",
    "is_disabled",
    "is_reserved",
    "is_available",
    "is_stale",
    "status",
    "battery_level",
    "zone_id",
    "last_reported",
]

FUTURE_TOLERANCE = timedelta(minutes=5)


@dataclass
class QualityReport:
    raw_count: int = 0
    valid_count: int = 0
    duplicates: int = 0
    rejected: dict[str, int] = field(default_factory=dict)
    battery_scale: str = "fraction"

    @property
    def rejected_count(self) -> int:
        return sum(self.rejected.values())

    def as_dict(self) -> dict[str, Any]:
        return {
            "raw_count": self.raw_count,
            "valid_count": self.valid_count,
            "duplicates": self.duplicates,
            "rejected_count": self.rejected_count,
            "rejected": dict(self.rejected),
            "battery_scale": self.battery_scale,
        }


def _to_bool(series: pd.Series) -> pd.Series:
    """Convertit bool / 0-1 / 'true'-'false' ; tout le reste devient NA."""
    # True/False couvrent aussi 1/0 (mêmes valeurs de hachage en Python)
    mapping = {True: True, False: False, "true": True, "false": False, "1": True, "0": False}

    def convert(value: Any) -> Any:
        key = value.strip().lower() if isinstance(value, str) else value
        try:
            return mapping.get(key, pd.NA)
        except TypeError:  # valeur non hachable (liste, dict...)
            return pd.NA

    return series.map(convert)


def _reject(df: pd.DataFrame, mask: pd.Series, reason: str, counter: Counter) -> pd.DataFrame:
    count = int(mask.sum())
    if count:
        counter[reason] += count
    return df.loc[~mask]


def clean_vehicles(
    raw: list[dict[str, Any]],
    vehicle_types: dict[str, dict[str, Any]] | None = None,
    *,
    now: datetime | None = None,
    stale_after_minutes: int = 90,
    zone_cell_deg: float = 0.005,
) -> tuple[pd.DataFrame, QualityReport]:
    now = now or datetime.now(UTC)
    vehicle_types = vehicle_types or {}
    report = QualityReport(raw_count=len(raw))
    rejected: Counter[str] = Counter()

    records = [row for row in raw if isinstance(row, dict)]
    if len(records) != len(raw):
        rejected["not_an_object"] += len(raw) - len(records)
    df = pd.DataFrame.from_records(records)
    if df.empty:
        report.rejected = dict(rejected)
        return pd.DataFrame(columns=OUTPUT_COLUMNS), report

    for column in ("bike_id", "vehicle_type_id", "lat", "lon", "current_fuel_percent",
                   "current_range_meters", "is_disabled", "is_reserved", "last_reported"):
        if column not in df.columns:
            df[column] = None

    # Identifiant
    df["vehicle_id"] = df["bike_id"].map(
        lambda v: str(v).strip() if isinstance(v, str | int) and str(v).strip() else None
    )
    df = _reject(df, df["vehicle_id"].isna(), "missing_id", rejected)

    # Coordonnées
    df["lat"] = pd.to_numeric(df["lat"], errors="coerce")
    df["lon"] = pd.to_numeric(df["lon"], errors="coerce")
    df = _reject(df, df["lat"].isna() | df["lon"].isna(), "invalid_coordinates", rejected)
    outside = ~df.apply(lambda r: rules.in_service_area(r["lat"], r["lon"]), axis=1).astype(bool)
    df = _reject(df, outside, "outside_service_area", rejected)

    # Statuts
    df["is_disabled"] = _to_bool(df["is_disabled"])
    df["is_reserved"] = _to_bool(df["is_reserved"])
    df = _reject(df, df["is_disabled"].isna() | df["is_reserved"].isna(), "invalid_status",
                 rejected)
    df["is_disabled"] = df["is_disabled"].astype(bool)
    df["is_reserved"] = df["is_reserved"].astype(bool)

    # Batterie : échelle détectée sur le lot
    battery = pd.to_numeric(df["current_fuel_percent"], errors="coerce")
    report.battery_scale = "fraction" if battery.dropna().le(1).all() else "percent"
    if report.battery_scale == "fraction":
        battery = battery * 100
    df["battery_pct"] = battery.round(1)
    df = _reject(df, df["battery_pct"].lt(0) | df["battery_pct"].gt(100), "battery_out_of_range",
                 rejected)

    # Autonomie (m -> km)
    range_m = pd.to_numeric(df["current_range_meters"], errors="coerce")
    df["range_km"] = (range_m / 1000).round(2)
    df = _reject(df, range_m.lt(0), "negative_range", rejected)

    # Dates
    reported = pd.to_datetime(pd.to_numeric(df["last_reported"], errors="coerce"),
                              unit="s", utc=True)
    df["last_reported"] = reported.fillna(pd.Timestamp(now))
    df = _reject(df, df["last_reported"] > pd.Timestamp(now + FUTURE_TOLERANCE),
                 "future_timestamp", rejected)
    df["is_stale"] = df["last_reported"] < pd.Timestamp(now - timedelta(minutes=stale_after_minutes))

    # Doublons : on garde la remontée la plus récente
    before = len(df)
    df = df.sort_values("last_reported").drop_duplicates("vehicle_id", keep="last")
    report.duplicates = before - len(df)

    # Enrichissement et règles métier
    df["vehicle_type"] = df["vehicle_type_id"].fillna("unknown").astype(str)
    df["form_factor"] = df["vehicle_type"].map(
        lambda t: vehicle_types.get(t, {}).get("form_factor", "unknown")
    )
    df["is_available"] = [rules.is_available(d, r)
                          for d, r in zip(df["is_disabled"], df["is_reserved"], strict=True)]
    df["status"] = [rules.vehicle_status(d, r)
                    for d, r in zip(df["is_disabled"], df["is_reserved"], strict=True)]
    df["battery_level"] = [rules.battery_level(None if pd.isna(b) else b) for b in df["battery_pct"]]
    df["zone_id"] = [rules.zone_id(la, lo, zone_cell_deg) for la, lo in zip(df["lat"], df["lon"],
                                                                             strict=True)]

    df = df[OUTPUT_COLUMNS].reset_index(drop=True)
    df = df.astype(object).where(df.notna(), None)
    report.valid_count = len(df)
    report.rejected = dict(rejected)
    return df, report
