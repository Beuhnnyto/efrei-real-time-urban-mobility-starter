"""PostgreSQL : état courant de la flotte, référentiel des types et journal d'ingestion.

Rôle : répondre vite aux requêtes filtrées du dashboard sur *le dernier* état
connu (une ligne par véhicule), et tracer chaque exécution du pipeline avec son
rapport qualité. L'historique long est confié à Cassandra.
"""
from __future__ import annotations

from collections.abc import Callable, Iterable
from contextlib import AbstractContextManager
from typing import Any

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from voltaire.storage import VehicleFilters

SCHEMA = """
CREATE TABLE IF NOT EXISTS ingestion_runs (
    id                  BIGSERIAL PRIMARY KEY,
    started_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at         TIMESTAMPTZ,
    status              TEXT NOT NULL DEFAULT 'running',
    source_last_updated TIMESTAMPTZ,
    feed_ttl            INTEGER,
    raw_count           INTEGER,
    valid_count         INTEGER,
    rejected_count      INTEGER,
    quality             JSONB,
    weather             JSONB,
    kpis                JSONB,
    error               TEXT
);
CREATE INDEX IF NOT EXISTS ingestion_runs_finished_idx ON ingestion_runs (finished_at DESC);

CREATE TABLE IF NOT EXISTS vehicle_types (
    vehicle_type    TEXT PRIMARY KEY,
    form_factor     TEXT,
    propulsion_type TEXT,
    max_range_km    NUMERIC(7, 2),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS vehicles_current (
    vehicle_id    TEXT PRIMARY KEY,
    vehicle_type  TEXT NOT NULL,
    form_factor   TEXT NOT NULL,
    lat           DOUBLE PRECISION NOT NULL,
    lon           DOUBLE PRECISION NOT NULL,
    battery_pct   NUMERIC(4, 1),
    range_km      NUMERIC(7, 2),
    is_disabled   BOOLEAN NOT NULL,
    is_reserved   BOOLEAN NOT NULL,
    is_available  BOOLEAN NOT NULL,
    is_stale      BOOLEAN NOT NULL,
    status        TEXT NOT NULL,
    battery_level TEXT NOT NULL,
    zone_id       TEXT NOT NULL,
    last_reported TIMESTAMPTZ NOT NULL,
    run_id        BIGINT NOT NULL REFERENCES ingestion_runs (id)
);
CREATE INDEX IF NOT EXISTS vehicles_current_battery_idx ON vehicles_current (battery_pct);
ALTER TABLE vehicles_current ADD COLUMN IF NOT EXISTS spot_id TEXT;

-- Places de stationnement virtuelles et leur occupation estimée au dernier passage
CREATE TABLE IF NOT EXISTS parking_spots (
    spot_id  TEXT PRIMARY KEY,
    lat      DOUBLE PRECISION NOT NULL,
    lon      DOUBLE PRECISION NOT NULL,
    capacity INTEGER NOT NULL,
    occupied INTEGER NOT NULL,
    parked   INTEGER NOT NULL,
    zone_id  TEXT NOT NULL,
    run_id   BIGINT NOT NULL REFERENCES ingestion_runs (id)
);
CREATE INDEX IF NOT EXISTS parking_spots_zone_idx ON parking_spots (zone_id);

-- Référentiels publiés par le flux (zones réglementées, tarif), un document par clé
CREATE TABLE IF NOT EXISTS reference_data (
    key        TEXT PRIMARY KEY,
    payload    JSONB NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
"""

VEHICLE_COLUMNS = (
    "vehicle_id", "vehicle_type", "form_factor", "lat", "lon", "battery_pct", "range_km",
    "is_disabled", "is_reserved", "is_available", "is_stale", "status", "battery_level",
    "zone_id", "last_reported", "spot_id",
)

SPOT_COLUMNS = ("spot_id", "lat", "lon", "capacity", "occupied", "parked", "zone_id")

RUN_COLUMNS = (
    "id, started_at, finished_at, status, source_last_updated, feed_ttl, raw_count, "
    "valid_count, rejected_count, quality, weather, kpis, error"
)


