from tests.conftest import NOW, VEHICLE_TYPES, FakeHistory, FakeStore, bike
from voltaire.config import Settings
from voltaire.pipeline import Pipeline
from voltaire.sources.gbfs import GBFSError, GbfsSnapshot
from voltaire.sources.weather import Weather, WeatherAPIError


class StubGbfs:
    def __init__(self, snapshot=None, error=None):
        self.snapshot = snapshot
        self.error = error

    def fetch_snapshot(self):
        if self.error:
            raise self.error
        return self.snapshot


class StubWeather:
    def __init__(self, error=None):
        self.error = error

    def current(self):
        if self.error:
            raise self.error
        return Weather("2026-12-04T10:00", 5.0, 90.0, 0.4, 12.0)


def snapshot(bikes=None):
    return GbfsSnapshot(bikes if bikes is not None else [bike("a", fuel=0.1), bike("b")],
                        VEHICLE_TYPES, last_updated=1796373738, ttl=120)


def make(gbfs=None, weather=None, store=None, history=None):
    store = store or FakeStore()
    history = history or FakeHistory()
    pipeline = Pipeline(Settings(), gbfs or StubGbfs(snapshot()), weather or StubWeather(),
                        store, history, clock=lambda: NOW)
    return pipeline, store, history


def finish_kwargs(store):
    return next(c for c in store.calls if c[0] == "finish_run")[2]


def test_successful_run_loads_both_stores():
    pipeline, store, history = make()
    result = pipeline.run_once()
    assert result["status"] == "success"
    assert result["kpis"]["critical"] == 1
    assert result["ttl"] == 120
    replaced = next(c for c in store.calls if c[0] == "replace_current_vehicles")
    assert replaced[1] == 7 and len(replaced[2]) == 2
    fleet = history.writes[0]
    assert fleet[0] == "fleet" and fleet[2]["temperature_c"] == 5.0
    assert "observed_at" not in fleet[2]
    kwargs = finish_kwargs(store)
    assert kwargs["status"] == "success" and kwargs["error"] is None
    assert kwargs["source_last_updated"].year == 2026


def test_gbfs_failure_keeps_current_state():
    pipeline, store, _ = make(gbfs=StubGbfs(error=GBFSError("503")))
    result = pipeline.run_once()
    assert result["status"] == "failed"
    assert not any(c[0] == "replace_current_vehicles" for c in store.calls)
    assert finish_kwargs(store)["error"] == "503"


def test_no_valid_vehicle_is_a_failure():
    pipeline, store, _ = make(gbfs=StubGbfs(snapshot([bike(None)])))
    assert pipeline.run_once()["status"] == "failed"
    assert not any(c[0] == "replace_current_vehicles" for c in store.calls)


def test_weather_and_cassandra_failures_make_partial_run():
    pipeline, store, _ = make(weather=StubWeather(WeatherAPIError("down")),
                              history=FakeHistory(fail=True))
    result = pipeline.run_once()
    assert result["status"] == "partial"
    assert len(result["warnings"]) == 2
    assert any(c[0] == "replace_current_vehicles" for c in store.calls)
    assert finish_kwargs(store)["weather"] is None


def test_lost_vehicle_writes_are_reported():
    pipeline, _, _ = make(history=FakeHistory(lost=1))
    result = pipeline.run_once()
    assert result["status"] == "partial"
    assert "1 écritures" in result["warnings"][0]


def test_loop_honours_feed_ttl_and_survives_errors():
    sleeps = []
    pipeline, _, _ = make()
    pipeline.loop(iterations=2, sleep=sleeps.append)
    assert sleeps == [120]

    class Boom(FakeStore):
        def start_run(self):
            raise RuntimeError("pg down")

    broken, _, _ = make(store=Boom())
    sleeps.clear()
    broken.loop(iterations=2, sleep=sleeps.append)
    assert sleeps == [300]
