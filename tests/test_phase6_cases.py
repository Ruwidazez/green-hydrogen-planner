"""Reportable TC06, TC07, TC16, TC17, TC19 and TC22 measurements."""
from __future__ import annotations

from pathlib import Path
import sqlite3
from time import perf_counter

import numpy as np
import pandas as pd
import pytest

from database.seed import seed
from src.config import DB_PATH
from src.db import DatabaseManager
from src.domain import Scenario
from src.electrolyzer import Electrolyzer
from src.forecast_model import ForecastModel
from src.simulation_engine import dispatch


@pytest.fixture(scope="module")
def real_training_context(tmp_path_factory):
    """Train in a disposable DB/model directory using the saved real Duqm rows."""
    if not DB_PATH.is_file():
        pytest.fail(f"TC06/TC07/TC19 require the approved real dataset at {DB_PATH}.")

    uri = f"{DB_PATH.resolve().as_uri()}?mode=ro"
    with sqlite3.connect(uri, uri=True) as source:
        weather = source.execute(
            """SELECT record_time,solar_irradiance,wind_speed,temperature,humidity,solar_cf,wind_cf
            FROM WEATHER_DATA
            WHERE location_id=(SELECT location_id FROM LOCATION WHERE name='Duqm' ORDER BY location_id LIMIT 1)
            ORDER BY record_time"""
        ).fetchall()
    if len(weather) != 17_544:
        pytest.fail(f"TC06/TC07/TC19 expected 17,544 real Duqm rows; found {len(weather):,}.")

    root = Path(tmp_path_factory.mktemp("tc-real-training"))
    database = DatabaseManager(root / "phase6.db")
    seed(database)
    with database.connection() as connection:
        connection.executemany(
            """INSERT INTO WEATHER_DATA(location_id,record_time,solar_irradiance,wind_speed,
            temperature,humidity,solar_cf,wind_cf) VALUES (1,?,?,?,?,?,?,?)""",
            weather,
        )
    service = ForecastModel(database, model_dir=root / "models", backup_dir=root / "backups")
    report = service.train(1, 1)
    return {"database": database, "service": service, "report": report, "source_rows": len(weather)}


def test_tc06_train_models_on_real_duqm_data(real_training_context, record_property):
    report = real_training_context["report"]
    metrics = report["metrics"]
    files = list(real_training_context["service"].model_dir.glob("*.joblib"))
    assert len(metrics) == 4
    assert len(files) == 4
    assert np.isfinite(metrics[["mae", "rmse", "r2_score"]].to_numpy()).all()
    summary = report["summary"]
    solar_rf = metrics[(metrics["target"] == "solar_cf") & (metrics["algorithm"] == "Random Forest")].iloc[0]
    wind_rf = metrics[(metrics["target"] == "wind_cf") & (metrics["algorithm"] == "Random Forest")].iloc[0]
    record_property(
        "TC06_actual",
        f"4 models and 4 files saved from {real_training_context['source_rows']:,} real Duqm rows; "
        f"{summary['training_rows']:,} training and {summary['test_rows']:,} test rows. "
        f"Solar RF MAE {solar_rf['mae']:.6f}, RMSE {solar_rf['rmse']:.6f}, R² {solar_rf['r2_score']:.6f}; "
        f"wind RF MAE {wind_rf['mae']:.6f}, RMSE {wind_rf['rmse']:.6f}, R² {wind_rf['r2_score']:.6f}.",
    )


def test_tc07_generate_seven_day_forecast_from_real_models(real_training_context, record_property):
    service = real_training_context["service"]
    forecast_run_id = service.generate(1, 2, 7)
    forecast = service.forecast_report(forecast_run_id)
    assert forecast["run"]["horizon_days"] == 7
    assert len(forecast["data"]) == 168
    record_property(
        "TC07_actual",
        f"7-day forecast run {forecast_run_id} stored {len(forecast['data']):,} hourly rows.",
    )


def test_tc16_hydrogen_calculation(record_property):
    _, used, produced = Electrolyzer.production(
        np.array([0.52]), np.array([0.0]), 100.0, 100.0, 100.0, 10.0, 52.0,
    )
    assert used[0] == pytest.approx(52.0)
    assert produced[0] == pytest.approx(1000.0)
    record_property("TC16_actual", f"{produced[0]:.1f} kg produced from 52.0 MWh at 52 kWh/kg.")


