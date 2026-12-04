from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from tests.conftest import NOW, FakeHistory, FakeStore, vehicle
from voltaire.api.app import create_app

RUN = {"id": 3, "finished_at": NOW, "status": "success", "valid_count": 3,
       "rejected_count": 1, "kpis": {"critical": 1}}


def fleet():
    return [vehicle("a", battery=12, zone="1:1"), vehicle("b", battery=35),
            vehicle("c", battery=80, available=False, disabled=True)]


@pytest.fixture
def store():
    return FakeStore(vehicles=fleet(), run=RUN)


@pytest.fixture
def history():
    return FakeHistory()


@pytest.fixture
def client(store, history):
    return TestClient(create_app(store, history))


def test_liveness(client):
    assert client.get("/api/health/live").json() == {"status": "alive"}


def test_health_ok(client, monkeypatch):
    monkeypatch.setenv("VOLTAIRE_VERSION", "1.0.0-abc1234")
    body = client.get("/api/health").json()
    assert body["build"] == "1.0.0-abc1234"
    assert body["status"] == "ok"
    assert body["checks"] == {"postgres": True, "cassandra": True}
    assert body["last_ingestion_at"].startswith("2026-12-04")


def test_health_degraded_and_down():
    degraded = TestClient(create_app(FakeStore(run=None), FakeHistory(up=False)))
    response = degraded.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "degraded"
    assert response.json()["last_ingestion_at"] is None
    down = TestClient(create_app(FakeStore(up=False), FakeHistory()))
    response = down.get("/api/health")
    assert response.status_code == 503
    assert response.json()["status"] == "down"


def test_kpis(client):
    kpis = client.get("/api/kpis").json()
    assert kpis["total"] == 3 and kpis["critical"] == 1 and kpis["disabled"] == 1


def test_filters_are_parsed_and_forwarded(client, store):
    client.get("/api/vehicles", params={"battery_max": 20, "availability": "available",
                                        "vehicle_type": "dott_bicycle", "range_min_km": 2})
    f = store.last_filters
    assert (f.battery_max, f.availability, f.vehicle_type, f.range_min_km) == (
        20, "available", "dott_bicycle", 2)


def test_invalid_filters_return_structured_errors(client):
    response = client.get("/api/vehicles", params={"battery_min": 150, "availability": "x"})
    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "invalid_parameters"
    assert {d["field"] for d in error["details"]} == {"battery_min", "availability"}
    response = client.get("/api/kpis", params={"battery_min": 50, "battery_max": 10})
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "bad_request"


def test_vehicles_list_and_limit(client):
    body = client.get("/api/vehicles", params={"limit": 2}).json()
    assert body["count"] == 3 and len(body["items"]) == 2


def test_vehicle_detail_and_404(client):
    assert client.get("/api/vehicles/a").json()["battery_pct"] == 12
    response = client.get("/api/vehicles/zzz")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_overview_and_stats(client):
    overview = client.get("/api/overview", params={"zones_limit": 1}).json()
    assert set(overview) == {"kpis", "battery_distribution", "range_distribution",
                             "status_breakdown", "recharge_zones", "route", "activity", "parking"}
    assert len(overview["recharge_zones"]) == 1
    assert len(client.get("/api/stats/battery").json()) == 10
    assert client.get("/api/stats/range").json()[-1]["label"] == "80+ km"
    assert client.get("/api/stats/status").json()[2] == {"status": "disabled", "count": 1}
    assert client.get("/api/zones/recharge").json()[0]["zone_id"] == "1:1"


def test_reference_and_ingestion(client):
    assert client.get("/api/vehicle-types").json()[0]["vehicles"] == 3
    assert client.get("/api/ingestion/latest").json()["id"] == 3
    assert len(client.get("/api/ingestion/runs", params={"limit": 5}).json()) == 1


def test_ingestion_latest_404_when_never_run():
    client = TestClient(create_app(FakeStore(run=None), FakeHistory()))
    assert client.get("/api/ingestion/latest").status_code == 404


@pytest.mark.parametrize("path", ["/api/kpis", "/api/vehicles", "/api/vehicles/a",
                                  "/api/vehicle-types", "/api/ingestion/latest",
                                  "/api/ingestion/runs", "/api/overview"])
def test_postgres_outage_returns_503(path):
    client = TestClient(create_app(FakeStore(fail=True), FakeHistory()))
    response = client.get(path)
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "postgres_unavailable"


