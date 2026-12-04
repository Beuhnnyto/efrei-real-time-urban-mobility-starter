from datetime import UTC, date, datetime
from decimal import Decimal
from types import SimpleNamespace

import pytest

from tests.conftest import NOW, vehicle
from voltaire.config import Settings
from voltaire.storage import VehicleFilters
from voltaire.storage.cassandra import CassandraHistory, days_between, keyspace_cql
from voltaire.storage.postgres import PostgresStore, build_vehicle_query

# ---------------------------------------------------------------- PostgreSQL


def test_build_query_without_filters():
    sql, params = build_vehicle_query(VehicleFilters())
    assert "WHERE" not in sql
    assert sql.endswith("ORDER BY battery_pct ASC NULLS LAST")
    assert params == []


def test_build_query_with_all_filters_uses_bound_parameters():
    sql, params = build_vehicle_query(
        VehicleFilters(battery_min=0, battery_max=20, range_min_km=5,
                       availability="available", vehicle_type="x'; DROP TABLE t;--")
    )
    assert "battery_pct >= %s AND battery_pct < %s AND range_km >= %s AND is_available" in sql
    assert "DROP" not in sql
    assert params == [0, 20, 5, "x'; DROP TABLE t;--"]
    sql, _ = build_vehicle_query(VehicleFilters(availability="unavailable"))
    assert "NOT is_available" in sql


class FakeCopy:
    def __init__(self, rows):
        self.rows = rows

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def write_row(self, row):
        self.rows.append(row)


class FakeCursor:
    def __init__(self, conn):
        self.conn = conn

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, sql, params=None):
        self.conn.log.append((sql, params))
        return self

    def executemany(self, sql, rows):
        self.conn.log.append((sql, list(rows)))

    def copy(self, sql):
        self.conn.log.append((sql, None))
        return FakeCopy(self.conn.copied)

    def fetchall(self):
        return self.conn.results.pop(0)

    def fetchone(self):
        result = self.conn.results.pop(0)
        return result[0] if result else None


class FakeConnection:
    def __init__(self, results=None, fail=False):
        self.results = list(results or [])
        self.log = []
        self.copied = []
        self.fail = fail

    def __enter__(self):
        if self.fail:
            raise ConnectionError("refused")
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, sql, params=None):
        self.log.append((sql, params))
        return FakeCursor(self)

    def cursor(self, row_factory=None):
        return FakeCursor(self)


def store_with(conn):
    return PostgresStore(lambda: conn)


def test_init_schema_and_ping():
    conn = FakeConnection()
    store = store_with(conn)
    store.init_schema()
    assert "CREATE TABLE IF NOT EXISTS vehicles_current" in conn.log[0][0]
    assert store.ping() is True
    assert store_with(FakeConnection(fail=True)).ping() is False


def test_run_lifecycle():
    conn = FakeConnection(results=[[(42,)]])
    store = store_with(conn)
    assert store.start_run() == 42
    store.finish_run(42, status="success", quality={"raw_count": 3, "valid_count": 2,
                                                    "rejected_count": 1},
                     weather={"temperature_c": 4.0}, kpis={"total": 2})
    sql, params = conn.log[-1]
    assert "UPDATE ingestion_runs" in sql
    assert params[0] == "success"
    assert params[3:6] == (3, 2, 1)
    assert params[-1] == 42
    store.finish_run(43, status="failed", error="boom")
    assert conn.log[-1][1][7] is None  # weather absent


def test_upsert_vehicle_types():
    conn = FakeConnection()
    store = store_with(conn)
    store.upsert_vehicle_types({})
    assert conn.log == []
    store.upsert_vehicle_types({"a": {"form_factor": "bicycle", "max_range_meters": 100000},
                                "b": {}})
    rows = conn.log[0][1]
    assert rows == [("a", "bicycle", None, 100.0), ("b", None, None, None)]


def test_replace_current_vehicles_uses_copy():
    conn = FakeConnection()
    count = store_with(conn).replace_current_vehicles(9, [vehicle("a"), vehicle("b")])
    assert count == 2
    assert conn.log[0][0] == "DELETE FROM vehicles_current"
    assert conn.log[1][0].startswith("COPY vehicles_current")
    assert conn.copied[0][0] == "a" and conn.copied[0][-1] == 9