def build_vehicle_query(filters: VehicleFilters) -> tuple[str, list[Any]]:
    """Construit la requête filtrée (paramètres liés, aucune concaténation de valeurs)."""
    clauses: list[str] = []
    params: list[Any] = []
    if filters.battery_min is not None:
        clauses.append("battery_pct >= %s")
        params.append(filters.battery_min)
    if filters.battery_max is not None:
        clauses.append("battery_pct < %s")
        params.append(filters.battery_max)
    if filters.range_min_km is not None:
        clauses.append("range_km >= %s")
        params.append(filters.range_min_km)
    if filters.availability == "available":
        clauses.append("is_available")
    elif filters.availability == "unavailable":
        clauses.append("NOT is_available")
    if filters.vehicle_type:
        clauses.append("vehicle_type = %s")
        params.append(filters.vehicle_type)
    where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
    sql = f"SELECT {', '.join(VEHICLE_COLUMNS)} FROM vehicles_current{where}"  # noqa: S608
    return sql + " ORDER BY battery_pct ASC NULLS LAST", params


def _normalize(row: dict[str, Any]) -> dict[str, Any]:
    """NUMERIC -> float pour la sérialisation JSON."""
    for key in ("battery_pct", "range_km", "max_range_km"):
        if row.get(key) is not None:
            row[key] = float(row[key])
    return row


