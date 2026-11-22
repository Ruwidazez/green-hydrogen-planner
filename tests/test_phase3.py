"""Phase 3 regressions: no test writes to the main database."""
from datetime import datetime, timezone
import tarfile
import sqlite3
import numpy as np
import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest
from src.config import ROOT
from src.forecast_model import ForecastModel, TARGETS
from src.electrolyzer import Electrolyzer
from src.ui.formatting import friendly_datetime
from src.ui.theme import _register_plotly_template

production = Electrolyzer.production


@pytest.fixture(autouse=True)
def chart_template():
    """Direct page tests bypass app.py, which normally registers the template."""
    _register_plotly_template()


def add_history(database, hours=24 * 35):
    """Deterministic test-only observations; production is trained on NASA data."""
    index = pd.date_range("2023-01-01", periods=hours, freq="h")
    solar = np.maximum(0, np.sin(2 * np.pi * (index.hour - 6) / 24)) * .65
    wind = .4 + .1 * np.sin(np.arange(hours) / 60)
    with database.connection() as connection:
        connection.executemany(
            """INSERT INTO WEATHER_DATA(location_id,record_time,solar_irradiance,
            wind_speed,temperature,humidity,solar_cf,wind_cf) VALUES (?,?,?,?,?,?,?,?)""",
            [(1, t.isoformat(), float(s * 1000), 6., 25., 50., float(s), float(w))
             for t, s, w in zip(index, solar, wind)])


def test_elapsed_hour_features_and_rolling_window():
    idx = pd.date_range("2024-01-01", periods=900, freq="h")
    series = pd.Series(np.arange(900, dtype=float), index=idx)
    x = ForecastModel.features(series)
    assert x.loc[idx[500], "lag_168"] == 332
    assert x.loc[idx[500], "lag_336"] == 164
    assert x.loc[idx[500], "roll_mean_168"] == np.mean(np.arange(165, 333))
    changed = series.copy()
    changed.loc[idx[333]:] = -123
    pd.testing.assert_series_equal(x.loc[idx[500]], ForecastModel.features(changed).loc[idx[500]])
    gap = series.drop(idx[332])
    missing = ForecastModel.features(gap)
    assert pd.isna(missing.loc[idx[500], "lag_168"])
    assert pd.isna(missing.loc[idx[500], "roll_mean_168"])
    assert missing.loc[idx[501], "lag_168"] == 333


def test_forecast_seven_day_features_never_need_future_observations():
    idx = pd.date_range("2024-01-01", periods=900, freq="h")
    s = pd.Series(np.arange(900), index=idx)
    future = pd.date_range(idx[-1] + pd.Timedelta(hours=1), periods=168, freq="h")
    x = ForecastModel.features(s, future)
    assert not x.isna().any().any()
    assert x.iloc[-1]["lag_168"] == 899


def test_tc16_and_tc17_vectorized_production():
    available, used, kg = production(np.array([.52, .049, .05]), np.zeros(3), 100, 100, 50, 10, 52)
    assert kg[0] == pytest.approx(50_000 / 52)
    assert used.tolist() == [50, 0, 5]
    assert production(np.array([.52]), np.zeros(1), 100, 100, 100, 10, 52)[2][0] == 1000
    assert available[1] - used[1] == pytest.approx(4.9)


def test_tc18_invalid_horizons_rejected_without_writes(database, record_property):
    for horizon in (0, 8, True, 2.5, "7"):
        with pytest.raises(ValueError, match="horizon"):
            ForecastModel(database).generate(1, 2, horizon)
    assert not database.query("SELECT * FROM FORECAST_RUN")
    record_property("TC18_actual", "5 invalid horizon inputs rejected; 0 forecasts stored.")


def test_tc06_insufficient_data_and_service_permissions(database):
    add_history(database, 719)
    with pytest.raises(ValueError, match="30 days"):
        ForecastModel(database).train(1, 1)
    with pytest.raises(ValueError, match="Access denied"):
        ForecastModel(database).train(1, 2)
    with pytest.raises(ValueError, match="Access denied"):
        ForecastModel(database).generate(1, 3, 7)
    assert not database.query("SELECT * FROM MODEL_RUN")


def test_tc07_requires_trained_models(database):
    with pytest.raises(ValueError, match="administrator must train"):
        ForecastModel(database).generate(1, 2, 7)


