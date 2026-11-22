"""Phase 2 regression tests; every write targets a seeded temporary database."""
from dataclasses import replace
from io import BytesIO
import json
import sqlite3
from urllib.error import URLError

import numpy as np
import pandas as pd
import pytest

from src.config import DEFAULT_PARAMETERS
from src.data_manager import DataManager, MAX_UPLOAD_BYTES, WEATHER_COLUMNS
from src.domain import WeatherRecord
from src.energy_calculator import EnergyCalculator
from src.navigation import PAGE_DEFINITIONS
from src.ui.formatting import display_table, display_value
from scripts.download_nasa import download, annual_url

HEADER = "time,solar_irradiance,wind_speed,temperature,humidity\n"
NASA = (b"-BEGIN HEADER-\nNASA POWER Hourly Data\nThe time standard is LST\n-END HEADER-\n"
        b"YEAR,MO,DY,HR,ALLSKY_SFC_SW_DWN,WS50M,T2M,RH2M\n"
        b"2023,1,1,0,0,6,25,50\n2023,1,1,1,800,6,25,50\n")


def csv_bytes(values, times=None):
    """Generate explicitly synthetic observations for isolated tests only."""
    times = times if times is not None else range(len(values))
    return (HEADER + "".join(
        f"2023-01-01T{hour:02}:00:00,{value},6,25,50\n"
        for hour, value in zip(times, values))).encode()


@pytest.fixture
def manager(database):
    return DataManager(database)


@pytest.fixture
def calculator():
    return EnergyCalculator({key: value for key, (value, _) in DEFAULT_PARAMETERS.items()})


def test_reference_equations_and_wind_boundaries(calculator):
    assert calculator.hub_height_wind([10])[0] == pytest.approx(10 * 2 ** .143)
    assert calculator.cell_temperature([800], [25])[0] == 50
    assert calculator.solar_capacity_factor([800], [25])[0] == pytest.approx(.576)
    assert calculator.wind_capacity_factor([6])[0] == pytest.approx((216 - 27) / (1728 - 27))
    assert calculator.wind_capacity_factor([0, 2.999, 3, 12, 24.999, 25, 30]).tolist() == [0, 0, 0, 1, 1, 0, 0]
    assert calculator.solar_capacity_factor([1400, 1400], [-200, 500]).tolist() == [1, 0]


@pytest.mark.parametrize("bad", [[np.nan], [np.inf], [True], ["6"], [-1]])
def test_equation_invalid_wind(calculator, bad):
    with pytest.raises(ValueError):
        calculator.hub_height_wind(bad)


@pytest.mark.parametrize("updates", [
    {"wind_rated": 3}, {"wind_cut_out": 12}, {"hub_height_m": 0},
    {"pv_performance_ratio": 1.1}, {"pv_noct": 20}, {"pv_temp_coefficient": .004},
    {"wind_shear_exponent": np.inf},
])
def test_parameter_validation(updates):
    parameters = {key: value for key, (value, _) in DEFAULT_PARAMETERS.items()}
    parameters.update(updates)
    with pytest.raises(ValueError):
        EnergyCalculator(parameters)


def test_tc03_preview_commit_and_duplicate_reimport(manager, database, record_property):
    raw = csv_bytes([0, 800])
    preview = manager.preview(raw, "valid.csv", 1)
    assert preview["stats"]["input_rows"] == preview["stats"]["cleaned_rows"] == 2
    assert not database.query("SELECT * FROM WEATHER_DATA")
    assert manager.commit(raw, "valid.csv", 1) == {"inserted": 2, "skipped": 0, "cleaned_rows": 2}
    assert manager.commit(raw, "valid.csv", 1) == {"inserted": 0, "skipped": 2, "cleaned_rows": 2}
    rows = database.query("SELECT * FROM WEATHER_DATA ORDER BY record_time")
    assert rows[1]["solar_cf"] == pytest.approx(.576)
    assert rows[0]["record_time"] == "2023-01-01T00:00:00"
    record_property("TC03_actual", "2 hourly records inserted; reimport skipped both duplicates.")
    # Existing weather is never overwritten by new values for the same hour.
    manager.commit(csv_bytes([100, 100]), "new.csv", 1)
    assert database.query("SELECT solar_irradiance FROM WEATHER_DATA ORDER BY record_time")[0][0] == 0
    site = database.execute("INSERT INTO LOCATION(name,latitude,longitude) VALUES (?,?,?)", ("Other", 20, 58))
    assert manager.commit(raw, "valid.csv", site)["inserted"] == 2