def test_fetch_methods_normalize_decimals():
    row = {"vehicle_id": "a", "battery_pct": Decimal("12.5"), "range_km": None}
    conn = FakeConnection(results=[[dict(row)], [dict(row)], [], [{"vehicle_type": "t",
                                                                    "max_range_km": Decimal(100)}]])
    store = store_with(conn)
    items = store.fetch_vehicles(VehicleFilters(battery_max=20))
    assert items[0]["battery_pct"] == 12.5 and isinstance(items[0]["battery_pct"], float)
    assert conn.log[0][1] == [20]
    assert store.fetch_vehicle("a")["battery_pct"] == 12.5
    assert store.fetch_vehicle("missing") is None
    assert store.vehicle_types()[0]["max_range_km"] == 100.0


def test_runs_queries():
    run = {"id": 1, "status": "success"}
    conn = FakeConnection(results=[[run], [run], [run]])
    store = store_with(conn)
    assert store.latest_run() == run
    assert "WHERE status IN" in conn.log[-1][0]
    store.latest_run(successful_only=False)
    assert "WHERE" not in conn.log[-1][0]
    assert store.recent_runs(5) == [run]
    assert conn.log[-1][1] == (5,)


# ---------------------------------------------------------------- Cassandra


def test_keyspace_cql_uses_network_topology_rf3():
    cql = keyspace_cql("voltaire", "dc1", 3)
    assert "NetworkTopologyStrategy" in cql and "'dc1': 3" in cql


def test_days_between_descending_utc():
    days = days_between(datetime(2026, 12, 2, 23, tzinfo=UTC), datetime(2026, 12, 4, 1, tzinfo=UTC))
    assert days == [date(2026, 12, 4), date(2026, 12, 3), date(2026, 12, 2)]


class Row(SimpleNamespace):
    def _asdict(self):
        return dict(self.__dict__)


class FakeCassSession:
    def __init__(self, rows=None, fail=False):
        self.executed = []
        self.prepared = []
        self.rows = rows or []
        self.keyspace = None
        self.fail = fail
        host = SimpleNamespace(address="10.0.0.2", datacenter="dc1", rack="rack1", is_up=False)
        self.cluster = SimpleNamespace(metadata=SimpleNamespace(all_hosts=lambda: [host]))

    def execute(self, stmt, params=None, **kwargs):
        if self.fail:
            raise RuntimeError("NoHostAvailable")
        self.executed.append((stmt, params))
        return list(self.rows)

    def prepare(self, cql):
        statement = SimpleNamespace(cql=cql, consistency_level=None)
        self.prepared.append(statement)
        return statement

    def set_keyspace(self, keyspace):
        self.keyspace = keyspace


def history_with(session, **overrides):
    return CassandraHistory(lambda: session, Settings(**overrides))


def test_cassandra_init_schema():
    session = FakeCassSession()
    history_with(session, cassandra_keyspace="ks", cassandra_datacenter="dc9").init_schema()
    assert "'dc9': 3" in session.executed[0][0]
    assert session.keyspace == "ks"
    assert len(session.executed) == 7  # keyspace + 3 tables + 3 ALTER (colonnes ajoutées)
    assert session.executed[-1][0].startswith("ALTER TABLE fleet_snapshots_by_day ADD parking_free")


def test_write_fleet_snapshot_uses_local_quorum():
    from cassandra import ConsistencyLevel

    session = FakeCassSession()
    history_with(session).write_fleet_snapshot(datetime(2026, 12, 4, 10), 5,
                                               {"total": 10, "temperature_c": 3.5})
    assert session.prepared[0].consistency_level == ConsistencyLevel.LOCAL_QUORUM
    params = session.executed[0][1]
    assert params[0] == date(2026, 12, 4)
    assert params[1].tzinfo is UTC
    assert params[2:4] == (5, 10)


