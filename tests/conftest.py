from __future__ import annotations

from datetime import UTC, datetime

import pytest

NOW = datetime(2026, 12, 4, 10, 0, tzinfo=UTC)
NOW_TS = int(NOW.timestamp())


def bike(bike_id="b1", fuel=0.5, range_m=40000, lat=48.86, lon=2.35, disabled=False,
         reserved=False, reported=NOW_TS - 60, vtype="dott_bicycle", **extra):
    payload = {
        "bike_id": bike_id, "current_fuel_percent": fuel, "current_range_meters": range_m,
        "lat": lat, "lon": lon, "is_disabled": disabled, "is_reserved": reserved,
        "last_reported": reported, "vehicle_type_id": vtype,
    }
    payload.update(extra)
    return payload


VEHICLE_TYPES = {"dott_bicycle": {"vehicle_type_id": "dott_bicycle", "form_factor": "bicycle",
                                  "propulsion_type": "electric_assist",
                                  "max_range_meters": 100000}}


def vehicle(vehicle_id="v1", battery=50.0, range_km=40.0, available=True, disabled=False,
            reserved=False, level=None, zone="22:40", stale=False, vtype="dott_bicycle"):
    from voltaire.etl.rules import battery_level, vehicle_status

    return {
        "vehicle_id": vehicle_id, "vehicle_type": vtype, "form_factor": "bicycle",
        "lat": 48.86, "lon": 2.35, "battery_pct": battery, "range_km": range_km,
        "is_disabled": disabled, "is_reserved": reserved, "is_available": available,
        "is_stale": stale, "status": vehicle_status(disabled, reserved),
        "battery_level": level or battery_level(battery), "zone_id": zone,
        "last_reported": NOW,
    }


class FakeStore:
    def __init__(self, vehicles=None, run=None, up=True, fail=False, previous_ids=None,
                 references=None, parking=None):
        self.vehicles = vehicles if vehicles is not None else []
        self.run = run
        self.up = up
        self.fail = fail
        self.last_filters = None
        self.calls = []
        self.previous_ids = previous_ids or set()
        self.references = references if references is not None else {}
        self.parking = parking if parking is not None else {}

    def _check(self):
        if self.fail:
            raise ConnectionError("pg down")

    def ping(self):
        return self.up

    def fetch_vehicles(self, filters):
        self._check()
        self.last_filters = filters
        return list(self.vehicles)

    def fetch_vehicle(self, vehicle_id):
        self._check()
        return next((v for v in self.vehicles if v["vehicle_id"] == vehicle_id), None)

    def vehicle_types(self):
        self._check()
        return [{"vehicle_type": "dott_bicycle", "vehicles": len(self.vehicles)}]

    def latest_run(self):
        self._check()
        return self.run

    def recent_runs(self, limit=20):
        self._check()
        return [self.run][:limit] if self.run else []

    # --- utilisé par le pipeline ---
    def start_run(self):
        self.calls.append(("start_run",))
        return 7

    def finish_run(self, run_id, **kwargs):
        self.calls.append(("finish_run", run_id, kwargs))

    def upsert_vehicle_types(self, types):
        self.calls.append(("upsert_vehicle_types", types))

    def replace_current_vehicles(self, run_id, vehicles):
        self.calls.append(("replace_current_vehicles", run_id, list(vehicles)))
        return len(vehicles)

    def current_vehicle_ids(self):
        return set(self.previous_ids)

    def replace_parking_spots(self, run_id, spots):
        self.calls.append(("replace_parking_spots", run_id, list(spots)))
        return len(spots)

    def save_reference(self, key, payload):
        self.calls.append(("save_reference", key))
        self.references[key] = payload

    def reference(self, key):
        self._check()
        return self.references.get(key)

    def parking_by_zone(self):
        self._check()
        return self.parking

    def parking_spots_in_bbox(self, south, west, north, east, limit=3000):
        self._check()
        return [{"spot_id": "s1", "lat": 48.86, "lon": 2.35, "capacity": 3, "occupied": 1,
                 "parked": 1, "zone_id": "22:40"}][:limit]


class FakeHistory:
    def __init__(self, up=True, fail=False, nodes=None, lost=0):
        self.up = up
        self.fail = fail
        self.lost = lost
        self.nodes = nodes if nodes is not None else [
            {"address": "10.0.0.1", "datacenter": "dc1", "rack": "r1", "up": True}]
        self.writes = []

    def ping(self):
        return self.up

    def _check(self):
        if self.fail:
            raise ConnectionError("cassandra down")

    def fleet_timeseries(self, since, until=None):
        self._check()
        return [{"captured_at": NOW.isoformat(), "total": 3, "critical": 1}]

    def vehicle_history(self, vehicle_id, hours=24):
        self._check()
        return [{"captured_at": NOW.isoformat(), "battery_pct": 42.0}]

    def node_states(self):
        self._check()
        return self.nodes

    def write_fleet_snapshot(self, captured_at, run_id, values):
        self._check()
        self.writes.append(("fleet", run_id, values))

    def write_vehicle_snapshots(self, captured_at, vehicles):
        self._check()
        self.writes.append(("vehicles", len(vehicles)))
        return len(vehicles) - self.lost


@pytest.fixture
def fake_store():
    return FakeStore()


@pytest.fixture
def fake_history():
    return FakeHistory()


def station(spot_id="s1", lat=48.86, lon=2.35, capacity=3):
    return {"spot_id": spot_id, "lat": lat, "lon": lon, "capacity": capacity,
            "is_returning": True, "is_renting": True}
