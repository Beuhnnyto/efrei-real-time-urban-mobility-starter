"""Cassandra : historisation des snapshots (séries temporelles).

Modèle orienté requêtes (une table par question posée) :

- ``fleet_snapshots_by_day`` — « comment la flotte a-t-elle évolué sur la période ? »
  Partition = jour, clustering = horodatage décroissant. Une ligne par collecte,
  ~288 lignes/jour : partitions petites et bornées.
- ``vehicle_snapshots_by_day`` — « quel est l'historique de ce véhicule ? »
  Partition = (véhicule, jour) pour éviter les partitions infinies ; TTL de
  7 jours par défaut pour borner le volume (≈ 5 000 véhicules x 288 collectes/jour).

Niveaux de cohérence applicatifs :
- agrégats flotte : LOCAL_QUORUM en écriture et lecture (R + W > RF => lecture
  de la dernière valeur écrite tant qu'un seul nœud est perdu) ;
- historique véhicule : LOCAL_ONE en écriture (volume élevé, perte tolérable,
  la réparation anti-entropie et le hinted handoff resynchronisent).
"""
from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from typing import Any

from voltaire.config import Settings

FLEET_FIELDS = (
    "total", "available", "critical", "disabled", "reserved", "stale",
    "avg_battery_pct", "avg_range_km",
    "temperature_c", "precipitation_mm", "wind_kmh", "humidity_pct",
    "departed", "arrived", "parking_free",
)

# Colonnes ajoutées après la première version : ALTER idempotent (Cassandra n'a pas
# d'ADD IF NOT EXISTS ; l'erreur « already exists » est ignorée)
FLEET_ADDED_COLUMNS = (("departed", "int"), ("arrived", "int"), ("parking_free", "int"))


def keyspace_cql(keyspace: str, datacenter: str, rf: int) -> str:
    return (
        f"CREATE KEYSPACE IF NOT EXISTS {keyspace} WITH replication = "
        f"{{'class': 'NetworkTopologyStrategy', '{datacenter}': {rf}}}"
    )


TABLES_CQL = (
    """
    CREATE TABLE IF NOT EXISTS fleet_snapshots_by_day (
        day date, captured_at timestamp, run_id bigint,
        total int, available int, critical int, disabled int, reserved int, stale int,
        avg_battery_pct float, avg_range_km float,
        temperature_c float, precipitation_mm float, wind_kmh float, humidity_pct float,
        PRIMARY KEY ((day), captured_at)
    ) WITH CLUSTERING ORDER BY (captured_at DESC)
    """,
    """
    CREATE TABLE IF NOT EXISTS vehicle_snapshots_by_day (
        vehicle_id text, day date, captured_at timestamp,
        battery_pct float, range_km float, lat double, lon double, status text,
        PRIMARY KEY ((vehicle_id, day), captured_at)
    ) WITH CLUSTERING ORDER BY (captured_at DESC)
    """,
    """
    CREATE TABLE IF NOT EXISTS consistency_lab (
        probe text, attempt int, value text, written_at timestamp, written_with text,
        PRIMARY KEY ((probe), attempt)
    )
    """,
)


def days_between(since: datetime, until: datetime) -> list[date]:
    """Partitions journalières (UTC) couvrant l'intervalle, de la plus récente à la plus ancienne."""
    first, last = since.astimezone(UTC).date(), until.astimezone(UTC).date()
    return [last - timedelta(days=i) for i in range((last - first).days + 1)]


def _row_to_point(row: Any) -> dict[str, Any]:
    """Ligne CQL -> point JSON (float32 Cassandra arrondis, dates ISO UTC)."""
    point = row._asdict()
    for key, value in point.items():
        if isinstance(value, float):
            point[key] = round(value, 2)
    point["captured_at"] = _as_utc(point["captured_at"]).isoformat()
    return point


def _as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


