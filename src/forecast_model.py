"""Elapsed-hour, leakage-safe model training and persisted 1–7 day forecasts."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4
import logging
import threading

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

from src.config import MODEL_DIR, ROOT
from src.electrolyzer import Electrolyzer

_TRAINING_LOCK = threading.Lock()
TARGETS = ("solar_cf", "wind_cf")
ALGORITHMS = ("Random Forest", "Linear Regression")
FEATURES = ("hour", "day_of_year", "month", "hour_sin", "hour_cos",
            "day_of_year_sin", "day_of_year_cos", "lag_168", "lag_336", "roll_mean_168")


class ForecastModel:
    """One feature definition shared by evaluation and full-horizon inference."""

    def __init__(self, database, model_dir: Path | None = None,
                 backup_dir: Path | None = None) -> None:
        self.database = database
        # A custom/test database never writes production model files or backups.
        self.model_dir = Path(model_dir) if model_dir is not None else (
            MODEL_DIR if database.db_path.resolve() == (ROOT / "data/app.db").resolve()
            else database.db_path.parent / "models")
        self.backup_dir = Path(backup_dir) if backup_dir is not None else self.model_dir.parent / "backups"

    @staticmethod
    def features(series: pd.Series, times: pd.DatetimeIndex | None = None) -> pd.DataFrame:
        """Lag by elapsed hour, not row; require all 168 rolling-window hours.

        At t the window is t−335 through t−168 inclusive. No observation later
        than t−168 is consulted, so all features exist at a seven-day origin.
        Missing historical hours remain missing; no interpolation or backfill.
        """
        if series.empty:
            raise ValueError("No hourly capacity factors are available.")
        series = series.copy()
        series.index = pd.DatetimeIndex(series.index)
        if series.index.tz is not None or series.index.has_duplicates:
            raise ValueError("Historical timestamps must be unique NASA LST hours.")
        series = series.sort_index()
        times = pd.DatetimeIndex(times) if times is not None else series.index
        end = max(series.index.max(), times.max())
        grid = series.reindex(pd.date_range(series.index.min(), end, freq="h"))
        frame = pd.DataFrame(index=grid.index)
        frame["hour"] = frame.index.hour
        frame["day_of_year"] = frame.index.day_of_year
        frame["month"] = frame.index.month
        frame["hour_sin"] = np.sin(2 * np.pi * frame["hour"] / 24)
        frame["hour_cos"] = np.cos(2 * np.pi * frame["hour"] / 24)
        frame["day_of_year_sin"] = np.sin(2 * np.pi * frame["day_of_year"] / 365.25)
        frame["day_of_year_cos"] = np.cos(2 * np.pi * frame["day_of_year"] / 365.25)
        frame["lag_168"] = grid.shift(168)
        frame["lag_336"] = grid.shift(336)
        frame["roll_mean_168"] = grid.shift(168).rolling(168, min_periods=168).mean()
        return frame.reindex(times).loc[:, FEATURES]

    def _authorize(self, user_id: int, roles: tuple[str, ...]) -> None:
        rows = self.database.query("SELECT role FROM USER WHERE user_id=?", (user_id,))
        if not rows or rows[0]["role"] not in roles:
            raise ValueError("Access denied")

    def _history(self, location_id: int) -> pd.DataFrame:
        rows = self.database.query(
            "SELECT record_time,solar_cf,wind_cf FROM WEATHER_DATA WHERE location_id=? ORDER BY record_time",
            (location_id,))
        if not rows:
            raise ValueError("Import weather data for this location first.")
        frame = pd.DataFrame([dict(row) for row in rows])
        return frame.set_index(pd.to_datetime(frame.pop("record_time")))

    def train(self, location_id: int, user_id: int) -> dict:
        """Backup, fit four models, then atomically activate both winning models.

        Unique immutable files are written before the DB transaction; all newly
        created files are removed on failure. Prior active rows/files survive.
        """
        self._authorize(user_id, ("admin",))
        if not _TRAINING_LOCK.acquire(blocking=False):
            raise ValueError("Another training run is in progress. Please wait.")
        created: list[Path] = []
        try:
            history = self._history(location_id)
            if len(history) < 30 * 24:
                raise ValueError("At least 30 days (720 hourly records) are required for training.")
            datasets = {}
            for target in TARGETS:
                x = self.features(history[target])
                valid = x.notna().all(axis=1) & history[target].notna()
                x, y = x.loc[valid], history.loc[valid, target]
                split = int(len(x) * .8)
                if split < 2 or len(x) - split < 2:
                    raise ValueError("Not enough complete elapsed-hour lag windows. Import more continuous data.")
                datasets[target] = (x, y, split)
            self.model_dir.mkdir(parents=True, exist_ok=True)
            backup = self.database.backup(self.model_dir, self.backup_dir)
            trained_at = datetime.now(timezone.utc).isoformat()
            rows, diagnostics = [], {}
            summary = {}
            for target, (x, y, split) in datasets.items():
                test_x, test_y = x.iloc[split:], y.iloc[split:]
                summary[target] = dict(training_rows=split, test_rows=len(test_x),
                                       test_start=test_x.index[0].isoformat(), test_end=test_x.index[-1].isoformat(),
                                       source_rows=len(history), feature_rows=len(x),
                                       excluded_rows=len(history) - len(x))
                diag = dict(times=[t.isoformat() for t in test_x.index[:168]],
                            actual=test_y.iloc[:168].tolist(), predictions={}, importance={})
                for algorithm in ALGORITHMS:
                    model = (RandomForestRegressor(n_estimators=200, random_state=42, n_jobs=-1)
                             if algorithm == "Random Forest" else LinearRegression())
                    model.fit(x.iloc[:split], y.iloc[:split])
                    predicted = model.predict(test_x)
                    # Evaluate raw model outputs; clipping is only for forecasts.
                    metrics = dict(target=target, algorithm=algorithm, trained_at=trained_at,
                                   mae=float(mean_absolute_error(test_y, predicted)),
                                   rmse=float(np.sqrt(mean_squared_error(test_y, predicted))),
                                   r2_score=float(r2_score(test_y, predicted)))
                    if not np.isfinite([metrics[k] for k in ("mae", "rmse", "r2_score")]).all():
                        raise ValueError("Model evaluation produced non-finite metrics.")
                    diag["predictions"][algorithm] = predicted[:168].tolist()
                    if algorithm == "Random Forest":
                        diag["importance"] = dict(zip(FEATURES, model.feature_importances_.tolist()))
                    path = self.model_dir / f"{uuid4().hex}_{target}.joblib"
                    created.append(path)
                    joblib.dump(dict(model=model, features=FEATURES, diagnostics=diag,
                                     summary=summary[target], metrics=metrics), path, compress=3)
                    rows.append(dict(**metrics, model_path=str(path), is_active=0))
                    del model
                diagnostics[target] = diag
            for target in TARGETS:
                candidates = [row for row in rows if row["target"] == target]
                # A tie does not establish RF superiority: select baseline.
                min(candidates, key=lambda r: (r["rmse"], r["algorithm"] != "Linear Regression"))["is_active"] = 1
            with self.database.connection() as connection:
                connection.execute("BEGIN IMMEDIATE")
                connection.execute("UPDATE MODEL_RUN SET is_active=0 WHERE location_id=?", (location_id,))
                for row in rows:
                    connection.execute(
                        """INSERT INTO MODEL_RUN(location_id,user_id,target,algorithm,trained_at,
                        mae,rmse,r2_score,is_active,model_path) VALUES (?,?,?,?,?,?,?,?,?,?)""",
                        (location_id, user_id, row["target"], row["algorithm"], trained_at,
                         row["mae"], row["rmse"], row["r2_score"], row["is_active"], row["model_path"]))
            return dict(metrics=pd.DataFrame([dict(r) for r in self.database.query(
                "SELECT * FROM MODEL_RUN WHERE location_id=? AND trained_at=? ORDER BY model_id",
                (location_id, trained_at))]), summary=summary["solar_cf"], diagnostics=diagnostics,
                        backup_path=str(backup))
        except Exception as exc:
            for path in created:
                path.unlink(missing_ok=True)
            logging.getLogger("hydrogen.model").error("Training failed (%s); prior models retained", type(exc).__name__)
            raise
        finally:
            _TRAINING_LOCK.release()

    def _load(self, path: str) -> dict:
        """Only load trusted locally-generated artifacts, never user uploads."""
        resolved = Path(path).resolve()
        if not resolved.is_relative_to(self.model_dir.resolve()) or not resolved.is_file():
            raise ValueError("A saved model file is missing. Ask the administrator to retrain.")
        return joblib.load(resolved)

    def training_report(self, location_id: int) -> dict | None:
        """Reload persisted metrics and evaluation evidence after navigation."""
        rows = self.database.query(
            """SELECT * FROM MODEL_RUN WHERE location_id=? AND trained_at=(
            SELECT MAX(trained_at) FROM MODEL_RUN WHERE location_id=?) ORDER BY model_id""",
            (location_id, location_id))
        if not rows:
            return None
        diagnostics, summary = {}, {}
        for target in TARGETS:
            matched = [row for row in rows if row["target"] == target]
            diagnostics[target] = dict(times=[], actual=[], predictions={}, importance={})
            for row in matched:
                bundle = self._load(row["model_path"])
                diag = diagnostics[target]
                diag["times"] = bundle["diagnostics"]["times"]
                diag["actual"] = bundle["diagnostics"]["actual"]
                diag["predictions"][row["algorithm"]] = bundle["diagnostics"]["predictions"][row["algorithm"]]
                if row["algorithm"] == "Random Forest":
                    diag["importance"] = bundle["diagnostics"]["importance"]
                summary = bundle["summary"]
        return dict(metrics=pd.DataFrame([dict(r) for r in rows]), summary=summary,
                    diagnostics=diagnostics, backup_path="")

    def generate(self, location_id: int, user_id: int, horizon_days: int) -> int:
        """Predict without recursive future values; store request+hours atomically."""
        self._authorize(user_id, ("admin", "planner"))
        if isinstance(horizon_days, bool) or not isinstance(horizon_days, (int, np.integer)) \
                or not 1 <= horizon_days <= 7:
            raise ValueError("Forecast horizon must be an integer from 1 to 7 days.")
        active = self.database.query(
            "SELECT * FROM MODEL_RUN WHERE location_id=? AND is_active=1", (location_id,))
        models = {row["target"]: row for row in active}
        if any(target not in models for target in TARGETS):
            raise ValueError("The administrator must train both solar and wind models first.")
        history = self._history(location_id)
        times = pd.date_range(history.index.max() + pd.Timedelta(hours=1), periods=24 * horizon_days, freq="h")
        predictions = {}
        for target in TARGETS:
            features = self.features(history[target], times)
            if features.isna().any().any():
                raise ValueError("Historical gaps leave missing forecast lag windows. Import continuous recent data.")
            bundle = self._load(models[target]["model_path"])
            values = bundle["model"].predict(features)
            if not np.isfinite(values).all():
                raise ValueError("The model produced invalid capacity factors. Ask the administrator to retrain.")
            predictions[target] = np.clip(values, 0, 1)
        parameters = {row["param_key"]: row["param_value"] for row in self.database.query(
            "SELECT param_key,param_value FROM SYSTEM_PARAMETER")}
        available, _, hydrogen = Electrolyzer.production(
            predictions["solar_cf"], predictions["wind_cf"], parameters["default_pv_mw"],
            parameters["default_wind_mw"], parameters["default_elz_mw"],
            parameters["elz_min_load_pct"], parameters["sec_kwh_per_kg"])
        with self.database.connection() as connection:
            cursor = connection.execute(
                """INSERT INTO FORECAST_RUN(location_id,user_id,solar_model_id,wind_model_id,
                start_time,horizon_days,created_at) VALUES (?,?,?,?,?,?,?)""",
                (location_id, user_id, models["solar_cf"]["model_id"], models["wind_cf"]["model_id"],
                 times[0].isoformat(), int(horizon_days), datetime.now(timezone.utc).isoformat()))
            run_id = int(cursor.lastrowid)
            connection.executemany(
                """INSERT INTO FORECAST(forecast_run_id,forecast_time,solar_cf,wind_cf,available_mw,h2_kg)
                VALUES (?,?,?,?,?,?)""",
                [(run_id, time.isoformat(), float(solar), float(wind), float(power), float(h2))
                 for time, solar, wind, power, h2 in zip(times, predictions["solar_cf"],
                     predictions["wind_cf"], available, hydrogen)])
        return run_id

    def latest_forecast_id(self, location_id: int) -> int | None:
        rows = self.database.query(
            "SELECT forecast_run_id FROM FORECAST_RUN WHERE location_id=? ORDER BY forecast_run_id DESC LIMIT 1",
            (location_id,))
        return int(rows[0]["forecast_run_id"]) if rows else None

    def forecast_report(self, run_id: int) -> dict:
        rows = self.database.query("SELECT * FROM FORECAST_RUN WHERE forecast_run_id=?", (run_id,))
        if not rows:
            raise ValueError("That forecast run was not found.")
        data = self.database.query("SELECT * FROM FORECAST WHERE forecast_run_id=? ORDER BY forecast_time", (run_id,))
        return dict(run=dict(rows[0]), data=pd.DataFrame([dict(row) for row in data]),
                    pv_mw=self.database.get_parameter("default_pv_mw"),
                    wind_mw=self.database.get_parameter("default_wind_mw"),
                    elz_mw=self.database.get_parameter("default_elz_mw"))
