import pytest
import requests

from voltaire.sources import build_session
from voltaire.sources.gbfs import GbfsClient, GBFSError
from voltaire.sources.weather import WeatherAPIError, WeatherClient

DISCOVERY = "https://gbfs.example/paris/gbfs.json"


class FakeResponse:
    def __init__(self, payload=None, status=200, invalid_json=False):
        self.payload = payload
        self.status = status
        self.invalid_json = invalid_json

    def raise_for_status(self):
        if self.status >= 400:
            raise requests.HTTPError(f"HTTP {self.status}")

    def json(self):
        if self.invalid_json:
            raise ValueError("not json")
        return self.payload


class FakeSession:
    def __init__(self, routes):
        self.routes = routes
        self.calls = []

    def get(self, url, **kwargs):
        self.calls.append((url, kwargs))
        result = self.routes[url]
        if isinstance(result, Exception):
            raise result
        return result


def discovery(feeds, multilingual=True):
    feed_list = [{"name": n, "url": f"https://gbfs.example/{n}.json"} for n in feeds]
    return {"data": {"en": {"feeds": feed_list}} if multilingual else {"feeds": feed_list}}


def test_build_session_sets_retries_and_user_agent():
    session = build_session(retries=2)
    assert "Voltaire" in session.headers["User-Agent"]
    assert session.get_adapter("https://x").max_retries.total == 2


def test_fetch_snapshot_with_vehicle_types():
    session = FakeSession({
        DISCOVERY: FakeResponse(discovery(["free_bike_status", "vehicle_types"])),
        "https://gbfs.example/free_bike_status.json": FakeResponse(
            {"last_updated": 1796373738, "ttl": 120, "data": {"bikes": [{"bike_id": "a"}]}}),
        "https://gbfs.example/vehicle_types.json": FakeResponse(
            {"data": {"vehicle_types": [{"vehicle_type_id": "dott_bicycle",
                                         "form_factor": "bicycle"}, {"bad": 1}]}}),
    })
    snapshot = GbfsClient(DISCOVERY, session=session).fetch_snapshot()
    assert snapshot.vehicles == [{"bike_id": "a"}]
    assert snapshot.ttl == 120
    assert snapshot.last_updated == 1796373738
    assert list(snapshot.vehicle_types) == ["dott_bicycle"]


def test_fetch_snapshot_tolerates_missing_vehicle_types_and_bad_ttl():
    session = FakeSession({
        DISCOVERY: FakeResponse(discovery(["free_bike_status", "vehicle_types"],
                                          multilingual=False)),
        "https://gbfs.example/free_bike_status.json": FakeResponse(
            {"ttl": "soon", "data": {"bikes": []}}),
        "https://gbfs.example/vehicle_types.json": FakeResponse(status=503),
    })
    snapshot = GbfsClient(DISCOVERY, session=session).fetch_snapshot()
    assert snapshot.vehicle_types == {}
    assert snapshot.ttl == 300


@pytest.mark.parametrize(
    ("routes", "message"),
    [
        ({DISCOVERY: requests.ConnectionError("boom")}, "Impossible"),
        ({DISCOVERY: FakeResponse(status=500)}, "Impossible"),
        ({DISCOVERY: FakeResponse(invalid_json=True)}, "non JSON"),
        ({DISCOVERY: FakeResponse(["list"])}, "inattendu"),
        ({DISCOVERY: FakeResponse({"nodata": 1})}, "data"),
        ({DISCOVERY: FakeResponse({"data": {"en": {"feeds": "nope"}}})}, "feeds"),
        ({DISCOVERY: FakeResponse(discovery(["vehicle_types"]))}, "free_bike_status"),
        ({DISCOVERY: FakeResponse(discovery(["free_bike_status"])),
          "https://gbfs.example/free_bike_status.json": FakeResponse({"data": {"bikes": {}}})},
         "data.bikes"),
    ],
)
def test_gbfs_errors(routes, message):
    with pytest.raises(GBFSError, match=message):
        GbfsClient(DISCOVERY, session=FakeSession(routes)).fetch_snapshot()


WEATHER_URL = "https://meteo.example/v1/forecast"


def weather_client(response):
    return WeatherClient(WEATHER_URL, 48.85, 2.35, session=FakeSession({WEATHER_URL: response}))


def test_weather_current_parses_values():
    client = weather_client(FakeResponse({"current": {
        "time": "2026-12-04T09:30", "temperature_2m": 5.4, "relative_humidity_2m": 93,
        "precipitation": "0.2", "wind_speed_10m": True}}))
    weather = client.current()
    assert weather.temperature_c == 5.4
    assert weather.humidity_pct == 93.0
    assert weather.precipitation_mm == 0.2
    assert weather.wind_kmh is None  # un booléen n'est pas une vitesse
    params = client.session.calls[0][1]["params"]
    assert params["current"].startswith("temperature_2m")


def test_weather_missing_numeric_value():
    weather = weather_client(FakeResponse({"current": {"temperature_2m": None}})).current()
    assert weather.temperature_c is None
    assert weather.observed_at is None


@pytest.mark.parametrize(
    "response",
    [requests.Timeout("slow"), FakeResponse(invalid_json=True), FakeResponse({"hourly": {}}),
     FakeResponse(["x"])],
)
def test_weather_errors(response):
    with pytest.raises(WeatherAPIError):
        weather_client(response).current()


def test_fetch_snapshot_reads_optional_feeds():
    base = "https://gbfs.example/"
    session = FakeSession({
        DISCOVERY: FakeResponse(discovery(["free_bike_status", "station_information", "station_status",
                                           "geofencing_zones", "system_pricing_plans"])),
        base + "free_bike_status.json": FakeResponse({"data": {"bikes": []}}),
        base + "station_information.json": FakeResponse({"data": {"stations": [
            {"station_id": "s1", "lat": 48.86, "lon": 2.35, "vehicle_capacity": {"dott_bicycle": 3}},
            {"station_id": "s2", "lat": 48.87, "lon": 2.36, "vehicle_capacity": "?"},
            {"lat": 48.8}, "junk"]}}),
        base + "station_status.json": FakeResponse({"data": {"stations": [
            {"station_id": "s1", "is_returning": False, "is_renting": True}]}}),
        base + "geofencing_zones.json": FakeResponse(
            {"data": {"geofencing_zones": {"type": "FeatureCollection", "features": []}}}),
        base + "system_pricing_plans.json": FakeResponse({"data": {"plans": [{"price": 1}]}}),
    })
    snapshot = GbfsClient(DISCOVERY, session=session).fetch_snapshot()
    assert snapshot.stations == [
        {"spot_id": "s1", "lat": 48.86, "lon": 2.35, "capacity": 3, "is_returning": False,
         "is_renting": True},
        {"spot_id": "s2", "lat": 48.87, "lon": 2.36, "capacity": 0, "is_returning": True,
         "is_renting": True},
    ]
    assert snapshot.geofencing == {"type": "FeatureCollection", "features": []}
    assert snapshot.pricing == [{"price": 1}]


def test_optional_feed_errors_are_tolerated():
    base = "https://gbfs.example/"
    session = FakeSession({
        DISCOVERY: FakeResponse(discovery(["free_bike_status", "geofencing_zones"])),
        base + "free_bike_status.json": FakeResponse({"data": {"bikes": []}}),
        base + "geofencing_zones.json": FakeResponse({"data": {"geofencing_zones": []}}),
    })
    snapshot = GbfsClient(DISCOVERY, session=session).fetch_snapshot()
    assert snapshot.geofencing is None and snapshot.stations == [] and snapshot.pricing == []
