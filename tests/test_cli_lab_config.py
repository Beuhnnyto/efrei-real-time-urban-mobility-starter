from types import SimpleNamespace

import pytest

from voltaire import cli
from voltaire.config import Settings
from voltaire.lab.consistency import Trial, describe_error, run_matrix, to_markdown

# ---------------------------------------------------------------- config


def test_settings_from_env(monkeypatch):
    monkeypatch.setenv("POSTGRES_HOST", "pg")
    monkeypatch.setenv("POSTGRES_PASSWORD", "s3cret")
    monkeypatch.setenv("CASSANDRA_HOSTS", "c0, c1 ,,c2")
    monkeypatch.setenv("CASSANDRA_RF", "1")
    monkeypatch.setenv("ZONE_CELL_DEG", "0.01")
    settings = Settings.from_env()
    assert "host=pg" in settings.postgres_dsn and "password=s3cret" in settings.postgres_dsn
    assert settings.cassandra_hosts == ["c0", "c1", "c2"]
    assert settings.cassandra_replication_factor == 1
    assert settings.zone_cell_deg == 0.01


def test_settings_dsn_override(monkeypatch):
    monkeypatch.setenv("POSTGRES_DSN", "postgresql://u@h/db")
    assert Settings.from_env().postgres_dsn == "postgresql://u@h/db"


def test_settings_repr_never_leaks_password(monkeypatch):
    monkeypatch.setenv("POSTGRES_PASSWORD", "topsecret")
    # Le DSN contient le mot de passe : il ne doit jamais être journalisé tel quel
    assert "topsecret" in Settings.from_env().postgres_dsn


# ---------------------------------------------------------------- cli


def test_retry_eventually_succeeds_then_raises():
    attempts = []

    def flaky():
        attempts.append(1)
        if len(attempts) < 3:
            raise ConnectionError("not yet")

    sleeps = []
    cli.retry(flaky, "test", attempts=5, delay=2, sleep=sleeps.append)
    assert len(attempts) == 3 and sleeps == [2, 2]
    with pytest.raises(ConnectionError):
        cli.retry(lambda: (_ for _ in ()).throw(ConnectionError("never")), "x", 2, 0,
                  sleep=lambda _: None)


def test_parse_args():
    args = cli.parse_args(["init-db", "--retries", "3", "--skip-cassandra"])
    assert args.command == "init-db" and args.retries == 3 and args.skip_cassandra
    assert cli.parse_args(["collect", "--loop"]).loop is True
    assert cli.parse_args(["lab", "--levels", "ONE"]).levels == "ONE"


def test_cmd_collect_exit_codes(monkeypatch):
    for status, code in (("success", 0), ("partial", 0), ("failed", 1)):
        pipeline = SimpleNamespace(run_once=lambda s=status: {"run_id": 1, "status": s})
        monkeypatch.setattr(cli, "build_pipeline", lambda _settings, p=pipeline: p)
        assert cli.main(["collect"]) == code


def test_cmd_init_db(monkeypatch):
    created = []

    class FakePg:
        def init_schema(self):
            created.append("pg")

    class FakeCass:
        def init_schema(self):
            created.append("cassandra")

    monkeypatch.setattr("voltaire.storage.postgres.PostgresStore.from_dsn",
                        classmethod(lambda cls, dsn: FakePg()))
    monkeypatch.setattr("voltaire.storage.cassandra.CassandraHistory.from_settings",
                        classmethod(lambda cls, s, with_keyspace=True: FakeCass()))
    assert cli.main(["init-db", "--retries", "1"]) == 0
    assert created == ["pg", "cassandra"]
    created.clear()
    assert cli.main(["init-db", "--skip-cassandra"]) == 0
    assert created == ["pg"]


def test_cmd_init_db_cassandra_optional(monkeypatch):
    class FakePg:
        def init_schema(self):
            pass

    class DownCass:
        def init_schema(self):
            raise ConnectionError("NoHostAvailable")

    monkeypatch.setattr("voltaire.storage.postgres.PostgresStore.from_dsn",
                        classmethod(lambda cls, dsn: FakePg()))
    monkeypatch.setattr("voltaire.storage.cassandra.CassandraHistory.from_settings",
                        classmethod(lambda cls, s, with_keyspace=True: DownCass()))
    assert cli.main(["init-db", "--retries", "1", "--cassandra-optional"]) == 0
    with pytest.raises(ConnectionError):
        cli.main(["init-db", "--retries", "1"])


# ---------------------------------------------------------------- lab


class LabCluster:
    """Simule un cluster RF=3 dont ``down`` nœuds sont indisponibles."""

    required = {"ONE": 1, "QUORUM": 2, "ALL": 3}

    def __init__(self, down=0):
        self.down = down
        self.data = {}

    def execute(self, cql, params, level):
        if 3 - self.down < self.required[level]:
            raise RuntimeError(f"Unavailable: {level} requires {self.required[level]}")
        if cql.startswith("INSERT"):
            probe, attempt, value, *_ = params
            self.data[(probe, attempt)] = value
            return []
        value = self.data.get(params)
        return [SimpleNamespace(value=value)] if value else []


def test_matrix_on_healthy_cluster():
    trials = run_matrix(LabCluster().execute, probe="p")
    assert len(trials) == 12  # 3 écritures + 9 lectures
    assert all(t.ok for t in trials)
    assert all(t.fresh for t in trials if t.operation == "read")


def test_matrix_with_one_node_down():
    trials = run_matrix(LabCluster(down=1).execute, probe="p")
    failed = {(t.operation, t.write_level, t.read_level) for t in trials if not t.ok}
    assert ("write", "ALL", None) in failed
    assert all(t.read_level == "ALL" or t.write_level == "ALL" for t in trials if not t.ok)
    stale = [t for t in trials if t.write_level == "ALL" and t.read_level == "ONE"]
    assert stale[0].fresh is False  # écriture ALL refusée => rien à relire


def test_matrix_with_two_nodes_down_only_one_succeeds():
    trials = run_matrix(LabCluster(down=2).execute, probe="p")
    assert {t.write_level for t in trials if t.operation == "write" and t.ok} == {"ONE"}


def test_markdown_report():
    trials = [Trial("write", "ALL", None, False, 3.2, "v", error="Unavailable | x"),
              Trial("read", "ONE", "ONE", True, 1.0, "v", "v")]
    nodes = [{"address": "a", "up": True}, {"address": "b", "up": False}]
    report = to_markdown(trials, "Scénario 2", nodes)
    assert report.startswith("### Scénario 2")
    assert "1/2" in report and "b DOWN" in report
    assert "❌ échec" in report and "Unavailable / x" in report
    assert "| oui |" in report


def test_describe_error_variants():
    from cassandra import ReadTimeout, Unavailable

    unavailable = Unavailable("x", consistency=6, required_replicas=3, alive_replicas=2)
    assert describe_error(unavailable) == "Unavailable (requis 3, vivants 2)"
    timeout = ReadTimeout("x", consistency=6, required_responses=2, received_responses=1)
    assert describe_error(timeout) == "ReadTimeout (requis 2, réponses 1)"
    assert describe_error(RuntimeError("boom")) == "RuntimeError: boom"
    from cassandra.cluster import NoHostAvailable

    wrapped = NoHostAvailable("all failed", {"10.0.0.1:9042": unavailable})
    assert describe_error(wrapped) == "NoHostAvailable ← Unavailable (requis 3, vivants 2)"