class CassandraHistory:
    """Accès à l'historique. ``session_factory`` est appelée paresseusement."""

    def __init__(self, session_factory: Callable[[], Any], settings: Settings) -> None:
        self._session_factory = session_factory
        self._session: Any = None
        self.settings = settings

    @classmethod
    def from_settings(cls, settings: Settings, *, with_keyspace: bool = True) -> CassandraHistory:
        def factory() -> Any:
            from cassandra.cluster import Cluster
            from cassandra.policies import DCAwareRoundRobinPolicy, TokenAwarePolicy

            cluster = Cluster(
                settings.cassandra_hosts,
                port=settings.cassandra_port,
                load_balancing_policy=TokenAwarePolicy(
                    DCAwareRoundRobinPolicy(local_dc=settings.cassandra_datacenter)
                ),
                protocol_version=5,
                connect_timeout=10,
            )
            return cluster.connect(settings.cassandra_keyspace if with_keyspace else None)

        return cls(factory, settings)

    @property
    def session(self) -> Any:
        if self._session is None:
            self._session = self._session_factory()
        return self._session

    def _statement(self, cql: str, consistency: str) -> Any:
        from cassandra import ConsistencyLevel

        prepared = self.session.prepare(cql)
        prepared.consistency_level = getattr(ConsistencyLevel, consistency)
        return prepared

    def init_schema(self) -> None:
        s = self.settings
        self.session.execute(
            keyspace_cql(s.cassandra_keyspace, s.cassandra_datacenter, s.cassandra_replication_factor)
        )
        self.session.set_keyspace(s.cassandra_keyspace)
        for cql in TABLES_CQL:
            self.session.execute(cql)
        for column, cql_type in FLEET_ADDED_COLUMNS:
            try:
                self.session.execute(f"ALTER TABLE fleet_snapshots_by_day ADD {column} {cql_type}")
            except Exception as exc:  # noqa: BLE001 - colonne déjà présente
                if "exist" not in str(exc).lower() and "conflict" not in str(exc).lower():
                    raise

    def write_fleet_snapshot(self, captured_at: datetime, run_id: int, values: dict) -> None:
        columns = ", ".join(FLEET_FIELDS)
        marks = ", ".join("?" for _ in FLEET_FIELDS)
        stmt = self._statement(
            f"INSERT INTO fleet_snapshots_by_day (day, captured_at, run_id, {columns}) "  # noqa: S608
            f"VALUES (?, ?, ?, {marks})",
            "LOCAL_QUORUM",
        )
        captured_at = _as_utc(captured_at)
        self.session.execute(
            stmt, (captured_at.date(), captured_at, run_id, *(values.get(f) for f in FLEET_FIELDS))
        )

    def write_vehicle_snapshots(self, captured_at: datetime, vehicles: list[dict]) -> int:
        from cassandra.concurrent import execute_concurrent_with_args

        ttl = self.settings.cassandra_vehicle_ttl_days * 86400
        stmt = self._statement(
            "INSERT INTO vehicle_snapshots_by_day "  # noqa: S608 - seul ttl (entier) est interpolé
            "(vehicle_id, day, captured_at, battery_pct, range_km, lat, lon, status) "
            f"VALUES (?, ?, ?, ?, ?, ?, ?, ?) USING TTL {ttl}",
            "LOCAL_ONE",
        )
        captured_at = _as_utc(captured_at)
        args = [
            (v["vehicle_id"], captured_at.date(), captured_at, v["battery_pct"], v["range_km"],
             v["lat"], v["lon"], v["status"])
            for v in vehicles
        ]
        results = execute_concurrent_with_args(
            self.session, stmt, args, concurrency=64, raise_on_first_error=False
        )
        return sum(1 for ok, _ in results if ok)

    def fleet_timeseries(self, since: datetime, until: datetime | None = None) -> list[dict]:
        until = until or datetime.now(UTC)
        stmt = self._statement(
            f"SELECT captured_at, {', '.join(FLEET_FIELDS)} FROM fleet_snapshots_by_day "  # noqa: S608
            "WHERE day = ? AND captured_at >= ? AND captured_at <= ?",
            "LOCAL_QUORUM",
        )
        points: list[dict] = []
        for day in days_between(since, until):
            points.extend(_row_to_point(row) for row in
                          self.session.execute(stmt, (day, _as_utc(since), _as_utc(until))))
        points.sort(key=lambda p: p["captured_at"])
        return points

    def vehicle_history(self, vehicle_id: str, hours: int = 24) -> list[dict]:
        until = datetime.now(UTC)
        since = until - timedelta(hours=hours)
        stmt = self._statement(
            "SELECT captured_at, battery_pct, range_km, status FROM vehicle_snapshots_by_day "
            "WHERE vehicle_id = ? AND day = ? AND captured_at >= ?",
            "LOCAL_ONE",
        )
        points = []
        for day in days_between(since, until):
            points.extend(_row_to_point(row) for row in
                          self.session.execute(stmt, (vehicle_id, day, since)))
        points.sort(key=lambda p: p["captured_at"])
        return points

    def node_states(self) -> list[dict[str, Any]]:
        """État des nœuds vu par le driver (alimente la métrique Prometheus)."""
        hosts = self.session.cluster.metadata.all_hosts()
        return [
            {"address": str(h.address), "datacenter": h.datacenter, "rack": h.rack,
             "up": bool(h.is_up)}
            for h in hosts
        ]

    def ping(self) -> bool:
        try:
            self.session.execute("SELECT release_version FROM system.local")
            return True
        except Exception:  # noqa: BLE001 - le health check ne doit jamais lever
            return False