def test_tc06_tc07_training_forecast_pages_and_backup(database, monkeypatch, record_property):
    import src.forecast_model as module
    add_history(database)
    service = ForecastModel(database)
    report = service.train(1, 1)
    assert len(report["metrics"]) == 4
    assert report["summary"]["training_rows"] == int((840 - 336) * .8)
    assert report["summary"]["test_rows"] == 101
    rows = database.query("SELECT * FROM MODEL_RUN")
    for target in TARGETS:
        group = [dict(r) for r in rows if r["target"] == target]
        active = [r for r in group if r["is_active"]]
        assert len(active) == 1
        assert active[0]["rmse"] == min(r["rmse"] for r in group)
    loaded = service.training_report(1)
    assert len(loaded["metrics"]) == 4
    assert len(loaded["diagnostics"]["solar_cf"]["predictions"]) == 2
    with tarfile.open(report["backup_path"]) as archive:
        assert "app.db" in archive.getnames()
    run_id = service.generate(1, 2, 7)
    forecast = service.forecast_report(run_id)
    assert len(forecast["data"]) == 168
    assert forecast["run"]["start_time"] == "2023-02-05T00:00:00"
    assert forecast["data"].solar_cf.between(0, 1).all()
    assert forecast["data"].wind_cf.between(0, 1).all()
    assert service.latest_forecast_id(1) == run_id
    # Saved metrics/charts and forecasts must survive a new page instance.
    original = type(database).__init__
    with monkeypatch.context() as patch:
        patch.setattr(type(database), "__init__", lambda self, db_path=None:
                      original(self, db_path or database.db_path))
        for page in ("training", "forecast", "dashboard"):
            app = AppTest.from_file(ROOT / f"pages/{page}.py", default_timeout=30)
            app.session_state["user_id"] = 1
            app.session_state["last_activity"] = datetime.now(timezone.utc).isoformat()
            app.run()
            assert not app.exception
            assert not app.error
            if page == "training":
                assert any("TC19" in value.value for value in [*app.success, *app.warning])
                assert len(app.dataframe[0].value) == 4
                record_property("TC06_actual", "Model Training page displayed metrics for 4 model rows.")
            if page == "forecast":
                assert len(app.dataframe[0].value) == 168
                record_property("TC07_actual", "Forecast page displayed the stored 168-row, 7-day forecast.")
                app.slider[0].set_value(1).run()
                app.button[0].click().run()
                assert not app.exception and not app.error
                assert len(app.dataframe[0].value) == 24
    files_before = set(service.model_dir.glob("*.joblib"))
    active_before = [r["model_id"] for r in rows if r["is_active"]]
    forecasts_before = len(database.query("SELECT * FROM FORECAST_RUN"))
    hours_before = len(database.query("SELECT * FROM FORECAST"))
    database.execute("""CREATE TRIGGER reject_second_hour BEFORE INSERT ON FORECAST
        WHEN NEW.forecast_time LIKE '%T01:00:00'
        BEGIN SELECT RAISE(ABORT,'controlled test failure'); END""")
    with pytest.raises(sqlite3.IntegrityError):
        service.generate(1, 2, 1)
    assert len(database.query("SELECT * FROM FORECAST_RUN")) == forecasts_before
    assert len(database.query("SELECT * FROM FORECAST")) == hours_before
    database.execute("DROP TRIGGER reject_second_hour")
    def fail(*args, **kwargs):
        raise RuntimeError("controlled failure")
    monkeypatch.setattr(module.LinearRegression, "fit", fail)
    with pytest.raises(RuntimeError):
        service.train(1, 1)
    assert len(database.query("SELECT * FROM MODEL_RUN")) == 4
    assert [r["model_id"] for r in database.query(
        "SELECT model_id FROM MODEL_RUN WHERE is_active=1 ORDER BY model_id")] == active_before
    assert set(service.model_dir.glob("*.joblib")) == files_before
    archives = sorted(service.backup_dir.glob("*.tar.gz"), key=lambda path: path.stat().st_mtime)
    with tarfile.open(archives[-1]) as archive:
        assert len([name for name in archive.getnames() if name.endswith(".joblib")]) == 4


def test_backup_failure_prevents_retraining(database, monkeypatch):
    add_history(database)
    def fail(*args):
        raise OSError("controlled")
    monkeypatch.setattr(database, "backup", fail)
    with pytest.raises(OSError):
        ForecastModel(database).train(1, 1)
    assert not database.query("SELECT * FROM MODEL_RUN")


def test_friendly_dates_are_display_only():
    assert friendly_datetime("2023-01-01T00:00:00") == "01 Jan 2023, 00:00 LST"
    assert friendly_datetime(None) == "—"
    assert friendly_datetime("2026-11-22T07:00:00+00:00") == "22 Nov 2026, 07:00 UTC"


def test_chart_titles_and_importance_headroom(monkeypatch):
    import streamlit as st
    from src.ui.import_page import _charts
    from src.ui.model_pages import _importance_chart
    figures = []
    monkeypatch.setattr(st, "plotly_chart", lambda fig, **kwargs: figures.append(fig))
    data = pd.DataFrame({"record_time": ["2023-01-01T00:00:00", "2023-01-01T01:00:00"],
                         "solar_irradiance": [0, 2], "wind_speed": [6, 7]})
    _charts(data, {"source_start": data.record_time.iloc[0], "source_end": data.record_time.iloc[-1]})
    assert figures[0].layout.yaxis.title.text == "Solar irradiance (W/m²)"
    assert all(fig.layout.yaxis.automargin and fig.layout.margin.l >= 90 for fig in figures)
    _importance_chart({"solar_cf": {"importance": {"lag_168": .8, "hour": .2}}}, "solar_cf")
    assert figures[-1].layout.xaxis.range[1] > .8
    assert figures[-1].data[0].cliponaxis is False


@pytest.mark.parametrize("page", ["training", "forecast"])
def test_model_empty_page_component(database, monkeypatch, page):
    original = type(database).__init__
    monkeypatch.setattr(type(database), "__init__", lambda self, db_path=None:
                        original(self, db_path or database.db_path))
    app = AppTest.from_file(ROOT / f"pages/{page}.py", default_timeout=15)
    app.session_state["user_id"] = 1
    app.session_state["last_activity"] = datetime.now(timezone.utc).isoformat()
    app.run()
    assert not app.exception