class PostgresStore:
    def __init__(self, connect: Callable[[], AbstractContextManager[Any]]) -> None:
        self._connect = connect

    @classmethod
    def from_dsn(cls, dsn: str) -> PostgresStore:
        import psycopg

        return cls(lambda: psycopg.connect(dsn, connect_timeout=5))

    def init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(SCHEMA)

    def ping(self) -> bool:
        try:
            with self._connect() as conn:
                conn.execute("SELECT 1")
            return True
        except Exception:  # noqa: BLE001 - le health check ne doit jamais lever
            return False

    def start_run(self) -> int:
        with self._connect() as conn:
            return conn.execute(
                "INSERT INTO ingestion_runs (status) VALUES ('running') RETURNING id"
            ).fetchone()[0]

    def finish_run(
        self,
        run_id: int,
        *,
        status: str,
        quality: dict[str, Any] | None = None,
        weather: dict[str, Any] | None = None,
        kpis: dict[str, Any] | None = None,
        source_last_updated: Any = None,
        feed_ttl: int | None = None,
        error: str | None = None,
    ) -> None:
        quality = quality or {}
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE ingestion_runs SET finished_at = now(), status = %s,
                    source_last_updated = %s, feed_ttl = %s, raw_count = %s,
                    valid_count = %s, rejected_count = %s, quality = %s,
                    weather = %s, kpis = %s, error = %s
                WHERE id = %s
                """,
                (
                    status, source_last_updated, feed_ttl, quality.get("raw_count"),
                    quality.get("valid_count"), quality.get("rejected_count"),
                    Jsonb(quality), Jsonb(weather) if weather else None,
                    Jsonb(kpis) if kpis else None, error, run_id,
                ),
            )

    def upsert_vehicle_types(self, vehicle_types: dict[str, dict[str, Any]]) -> None:
        if not vehicle_types:
            return
        rows = [
            (
                type_id,
                vt.get("form_factor"),
                vt.get("propulsion_type"),
                vt["max_range_meters"] / 1000 if vt.get("max_range_meters") else None,
            )
            for type_id, vt in vehicle_types.items()
        ]
        with self._connect() as conn, conn.cursor() as cur:
            cur.executemany(
                """
                INSERT INTO vehicle_types (vehicle_type, form_factor, propulsion_type, max_range_km)
                VALUES (%s, %s, %s, %s)
                ON CONFLICT (vehicle_type) DO UPDATE SET form_factor = EXCLUDED.form_factor,
                    propulsion_type = EXCLUDED.propulsion_type,
                    max_range_km = EXCLUDED.max_range_km, updated_at = now()
                """,
                rows,
            )

    def replace_current_vehicles(self, run_id: int, vehicles: Iterable[dict[str, Any]]) -> int:
        """Remplace atomiquement l'état courant par le dernier snapshot (COPY en transaction)."""
        count = 0
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute("DELETE FROM vehicles_current")
            columns = ", ".join((*VEHICLE_COLUMNS, "run_id"))
            with cur.copy(f"COPY vehicles_current ({columns}) FROM STDIN") as copy:
                for vehicle in vehicles:
                    copy.write_row([vehicle.get(c) for c in VEHICLE_COLUMNS] + [run_id])
                    count += 1
        return count

    def current_vehicle_ids(self) -> set[str]:
        """Identifiants de l'état courant AVANT remplacement (départs / arrivées)."""
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute("SELECT vehicle_id FROM vehicles_current")
            return {row[0] for row in cur.fetchall()}

    def replace_parking_spots(self, run_id: int, spots: Iterable[dict[str, Any]]) -> int:
        count = 0
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute("DELETE FROM parking_spots")
            columns = ", ".join((*SPOT_COLUMNS, "run_id"))
            with cur.copy(f"COPY parking_spots ({columns}) FROM STDIN") as copy:
                for spot in spots:
                    copy.write_row([spot[c] for c in SPOT_COLUMNS] + [run_id])
                    count += 1
        return count

    def parking_by_zone(self) -> dict[str, dict[str, int]]:
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT zone_id, count(*), sum(capacity), sum(capacity - occupied) "
                "FROM parking_spots GROUP BY zone_id"
            )
            return {zone: {"spots": n, "capacity": int(cap or 0), "free": int(free or 0)}
                    for zone, n, cap, free in cur.fetchall()}

    def parking_spots_in_bbox(self, south: float, west: float, north: float, east: float,
                              limit: int = 3000) -> list[dict[str, Any]]:
        with self._connect() as conn, conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                f"SELECT {', '.join(SPOT_COLUMNS)} FROM parking_spots "  # noqa: S608
                "WHERE lat BETWEEN %s AND %s AND lon BETWEEN %s AND %s LIMIT %s",
                (south, north, west, east, limit),
            )
            return cur.fetchall()

    def save_reference(self, key: str, payload: Any) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO reference_data (key, payload) VALUES (%s, %s) "
                "ON CONFLICT (key) DO UPDATE SET payload = EXCLUDED.payload, updated_at = now()",
                (key, Jsonb(payload)),
            )

    def reference(self, key: str) -> Any:
        with self._connect() as conn:
            row = conn.execute("SELECT payload FROM reference_data WHERE key = %s",
                               (key,)).fetchone()
        return row[0] if row else None

    def fetch_vehicles(self, filters: VehicleFilters) -> list[dict[str, Any]]:
        sql, params = build_vehicle_query(filters)
        with self._connect() as conn, conn.cursor(row_factory=dict_row) as cur:
            cur.execute(sql, params)
            return [_normalize(row) for row in cur.fetchall()]

    def fetch_vehicle(self, vehicle_id: str) -> dict[str, Any] | None:
        with self._connect() as conn, conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                f"SELECT {', '.join(VEHICLE_COLUMNS)} FROM vehicles_current "  # noqa: S608
                "WHERE vehicle_id = %s",
                (vehicle_id,),
            )
            row = cur.fetchone()
        return _normalize(row) if row else None

    def vehicle_types(self) -> list[dict[str, Any]]:
        with self._connect() as conn, conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                "SELECT t.vehicle_type, t.form_factor, t.propulsion_type, t.max_range_km, "
                "count(v.vehicle_id) AS vehicles FROM vehicle_types t "
                "LEFT JOIN vehicles_current v USING (vehicle_type) "
                "GROUP BY t.vehicle_type ORDER BY t.vehicle_type"
            )
            return [_normalize(row) for row in cur.fetchall()]

    def latest_run(self, successful_only: bool = True) -> dict[str, Any] | None:
        condition = "WHERE status IN ('success', 'partial')" if successful_only else ""
        with self._connect() as conn, conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                f"SELECT {RUN_COLUMNS} FROM ingestion_runs {condition} "  # noqa: S608
                "ORDER BY id DESC LIMIT 1"
            )
            return cur.fetchone()

    def recent_runs(self, limit: int = 20) -> list[dict[str, Any]]:
        with self._connect() as conn, conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                f"SELECT {RUN_COLUMNS} FROM ingestion_runs ORDER BY id DESC LIMIT %s",  # noqa: S608
                (limit,),
            )
            return cur.fetchall()