def test_write_vehicle_snapshots_with_ttl(monkeypatch):
    from cassandra import ConsistencyLevel

    captured = {}

    def fake_concurrent(session, stmt, args, **kwargs):
        captured["args"] = args
        return [(True, None), (False, Exception("timeout"))]

    monkeypatch.setattr("cassandra.concurrent.execute_concurrent_with_args", fake_concurrent)
    session = FakeCassSession()
    written = history_with(session, cassandra_vehicle_ttl_days=2).write_vehicle_snapshots(
        NOW, [vehicle("a"), vehicle("b")])
    assert written == 1
    assert "USING TTL 172800" in session.prepared[0].cql
    assert session.prepared[0].consistency_level == ConsistencyLevel.LOCAL_ONE
    assert captured["args"][0][0] == "a"


def test_fleet_timeseries_reads_each_day_partition_sorted():
    session = FakeCassSession(rows=[Row(captured_at=datetime(2026, 12, 4, 9), total=3),
                                    Row(captured_at=datetime(2026, 12, 4, 8), total=2)])
    points = history_with(session).fleet_timeseries(datetime(2026, 12, 3, 12, tzinfo=UTC),
                                                    datetime(2026, 12, 4, 12, tzinfo=UTC))
    assert len(session.executed) == 2  # deux partitions journalières
    assert points[0]["captured_at"] <= points[-1]["captured_at"]
    assert points[0]["captured_at"].endswith("+00:00")


def test_vehicle_history_and_nodes_and_ping():
    session = FakeCassSession(rows=[Row(captured_at=datetime(2026, 12, 4, 9), battery_pct=40.00000123)])
    history = history_with(session)
    points = history.vehicle_history("v1", hours=2)
    assert points and points[0]["battery_pct"] == 40.0
    assert history.node_states() == [{"address": "10.0.0.2", "datacenter": "dc1",
                                      "rack": "rack1", "up": False}]
    assert history.ping() is True
    assert history_with(FakeCassSession(fail=True)).ping() is False


def test_session_factory_is_lazy_and_cached():
    calls = []

    def factory():
        calls.append(1)
        return FakeCassSession()

    history = CassandraHistory(factory, Settings())
    assert calls == []
    assert history.session is history.session
    assert calls == [1]


def test_from_settings_builds_without_connecting():
    history = CassandraHistory.from_settings(Settings(cassandra_hosts=["nowhere.invalid"]))
    assert history._session is None
    with pytest.raises(Exception):  # noqa: B017 - aucun cluster joignable
        CassandraHistory.from_settings(
            Settings(cassandra_hosts=["127.0.0.1"], cassandra_port=1)).session


def test_parking_and_reference_methods():
    conn = FakeConnection(results=[[("a",), ("b",)], [("1:1", 2, 6, 4), ("2:2", 1, None, None)],
                                   [{"spot_id": "s"}], [({"x": 1},)], []])
    store = store_with(conn)
    assert store.current_vehicle_ids() == {"a", "b"}
    assert store.parking_by_zone() == {"1:1": {"spots": 2, "capacity": 6, "free": 4},
                                       "2:2": {"spots": 1, "capacity": 0, "free": 0}}
    assert store.parking_spots_in_bbox(48.8, 2.3, 48.9, 2.4, 10) == [{"spot_id": "s"}]
    assert conn.log[-1][1] == (48.8, 48.9, 2.3, 2.4, 10)
    store.save_reference("geofencing", {"x": 1})
    assert "ON CONFLICT (key)" in conn.log[-1][0]
    assert store.reference("geofencing") == {"x": 1}
    assert store.reference("absent") is None


def test_replace_parking_spots_uses_copy():
    conn = FakeConnection()
    spot = {"spot_id": "s1", "lat": 48.86, "lon": 2.35, "capacity": 3, "occupied": 1, "parked": 1,
            "zone_id": "1:1"}
    assert store_with(conn).replace_parking_spots(4, [spot]) == 1
    assert conn.log[0][0] == "DELETE FROM parking_spots"
    assert conn.copied[0][-1] == 4


def test_cassandra_alter_ignores_existing_columns_but_raises_others():
    class AlterSession(FakeCassSession):
        def __init__(self, message):
            super().__init__()
            self.message = message

        def execute(self, stmt, params=None, **kwargs):
            if isinstance(stmt, str) and stmt.startswith("ALTER"):
                raise RuntimeError(self.message)
            return super().execute(stmt, params)

    history_with(AlterSession("Invalid column name departed because it conflicts")).init_schema()
    with pytest.raises(RuntimeError):
        history_with(AlterSession("boom")).init_schema()