def test_tc14_raw_nasa_header(manager, record_property):
    preview = manager.preview(NASA, "nasa.csv", 1)
    assert preview["data"].solar_irradiance.tolist() == [0, 800]
    assert preview["data"].record_time.tolist() == ["2023-01-01T00:00:00", "2023-01-01T01:00:00"]
    assert manager.commit(NASA, "nasa.csv", 1)["inserted"] == 2
    record_property("TC14_actual", "2 NASA-format hourly records imported; text header was skipped.")


@pytest.mark.parametrize("raw,name,message", [
    (b"time,wind_speed\n2023-01-01T00:00,5", "a.csv", "Missing required"),
    (csv_bytes([0]), "weather.txt", ".csv"),
    (b"x" * (MAX_UPLOAD_BYTES + 1), "a.csv", "20 MB"),
    (csv_bytes(["banana"]), "a.csv", "Invalid number"),
    (csv_bytes([1401]), "a.csv", "solar_irradiance"),
    (csv_bytes(["inf"]), "a.csv", "Non-finite"),
    (csv_bytes([0]).replace(b",6,", b",41,"), "a.csv", "wind_speed"),
    (csv_bytes([0]).replace(b",50\n", b",101\n"), "a.csv", "humidity"),
    (csv_bytes([0]).replace(b"2023-01-01", b"2023-02-30"), "a.csv", "timestamp"),
    (csv_bytes([0]).replace(b"T00:00:00", b"T00:30:00"), "a.csv", "timestamp"),
    (csv_bytes([0]).replace(b"T00:00:00", b"T00:00:00Z"), "a.csv", "timestamp"),
    (csv_bytes([0]) + b"broken,row\n", "a.csv", "Malformed CSV"),
    (b'\x00\x01', "a.csv", "binary"),
    (b'\xff\xfe', "a.csv", "UTF-8"),
    (b"", "a.csv", "at least one"),
])
def test_tc04_invalid_inputs_do_not_write(manager, database, raw, name, message, record_property):
    with pytest.raises(ValueError, match=message):
        manager.commit(raw, name, 1)
    assert not database.query("SELECT * FROM WEATHER_DATA")
    record_property("TC04_actual", "Invalid dataset rejected; 0 weather records stored.")


@pytest.mark.parametrize("gap", [1, 2, 3, 4, 5])
def test_tc05_whole_bounded_gaps(manager, gap, record_property):
    raw = csv_bytes([0] + [""] * gap + [600])
    preview = manager.preview(raw, "gap.csv", 1)
    data, stats = preview["data"], preview["stats"]
    if gap <= 3:
        assert len(data) == gap + 2
        assert data.solar_irradiance.to_numpy() == pytest.approx(np.linspace(0, 600, gap + 2))
        assert stats["filled_cells"] == gap
        assert stats["dropped_hours"] == 0
    else:
        assert data.solar_irradiance.tolist() == [0, 600]
        assert stats["filled_cells"] == 0
        assert stats["dropped_hours"] == gap
    assert np.isfinite(data[WEATHER_COLUMNS + ["solar_cf", "wind_cf"]].to_numpy()).all()
    record_property(
        "TC05_actual",
        f"{stats['filled_cells']} missing values filled and {stats['dropped_hours']} hours dropped for a {gap}-hour gap.",
    )


@pytest.mark.parametrize("times,rows,dropped", [
    ([0, 2], 3, 0), ([0, 4], 5, 0), ([0, 5], 2, 4),
])
def test_elapsed_hour_gaps(manager, times, rows, dropped):
    preview = manager.preview(csv_bytes([0, 500], times), "hours.csv", 1)
    assert len(preview["data"]) == rows
    assert preview["stats"]["missing_hours_added"] == times[-1] - 1
    assert preview["stats"]["dropped_hours"] == dropped


def test_leading_trailing_and_duplicates(manager):
    raw = csv_bytes(["", 100, "", 300, ""], [0, 1, 2, 3, 4])
    raw += b"2023-01-01T01:00:00,900,6,25,50\n"
    preview = manager.preview(raw, "gaps.csv", 1)
    assert preview["data"].solar_irradiance.tolist() == [100, 200, 300]
    assert preview["stats"]["duplicates_removed"] == 1
    assert preview["stats"]["dropped_hours"] == 2
    assert preview["stats"]["input_rows"] == 6
    assert preview["stats"]["missing_percent"]["solar_irradiance"] == 60


