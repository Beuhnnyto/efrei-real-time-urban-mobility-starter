import pytest

from tests.conftest import station, vehicle
from voltaire.etl import geofencing, places, route

# ---------------------------------------------------------------- places


def test_valid_spots_filters_invalid_and_outside():
    spots = places.valid_spots([station("a"), station("far", lat=45.0, lon=4.0),
                                {"spot_id": "x", "lat": None, "lon": 2.3},
                                station("neg", capacity=-2)], 0.005)
    assert [s["spot_id"] for s in spots] == ["a", "neg"]
    assert spots[1]["capacity"] == 0
    assert spots[0]["zone_id"]


def test_assign_vehicles_nearest_within_threshold():
    spots = places.valid_spots([station("near", lat=48.86, lon=2.35),
                                station("other", lat=48.8603, lon=2.35)], 0.005)
    bikes = [dict(vehicle("on"), lat=48.86001, lon=2.35001),
             dict(vehicle("off"), lat=48.87, lon=2.36)]
    assignment = places.assign_vehicles(bikes, spots)
    assert assignment == {"on": "near", "off": None}


def test_occupancy_caps_at_capacity_and_summary():
    spots = places.valid_spots([station("a", capacity=2), station("b", lat=48.87, capacity=3)], 0.005)
    assignment = {"v1": "a", "v2": "a", "v3": "a", "v4": None}
    rows = places.occupancy(spots, assignment)
    assert rows[0] | {} == rows[0] and rows[0]["parked"] == 3 and rows[0]["occupied"] == 2
    assert rows[1]["free"] == 3
    summary = places.summarize(rows, assignment)
    assert summary == {"spots": 2, "capacity": 5, "occupied": 2, "free": 3, "vehicles_on_spot": 3,
                       "vehicles_off_spot": 1, "occupancy_rate": 40.0}
    assert places.summarize([], {})["occupancy_rate"] == 0.0


# ---------------------------------------------------------------- geofencing


def polygon(x0, y0, size):
    return [[[[x0, y0], [x0 + size, y0], [x0 + size, y0 + size], [x0, y0 + size], [x0, y0]]]]


def feature(coords, **rule):
    return {"type": "Feature", "properties": {"rules": [rule]},
            "geometry": {"type": "MultiPolygon", "coordinates": coords}}


def test_simplify_classifies_layers_and_bounds():
    collection = {"features": [
        feature(polygon(2.2, 48.8, 0.3), ride_allowed=False, ride_through_allowed=True),
        feature(polygon(2.30, 48.85, 0.001), ride_allowed=False, ride_through_allowed=False),
        feature(polygon(2.31, 48.85, 0.001), ride_allowed=True, maximum_speed_kph=10),
        feature(polygon(2.32, 48.85, 0.001), ride_allowed=True, maximum_speed_kph=25),
        {"type": "Feature", "geometry": {"type": "Point", "coordinates": [2.3, 48.8]}},
    ]}
    result = geofencing.simplify(collection)
    kinds = [f["properties"] for f in result["features"]]
    assert kinds == [{"kind": "service"}, {"kind": "no_ride"}, {"kind": "slow", "max_kph": 10}]
    assert result["bounds"] == [[48.8, 2.2], [49.1, 2.5]]


def test_simplify_rounds_coordinates_and_handles_empty():
    collection = {"features": [feature([[[[2.1234567, 48.7654321], [2.2, 48.8], [2.1234567, 48.7654321]]]])]}
    coords = geofencing.simplify(collection)["features"][0]["geometry"]["coordinates"]
    assert coords[0][0][0] == [2.12346, 48.76543]
    assert geofencing.simplify(None) == {"type": "FeatureCollection", "features": [], "bounds": None}


# ---------------------------------------------------------------- route


def zone(zone_id, lat, lon, critical=5, low=2, score=None):
    return {"zone_id": zone_id, "lat": lat, "lon": lon, "critical": critical, "low": low,
            "vehicles": critical + low, "score": score or critical + low / 2}


def test_plan_route_starts_from_top_priority_and_avoids_crossing():
    zones = [zone("A", 48.86, 2.30, 9), zone("C", 48.86, 2.40, 8), zone("B", 48.86, 2.35, 7),
             zone("D", 48.86, 2.45, 6)]
    plan = route.plan_route(zones)
    assert [s["zone_id"] for s in plan["stops"]] == ["A", "B", "C", "D"]
    assert plan["stops"][0]["leg_km"] == 0.0
    assert plan["stops"][1]["priority_rank"] == 3
    assert plan["critical"] == 30 and plan["low"] == 8
    assert plan["distance_km"] == pytest.approx(14.2, abs=0.3)
    assert plan["duration_min"] == round(plan["distance_km"] / 15 * 60 + 1.5 * 30)


def test_two_opt_improves_a_crossing_path():
    a, b, c, d = (zone(n, 48.86, lon) for n, lon in (("a", 2.30), ("b", 2.40), ("c", 2.35), ("d", 2.45)))
    assert [z["zone_id"] for z in route.two_opt([a, b, c, d])] == ["a", "c", "b", "d"]


def test_labels_disambiguate_shared_sectors():
    plan = route.plan_route([zone("n", 48.876, 2.3125), zone("s", 48.869, 2.3125),
                             zone("x", 48.8683, 2.3428)])
    names = [s["name"] for s in plan["stops"]]
    assert "8e nord" in names and "8e sud" in names and "2e" in names
    assert route.sector_name(48.8352, 2.2410) == "Boulogne"
    stops = [{"lat": 48.8727, "lon": 2.30}, {"lat": 48.8727, "lon": 2.29}]
    route.label_stops(stops)
    assert [s["name"] for s in stops] == ["8e ouest", "8e ouest 2"]
    stops = [{"lat": 48.8727, "lon": 2.3125}]
    route.label_stops(stops)
    assert stops[0]["name"] == "8e"


def test_plan_route_empty():
    assert route.plan_route([]) == {"stops": [], "distance_km": 0.0, "duration_min": 0,
                                    "critical": 0, "low": 0}
