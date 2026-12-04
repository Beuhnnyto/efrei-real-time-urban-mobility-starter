import math

import pytest

from tests.conftest import vehicle
from voltaire import analytics
from voltaire.etl import rules


@pytest.mark.parametrize(
    ("battery", "expected"),
    [(0, "critical"), (19.9, "critical"), (20, "low"), (39.9, "low"), (40, "ok"), (100, "ok"),
     (None, "unknown"), (math.nan, "unknown")],
)
def test_battery_level_thresholds(battery, expected):
    assert rules.battery_level(battery) == expected


@pytest.mark.parametrize(
    ("disabled", "reserved", "available", "status"),
    [(False, False, True, "available"), (True, False, False, "disabled"),
     (False, True, False, "reserved"), (True, True, False, "disabled")],
)
def test_availability_and_status(disabled, reserved, available, status):
    assert rules.is_available(disabled, reserved) is available
    assert rules.vehicle_status(disabled, reserved) == status


def test_service_area():
    assert rules.in_service_area(48.8566, 2.3522)
    assert not rules.in_service_area(0, 0)
    assert not rules.in_service_area(48.86, 2.9)


def test_zone_round_trip():
    zone = rules.zone_id(48.8566, 2.3522, 0.005)
    lat, lon = rules.zone_center(zone, 0.005)
    assert abs(lat - 48.8566) <= 0.0025
    assert abs(lon - 2.3522) <= 0.0025


def test_compute_kpis():
    fleet = [
        vehicle("a", battery=10, range_km=5),
        vehicle("b", battery=50, range_km=45, available=False, disabled=True),
        vehicle("c", battery=90, range_km=70, available=False, reserved=True, stale=True),
    ]
    kpis = analytics.compute_kpis(fleet)
    assert kpis == {
        "total": 3, "available": 1, "availability_rate": 33.3, "avg_battery_pct": 50.0,
        "critical": 1, "disabled": 1, "reserved": 1, "avg_range_km": 40.0, "stale": 1,
    }


def test_compute_kpis_empty_and_missing_values():
    assert analytics.compute_kpis([])["availability_rate"] == 0.0
    kpis = analytics.compute_kpis([vehicle(battery=None, range_km=None, level="unknown")])
    assert kpis["avg_battery_pct"] is None
    assert kpis["avg_range_km"] is None


def test_battery_distribution_buckets_and_colors():
    dist = analytics.battery_distribution(
        [vehicle(battery=5), vehicle(battery=15), vehicle(battery=100), vehicle(battery=None)]
    )
    assert len(dist) == 10
    assert dist[0] == {"label": "0-10%", "count": 1, "level": "critical"}
    assert dist[1]["count"] == 1
    assert dist[2]["level"] == "low"
    assert dist[4]["level"] == "ok"
    assert dist[9]["count"] == 1  # 100 % retombe dans la dernière tranche


def test_range_distribution_caps_last_bucket():
    dist = analytics.range_distribution([vehicle(range_km=3), vehicle(range_km=95),
                                         vehicle(range_km=None)])
    assert dist[0]["count"] == 1
    assert dist[-1] == {"label": "80+ km", "count": 1}


def test_status_breakdown():
    result = analytics.status_breakdown([vehicle(), vehicle(available=False, reserved=True)])
    assert result == [{"status": "available", "count": 1}, {"status": "reserved", "count": 1},
                      {"status": "disabled", "count": 0}]


def test_recharge_zones_ranking():
    fleet = [
        vehicle("a", battery=5, zone="1:1"), vehicle("b", battery=10, zone="1:1"),
        vehicle("c", battery=30, zone="2:2"), vehicle("d", battery=80, zone="3:3"),
        vehicle("e", battery=8, zone="2:2"),
    ]
    zones = analytics.recharge_zones(fleet, 0.005, limit=5)
    assert [z["zone_id"] for z in zones] == ["1:1", "2:2"]
    assert zones[0]["critical"] == 2
    assert zones[1]["score"] == 1.5
    assert zones[0]["avg_battery_pct"] == 7.5
    assert analytics.recharge_zones(fleet, 0.005, limit=1)[0]["zone_id"] == "1:1"