def test_tc15_missing_sentinel_confirmation_bound_to_bytes_and_location(manager, database, record_property):
    raw = csv_bytes([0, -999, 200])
    preview = manager.preview(raw, "missing.csv", 1)
    assert preview["requires_confirmation"]
    assert preview["data"].solar_irradiance.tolist() == [0, 100, 200]
    with pytest.raises(ValueError, match="Confirm"):
        manager.commit(raw, "missing.csv", 1)
    with pytest.raises(ValueError, match="Confirm"):
        manager.commit(csv_bytes([1, "", 200]), "missing.csv", 1, preview["key"])
    site = database.execute("INSERT INTO LOCATION(name,latitude,longitude) VALUES (?,?,?)", ("Other", 20, 58))
    with pytest.raises(ValueError, match="Confirm"):
        manager.commit(raw, "missing.csv", site, preview["key"])
    assert not database.query("SELECT * FROM WEATHER_DATA")
    assert manager.commit(raw, "missing.csv", 1, preview["key"])["inserted"] == 3
    record_property("TC15_actual", "Confirmation required; 3 records stored only after matching bytes and location.")


def test_twenty_percent_exactly_does_not_require_consent(manager):
    assert not manager.preview(csv_bytes([0, "", 200, 300, 400]), "a.csv", 1)["requires_confirmation"]


def test_missing_timestamp_counts_toward_confirmation(manager):
    result = manager.preview(csv_bytes([0, 200], [0, 2]), "a.csv", 1)
    assert result["requires_confirmation"]
    assert result["stats"]["missing_percent"]["wind_speed"] == pytest.approx(100 / 3)


def test_uses_current_stored_parameters(manager, database):
    raw = csv_bytes([800])
    first = manager.preview(raw, "a.csv", 1)
    database.execute("UPDATE SYSTEM_PARAMETER SET param_value=? WHERE param_key=?", (.5, "pv_performance_ratio"))
    manager.commit(raw, "a.csv", 1)
    assert database.query("SELECT solar_cf FROM WEATHER_DATA")[0][0] == pytest.approx(first["data"].solar_cf.iloc[0] * .5 / .8)


@pytest.mark.parametrize("bad", [
    {"solar_irradiance": 1500}, {"wind_cf": np.nan}, {"temperature": np.inf},
    {"record_time": "2023-01-01T01:30:00"}, {"record_time": "2023-01-01 01:00:00"},
])
def test_atomic_rollback_on_late_invalid_record(database, bad):
    good = WeatherRecord("2023-01-01T00:00:00", 0, 6, 25, 50, 0, .5)
    invalid = replace(good, **({"record_time": "2023-01-01T01:00:00"} | bad))
    with pytest.raises(ValueError):
        database.insert_weather(1, [good, invalid])
    assert not database.query("SELECT * FROM WEATHER_DATA")


def test_database_failure_rolls_back_not_ignored(manager, database):
    database.execute("""CREATE TRIGGER fail_second BEFORE INSERT ON WEATHER_DATA
                        WHEN NEW.record_time = '2023-01-01T01:00:00'
                        BEGIN SELECT RAISE(ABORT, 'test constraint'); END""")
    with pytest.raises(sqlite3.IntegrityError):
        manager.commit(csv_bytes([0, 800]), "a.csv", 1)
    assert not database.query("SELECT * FROM WEATHER_DATA")


@pytest.mark.parametrize("value", [None, np.nan, pd.NaT, pd.NA, True, False, np.bool_(True), float("inf"), "None", "NaN", "NaT", "True", "False"])
def test_safe_display(value):
    assert display_value(value) == "—"


def test_zero_numbers_and_table_are_not_mutated():
    frame = pd.DataFrame({"a": [0, 1234.5, np.nan], "b": [True, False, None]})
    result = display_table(frame)
    assert result.a.tolist() == ["0.00", "1,234.50", "—"]
    assert result.b.tolist() == ["—", "—", "—"]
    assert np.isnan(frame.a.iloc[2])
    assert display_value(0) == "0"