def test_history_endpoints(client):
    body = client.get("/api/timeseries/fleet", params={"period": "6h"}).json()
    assert body["period"] == "6h" and body["points"][0]["total"] == 3
    body = client.get("/api/vehicles/a/history", params={"hours": 3}).json()
    assert body["hours"] == 3 and body["points"][0]["battery_pct"] == 42.0
    assert client.get("/api/timeseries/fleet", params={"period": "2y"}).status_code == 422


def test_cassandra_outage_returns_503():
    client = TestClient(create_app(FakeStore(vehicles=fleet()), FakeHistory(fail=True)))
    for path in ("/api/timeseries/fleet", "/api/vehicles/a/history"):
        response = client.get(path)
        assert response.status_code == 503
        assert response.json()["error"]["code"] == "cassandra_unavailable"


def test_metrics_exposes_http_and_data_gauges(client):
    client.get("/api/kpis")
    client.get("/api/vehicles/zzz")
    text = client.get("/metrics").text
    assert 'voltaire_http_requests_total{method="GET",route="/api/kpis",status="200"} 1.0' in text
    assert 'route="/api/vehicles/{vehicle_id}",status="404"' in text
    assert "voltaire_postgres_up 1.0" in text
    assert 'voltaire_last_ingestion_vehicles{kind="rejected"} 1.0' in text
    assert "voltaire_fleet_critical_vehicles 1.0" in text
    assert 'voltaire_cassandra_node_up{address="10.0.0.1",dc="dc1"} 1.0' in text
    assert "voltaire_last_ingestion_age_seconds" in text


def test_metrics_survive_storage_outages():
    run = dict(RUN, finished_at=NOW - timedelta(minutes=1))
    client = TestClient(create_app(FakeStore(run=run, fail=True, up=False),
                                   FakeHistory(fail=True)))
    text = client.get("/metrics").text
    assert "voltaire_postgres_up 0.0" in text
    assert "voltaire_cassandra_node_up{" not in text


def test_openapi_documents_endpoints(client):
    paths = client.get("/api/openapi.json").json()["paths"]
    assert "/api/overview" in paths and "/api/vehicles/{vehicle_id}/history" in paths


GEOJSON = {"type": "FeatureCollection", "features": [], "bounds": [[48.81, 2.22], [48.92, 2.47]]}


def test_overview_carries_route_activity_and_parking():
    run = dict(RUN, kpis={"critical": 1, "activity": {"departed": 3, "arrived": 4},
                          "parking": {"free": 10, "spots": 4}})
    store = FakeStore(vehicles=fleet(), run=run, parking={"1:1": {"spots": 2, "capacity": 6, "free": 4}})
    body = TestClient(create_app(store, FakeHistory())).get("/api/overview").json()
    assert body["activity"] == {"departed": 3, "arrived": 4}
    assert body["parking"]["free"] == 10
    assert body["recharge_zones"][0]["parking"] == {"spots": 2, "capacity": 6, "free": 4}
    assert body["route"]["stops"][0]["order"] == 1
    assert body["route"]["stops"][0]["name"]


def test_route_endpoint_and_parking_tolerates_missing_spots():
    class NoParking(FakeStore):
        def parking_by_zone(self):
            raise ConnectionError("table absente")

    client = TestClient(create_app(NoParking(vehicles=fleet(), run=RUN), FakeHistory()))
    body = client.get("/api/route", params={"limit": 3}).json()
    assert len(body["stops"]) == 2 and body["stops"][0]["parking"] is None


def test_geofencing_system_and_parking_endpoints():
    store = FakeStore(references={"geofencing": GEOJSON, "pricing": [{"price": 1}]})
    client = TestClient(create_app(store, FakeHistory()))
    assert client.get("/api/geofencing").json()["bounds"] == GEOJSON["bounds"]
    assert client.get("/api/system").json()["pricing"] == [{"price": 1}]
    body = client.get("/api/parking", params={"south": 48.85, "west": 2.3, "north": 48.87,
                                              "east": 2.4}).json()
    assert body["count"] == 1
    bad = client.get("/api/parking", params={"south": 48.9, "west": 2.3, "north": 48.8, "east": 2.4})
    assert bad.status_code == 400
    empty = TestClient(create_app(FakeStore(), FakeHistory()))
    assert empty.get("/api/geofencing").status_code == 404
    assert empty.get("/api/system").json()["pricing"] == []


@pytest.mark.parametrize("path", ["/api/geofencing", "/api/system",
                                  "/api/parking?south=48.8&west=2.3&north=48.9&east=2.4"])
def test_reference_endpoints_503(path):
    client = TestClient(create_app(FakeStore(fail=True), FakeHistory()))
    assert client.get(path).status_code == 503