def test_tc17_electrolyzer_minimum_load(record_property):
    available, used, produced = Electrolyzer.production(
        np.array([0.049]), np.array([0.0]), 100.0, 100.0, 50.0, 10.0, 52.0,
    )
    curtailed = available[0] - used[0]
    assert available[0] == pytest.approx(4.9)
    assert used[0] == 0
    assert produced[0] == 0
    assert curtailed == pytest.approx(4.9)
    record_property(
        "TC17_actual",
        f"{produced[0]:.1f} kg produced; {curtailed:.1f} MWh curtailed below the 5.0 MW minimum load.",
    )


def test_tc19_real_model_acceptance_reports_measured_targets(real_training_context, record_property):
    metrics = real_training_context["report"]["metrics"]
    def metric(target: str, algorithm: str) -> dict:
        rows = metrics[(metrics["target"] == target) & (metrics["algorithm"] == algorithm)]
        assert len(rows) == 1
        return rows.iloc[0].to_dict()

    solar_rf, solar_baseline = metric("solar_cf", "Random Forest"), metric("solar_cf", "Linear Regression")
    wind_rf, wind_baseline = metric("wind_cf", "Random Forest"), metric("wind_cf", "Linear Regression")
    measured = [solar_rf["rmse"], solar_baseline["rmse"], solar_rf["r2_score"],
                wind_rf["rmse"], wind_baseline["rmse"]]
    assert np.isfinite(measured).all()

    solar_pass = solar_rf["rmse"] < solar_baseline["rmse"] and solar_rf["r2_score"] >= 0.70
    wind_pass = wind_rf["rmse"] < wind_baseline["rmse"]
    acceptance = "PASS" if solar_pass and wind_pass else "FAIL"
    actual = (
        f"Solar RF RMSE {solar_rf['rmse']:.6f} vs baseline {solar_baseline['rmse']:.6f}, "
        f"R² {solar_rf['r2_score']:.6f} ({'PASS' if solar_pass else 'FAIL'}); "
        f"wind RF RMSE {wind_rf['rmse']:.6f} vs baseline {wind_baseline['rmse']:.6f} "
        f"({'PASS' if wind_pass else 'FAIL'}); overall TC19 {acceptance}."
    )
    record_property("TC19_actual", actual)
    record_property("TC19_status", acceptance)


def test_tc22_one_year_real_data_completes_under_five_seconds(record_property):
    """Measure 2023 Duqm capacity factors read-only; never create a forecast run."""
    if not DB_PATH.is_file():
        pytest.fail(f"TC22 requires the approved real dataset at {DB_PATH}.")
    uri = f"{DB_PATH.resolve().as_uri()}?mode=ro"
    with sqlite3.connect(uri, uri=True) as source:
        frame = pd.read_sql_query(
            """SELECT record_time,solar_cf,wind_cf FROM WEATHER_DATA
            WHERE location_id=(SELECT location_id FROM LOCATION WHERE name='Duqm' ORDER BY location_id LIMIT 1)
            AND record_time >= '2023-01-01' AND record_time < '2024-01-01'
            ORDER BY record_time""",
            source,
        )
    assert len(frame) == 8760
    times = pd.DatetimeIndex(pd.to_datetime(frame["record_time"]))
    scenario = Scenario(
        "TC22 historical-year benchmark", 100.0, 100.0, 50.0, 10.0, 52.0,
        20000.0, 2000.0, 10000.0, 8000.0,
    )
    elapsed = []
    result = None
    for _ in range(10):
        started = perf_counter()
        result = dispatch(
            scenario, times, frame["solar_cf"].to_numpy(), frame["wind_cf"].to_numpy(),
        )
        elapsed.append(perf_counter() - started)
    mean_seconds, max_seconds = float(np.mean(elapsed)), float(np.max(elapsed))
    assert result is not None and len(result["steps"]) == 8760
    assert max_seconds < 5.0
    record_property(
        "TC22_actual",
        f"8,760 real hourly steps; 10 runs mean {mean_seconds:.6f} s, max {max_seconds:.6f} s; "
        f"{result['kpis']['total_h2_kg']:,.3f} kg H2.",
    )