def test_navigation_groups_exact():
    groups = {}
    for key, _, _, _, group, _ in PAGE_DEFINITIONS:
        groups.setdefault(group, []).append(key)
    assert groups == {
        "Overview": ["dashboard"], "Data & Model": ["import", "training", "forecast"],
        "Planning": ["simulation", "compare", "history", "reports"], "Administration": ["settings"],
    }


def test_downloader_preserves_bytes_requests_once_per_year_and_joins(tmp_path):
    calls = []
    def opener(request, timeout):
        calls.append(request.full_url)
        assert timeout == 90
        return BytesIO(NASA if len(calls) == 1 else NASA.replace(b"2023", b"2024"))
    output = download(output_dir=tmp_path, opener=opener)
    assert len(calls) == 2
    assert all("community=RE" in url and "time-standard=LST" in url and "WS50M" in url for url in calls)
    raw_files = sorted(tmp_path.glob("*raw.csv"))
    assert raw_files[0].read_bytes() == NASA
    assert raw_files[1].read_bytes() == NASA.replace(b"2023", b"2024")
    assert output.read_text().count("YEAR,MO") == 1
    assert "-END HEADER-" not in output.read_text()
    assert len(DataManager.parse(output.read_bytes(), output.name)) == 4
    assert len(json.loads(output.with_suffix(".provenance.json").read_text())["responses"]) == 2


def test_downloader_network_failure_never_substitutes(tmp_path):
    def failed(request, timeout):
        raise URLError("offline")
    with pytest.raises(RuntimeError, match="no replacement"):
        download(output_dir=tmp_path, opener=failed)
    assert not list(tmp_path.glob("*.csv"))


@pytest.mark.parametrize("kwargs", [{"latitude": 91}, {"longitude": float("nan")},
                                    {"start_year": 2024, "end_year": 2023}, {"start_year": 1980}])
def test_download_rejects_invalid_arguments(tmp_path, kwargs):
    with pytest.raises(ValueError):
        download(output_dir=tmp_path, **kwargs)


def test_missing_in_each_required_weather_column(manager):
    raw = csv_bytes([0, 100, 200]).replace(
        b"2023-01-01T01:00:00,100,6,25,50",
        b"2023-01-01T01:00:00,-999,-999,-999,-999")
    preview = manager.preview(raw, "missing.csv", 1)
    assert preview["stats"]["filled_cells"] == 4
    assert all(value == pytest.approx(100 / 3) for value in preview["stats"]["missing_percent"].values())
    assert np.isfinite(preview["data"][WEATHER_COLUMNS].to_numpy()).all()


def test_all_missing_observations_rejected_without_writes(manager, database):
    with pytest.raises(ValueError, match="No complete"):
        manager.commit(csv_bytes(["", ""]), "empty.csv", 1)
    assert not database.query("SELECT * FROM WEATHER_DATA")


def test_bad_nasa_date_duplicate_headers_and_range_in_duplicate_rejected(manager, database):
    cases = [
        NASA.replace(b"2023,1,1,0,", b"2023,2,30,0,"),
        (HEADER.replace("humidity", "wind_speed") + "2023-01-01T00:00:00,0,6,25,50\n").encode(),
        csv_bytes([0, 1401], [0, 0]),
    ]
    for raw in cases:
        with pytest.raises(ValueError):
            manager.commit(raw, "bad.csv", 1)
    assert not database.query("SELECT * FROM WEATHER_DATA")


def test_no_stored_location_means_no_write(manager, database):
    with pytest.raises(ValueError, match="existing stored location"):
        manager.commit(csv_bytes([0]), "a.csv", 9999)
    assert not database.query("SELECT * FROM WEATHER_DATA")


def test_short_and_long_gaps_are_not_partially_filled(manager):
    raw = csv_bytes([0, "", 200, "", "", "", "", 700])
    preview = manager.preview(raw, "mixed.csv", 1)
    assert preview["data"].solar_irradiance.tolist() == [0, 100, 200, 700]
    assert preview["stats"]["filled_cells"] == 1
    assert preview["stats"]["dropped_hours"] == 4


def test_malformed_annual_service_response_is_preserved_without_combined_file(tmp_path):
    raw = b'{"messages":["service unavailable"]}'
    with pytest.raises(RuntimeError, match="Raw response was preserved"):
        download(end_year=2023, output_dir=tmp_path, opener=lambda *args, **kwargs: BytesIO(raw))
    assert next(tmp_path.glob("*raw.csv")).read_bytes() == raw
    assert not list(tmp_path.glob("*combined.csv"))
