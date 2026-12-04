import json
from pathlib import Path

from tests.conftest import NOW, NOW_TS, VEHICLE_TYPES, bike
from voltaire.etl.transform import OUTPUT_COLUMNS, clean_vehicles


def run(raw, **kwargs):
    return clean_vehicles(raw, VEHICLE_TYPES, now=NOW, **kwargs)


def test_nominal_vehicle_is_normalized():
    df, report = run([bike(fuel=0.18, range_m=14500)])
    row = df.iloc[0].to_dict()
    assert list(df.columns) == OUTPUT_COLUMNS
    assert row["battery_pct"] == 18.0
    assert row["range_km"] == 14.5
    assert row["battery_level"] == "critical"
    assert row["is_available"] is True
    assert row["status"] == "available"
    assert row["form_factor"] == "bicycle"
    assert row["is_stale"] is False
    assert report.valid_count == 1
    assert report.rejected_count == 0
    assert report.battery_scale == "fraction"


def test_percent_scale_is_detected_per_batch():
    df, report = run([bike("a", fuel=55), bike("b", fuel=0.5)])
    assert report.battery_scale == "percent"
    assert sorted(df["battery_pct"]) == [0.5, 55.0]


def test_rejections_are_counted_by_reason():
    raw = [
        bike("ok"),
        bike(None),
        bike("   "),
        bike("nocoord", lat=None),
        bike("text", lon="abc"),
        bike("far", lat=45.76, lon=4.83),
        bike("status", disabled="maybe"),
        bike("battery", fuel=1.5, range_m=1000),
        bike("neg", range_m=-5),
        bike("future", reported=NOW_TS + 3600),
        "not a dict",
    ]
    # "battery" à 1.5 force l'échelle "percent" : 1.5 % reste valide. On teste donc
    # le hors bornes dans un lot séparé ci-dessous.
    df, report = run(raw)
    assert set(df["vehicle_id"]) == {"ok", "battery"}
    assert report.rejected == {
        "not_an_object": 1, "missing_id": 2, "invalid_coordinates": 2,
        "outside_service_area": 1, "invalid_status": 1, "negative_range": 1,
        "future_timestamp": 1,
    }
    assert report.raw_count == 11


def test_battery_out_of_range():
    _, report = run([bike("a", fuel=150), bike("b", fuel=-3), bike("c", fuel=80)])
    assert report.rejected == {"battery_out_of_range": 2}


def test_duplicates_keep_most_recent_report():
    df, report = run([bike("dup", fuel=0.9, reported=NOW_TS - 600),
                      bike("dup", fuel=0.1, reported=NOW_TS - 30)])
    assert report.duplicates == 1
    assert df.iloc[0]["battery_pct"] == 10.0


def test_missing_values_and_stale_flag():
    df, _ = run([bike("old", reported=NOW_TS - 5 * 3600, fuel=None, range_m=None,
                      vtype=None)], stale_after_minutes=60)
    row = df.iloc[0].to_dict()
    assert row["is_stale"] is True
    assert row["battery_pct"] is None
    assert row["battery_level"] == "unknown"
    assert row["range_km"] is None
    assert row["vehicle_type"] == "unknown"
    assert row["form_factor"] == "unknown"


def test_missing_timestamp_falls_back_to_capture_time():
    df, _ = run([bike("nots", reported=None)])
    assert df.iloc[0]["last_reported"] == NOW


def test_boolean_coercion_variants():
    df, report = run([bike("s", disabled="TRUE", reserved=0), bike("i", disabled=1,
                                                                  reserved="false"),
                      bike("l", disabled=[1])])
    assert report.rejected == {"invalid_status": 1}
    assert set(df["status"]) == {"disabled"}


def test_missing_columns_and_empty_input():
    df, report = run([{"bike_id": "x"}])
    assert df.empty
    assert report.rejected == {"invalid_coordinates": 1}
    empty, report = clean_vehicles([])
    assert empty.empty and list(empty.columns) == OUTPUT_COLUMNS
    assert report.as_dict()["raw_count"] == 0


def test_starter_sample_file_is_cleaned():
    sample = json.loads(Path("data/sample.json").read_text(encoding="utf-8"))
    df, report = clean_vehicles(sample["vehicles"], now=NOW, stale_after_minutes=10**7)
    assert report.valid_count == len(sample["vehicles"])
    assert df.iloc[0]["battery_level"] == "critical"
