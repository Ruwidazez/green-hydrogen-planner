"""Generate reproducible Phase 6B evaluation tables, charts and timings.

Read source records and saved model evidence only. Scenario runs are calculated
with the pure dispatch/recommendation functions; all benchmark writes go to
temporary SQLite databases. The approved data/app.db is never a write target.
"""
from __future__ import annotations

import csv
from contextlib import closing
import hashlib
import json
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path
from time import perf_counter

import joblib
import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from database.seed import seed
from src.config import DB_PATH, ROOT
from src.data_manager import DataManager
from src.db import DatabaseManager
from src.domain import Scenario
from src.forecast_model import ALGORITHMS, FEATURES, ForecastModel, TARGETS
from src.recommendation_engine import RecommendationEngine, WITHIN_THRESHOLDS
from src.simulation_engine import dispatch
from src.ui.simulation_charts import RUN_COLORS
from src.ui.theme import ALGORITHM_COLORS, PRIMARY


RESULTS_DIR = ROOT / "results"
LOCATION_ID = 1
FORECAST_RUN_ID = 1
PERFORMANCE_REPEATS = 10
CHART_DPI = 220
TARGET_LABELS = {"solar_cf": "Solar capacity factor", "wind_cf": "Wind capacity factor"}
TARGET_COLORS = {"solar_cf": "#F59E0B", "wind_cf": "#0EA5E9"}
ACTUAL_COLOR = "#0F172A"
KPI_FIELDS = (
    ("total_h2_kg", "Total hydrogen (kg)", "kg"),
    ("utilization_pct", "Electrolyzer utilization (%)", "%"),
    ("unmet_demand_kg", "Unmet demand (kg)", "kg"),
    ("curtailed_mwh", "Curtailed energy (MWh)", "MWh"),
    ("curtailment_pct", "Curtailment share (%)", "%"),
    ("storage_full_pct", "Storage full (%)", "%"),
)
SCENARIO_INPUT_FIELDS = (
    ("pv_capacity_mw", "PV capacity (MW)"),
    ("wind_capacity_mw", "Wind capacity (MW)"),
    ("electrolyzer_mw", "Electrolyzer capacity (MW)"),
    ("min_load_pct", "Minimum load (%)"),
    ("kwh_per_kg", "SEC (kWh/kg)"),
    ("storage_capacity_kg", "Storage capacity (kg)"),
    ("min_storage_kg", "Minimum storage (kg)"),
    ("initial_storage_kg", "Initial storage (kg)"),
    ("daily_demand_kg", "Daily demand (kg/day)"),
)

EXPECTED_OUTPUTS = (
    "model_metrics.csv", "model_metrics.md",
    "actual_vs_predicted_solar.png", "actual_vs_predicted_wind.png",
    "feature_importance_solar.png", "feature_importance_wind.png",
    "scenario_comparison_7day.csv", "scenario_comparison_7day.md",
    "scenario_comparison_7day.png",
    "scenario_comparison_2024.csv", "scenario_comparison_2024.md",
    "scenario_comparison_2024.png", "performance.csv",
)

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 10,
    "axes.titlesize": 11,
    "axes.labelsize": 10,
    "xtick.labelsize": 9,
    "ytick.labelsize": 9,
    "axes.edgecolor": "#CBD5E1",
    "axes.labelcolor": "#334155",
    "xtick.color": "#475569",
    "ytick.color": "#475569",
    "text.color": "#0F172A",
    "grid.color": "#E2E8F0",
    "grid.linewidth": 0.7,
    "savefig.facecolor": "white",
    "figure.facecolor": "white",
})


def _read_only_connection(database_path: Path) -> sqlite3.Connection:
    """Open SQLite without permitting evaluation code to mutate the source."""
    uri = f"{database_path.resolve().as_uri()}?mode=ro"
    connection = sqlite3.connect(uri, uri=True)
    connection.row_factory = sqlite3.Row
    return connection


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _markdown_table(headers: list[str], rows: list[list[object]]) -> str:
    def cell(value: object) -> str:
        return str(value).replace("|", "\\|").replace("\n", "<br>")

    lines = [
        "| " + " | ".join(cell(value) for value in headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    lines.extend("| " + " | ".join(cell(value) for value in row) + " |" for row in rows)
    return "\n".join(lines)


def _fmt(value: float, places: int = 3) -> str:
    return f"{float(value):,.{places}f}"


def _source_model_report(connection: sqlite3.Connection) -> tuple[pd.DataFrame, dict, dict]:
    """Read the latest saved training batch and its trusted local diagnostics."""
    rows = connection.execute(
        """SELECT * FROM MODEL_RUN
        WHERE location_id=? AND trained_at=(
            SELECT MAX(trained_at) FROM MODEL_RUN WHERE location_id=?
        )
        ORDER BY target,algorithm""",
        (LOCATION_ID, LOCATION_ID),
    ).fetchall()
    if len(rows) != 4:
        raise ValueError(f"Expected four saved models in the latest batch; found {len(rows)}.")
    metrics = pd.DataFrame([dict(row) for row in rows])
    if set(metrics["target"]) != set(TARGETS) or set(metrics["algorithm"]) != set(ALGORITHMS):
        raise ValueError("The latest saved model batch is missing a target or algorithm.")
    active_counts = metrics.groupby("target")["is_active"].sum().to_dict()
    if any(active_counts.get(target) != 1 for target in TARGETS):
        raise ValueError("Each target must have exactly one saved active model.")
    if not np.isfinite(metrics[["mae", "rmse", "r2_score"]].to_numpy(dtype=float)).all():
        raise ValueError("Saved model metrics contain non-finite values.")

    diagnostic_bundles: dict[str, dict] = {}
    model_dir = (ROOT / "models").resolve()
    for row in rows:
        model_path = Path(row["model_path"]).resolve()
        if not model_path.is_relative_to(model_dir) or not model_path.is_file():
            raise ValueError(f"Saved model artifact is missing or outside the approved model folder: {model_path.name}")
        if row["algorithm"] == "Linear Regression":
            diagnostic_bundles[row["target"]] = joblib.load(model_path)

    diagnostics: dict[str, dict] = {}
    summaries: dict[str, dict] = {}
    for target in TARGETS:
        # The later-saved Linear Regression bundle contains both model
        # predictions for the same test week, plus the RF importance vector.
        bundle = diagnostic_bundles[target]
        diag = bundle.get("diagnostics") or {}
        times = pd.DatetimeIndex(pd.to_datetime(diag.get("times", []), errors="raise"))
        actual = np.asarray(diag.get("actual", []), dtype=float)
        predictions = diag.get("predictions") or {}
        if len(times) != 168 or len(actual) != 168 or (times[1:] - times[:-1] != pd.Timedelta(hours=1)).any():
            raise ValueError(f"{target} diagnostics do not contain exactly 168 contiguous test hours.")
        if not np.isfinite(actual).all():
            raise ValueError(f"{target} actual test-week values contain non-finite values.")
        for algorithm in ALGORITHMS:
            values = np.asarray(predictions.get(algorithm, []), dtype=float)
            if len(values) != 168 or not np.isfinite(values).all():
                raise ValueError(f"{target} is missing 168 finite predictions for {algorithm}.")
        importance = diag.get("importance") or {}
        if set(importance) != set(FEATURES):
            raise ValueError(f"{target} Random Forest feature importance does not match the saved features.")
        if not np.isfinite(np.asarray(list(importance.values()), dtype=float)).all():
            raise ValueError(f"{target} feature importances contain non-finite values.")
        diagnostics[target] = {
            "times": times,
            "actual": actual,
            "predictions": {name: np.asarray(predictions[name], dtype=float) for name in ALGORITHMS},
            "importance": {str(key): float(value) for key, value in importance.items()},
        }
        summaries[target] = dict(bundle.get("summary") or {})
    return metrics, diagnostics, summaries


def _save_model_outputs(metrics: pd.DataFrame, diagnostics: dict, summaries: dict) -> None:
    columns = ["model_id", "target", "algorithm", "mae", "rmse", "r2_score", "is_active", "trained_at"]
    output = metrics[columns].copy()
    output["active_model"] = output["is_active"].map(lambda value: "Yes" if bool(value) else "No")
    output = output.rename(columns={
        "model_id": "Model ID", "target": "Target", "algorithm": "Algorithm",
        "mae": "MAE", "rmse": "RMSE", "r2_score": "R²",
        "is_active": "Active flag", "trained_at": "Trained at (UTC)",
        "active_model": "Active model",
    })
    output.to_csv(RESULTS_DIR / "model_metrics.csv", index=False, float_format="%.12g")

    target = "solar_cf"
    first_summary = summaries[target]
    start = diagnostics[target]["times"][0].strftime("%d %b %Y %H:%M")
    end = diagnostics[target]["times"][-1].strftime("%d %b %Y %H:%M")
    metric_rows = []
    for row in metrics.sort_values(["target", "algorithm"]).to_dict("records"):
        metric_rows.append([
            TARGET_LABELS[row["target"]], row["algorithm"],
            _fmt(row["mae"], 6), _fmt(row["rmse"], 6), _fmt(row["r2_score"], 6),
            "Yes" if row["is_active"] else "No",
        ])
    text = [
        "# Saved model evaluation",
        "",
        "Metrics are the actual persisted values from the latest chronological 80/20 training batch. "
        "They are not retrained or rounded in the CSV.",
        "",
        f"- Source observations per target: {first_summary.get('source_rows', 'not recorded'):,}",
        f"- Training rows: {first_summary.get('training_rows', 'not recorded'):,}; "
        f"test rows: {first_summary.get('test_rows', 'not recorded'):,}",
        f"- First held-out test week shown in diagnostic charts: {start}–{end} NASA local solar time (LST), hourly",
        "",
        _markdown_table(
            ["Target", "Algorithm", "MAE (CF)", "RMSE (CF)", "R²", "Active"],
            metric_rows,
        ),
        "",
        "The four PNG charts plot the saved first 168 held-out observations and saved Random Forest "
        "feature importances. Forecast values are shown exactly as saved; they are not clipped or refit.",
    ]
    (RESULTS_DIR / "model_metrics.md").write_text("\n".join(text) + "\n", encoding="utf-8")

    for target in TARGETS:
        diag = diagnostics[target]
        fig, ax = plt.subplots(figsize=(13.5, 5.3))
        ax.plot(diag["times"], diag["actual"], color=ACTUAL_COLOR, linewidth=1.8, label="Actual")
        for algorithm in ALGORITHMS:
            ax.plot(
                diag["times"], diag["predictions"][algorithm],
                color=ALGORITHM_COLORS[algorithm], linewidth=1.45,
                linestyle="--" if algorithm == "Linear Regression" else "-",
                label=f"Predicted · {algorithm}",
            )
        ax.set_title(f"Actual vs predicted · {TARGET_LABELS[target]} · first test week, hourly", loc="left", pad=18)
        ax.set_xlabel("Time (NASA local solar time, LST)")
        ax.set_ylabel(f"{TARGET_LABELS[target]} (fraction)")
        ax.set_ylim(bottom=min(-0.03, float(np.nanmin(diag["actual"])) - .02))
        ax.grid(axis="y", alpha=.8)
        ax.xaxis.set_major_locator(mdates.AutoDateLocator(minticks=5, maxticks=9))
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%d %b\n%H:%M"))
        ax.legend(loc="upper center", bbox_to_anchor=(.5, 1.18), ncol=3, frameon=False)
        fig.tight_layout(rect=(0, 0, 1, .90))
        fig.savefig(RESULTS_DIR / f"actual_vs_predicted_{target.removesuffix('_cf')}.png",
                    dpi=CHART_DPI, bbox_inches="tight")
        plt.close(fig)

        importance = pd.Series(diag["importance"], dtype=float).sort_values(ascending=True)
        fig, ax = plt.subplots(figsize=(10, 6.3))
        ax.barh(importance.index, importance.values, color=PRIMARY, height=.68)
        ax.set_title(f"Random Forest feature importance · {TARGET_LABELS[target]}", loc="left", pad=15)
        ax.set_xlabel("Importance share (fraction of total)")
        ax.set_ylabel("Model feature")
        ax.set_xlim(left=0, right=max(float(importance.max()) * 1.16, .01))
        ax.grid(axis="x", alpha=.8)
        ax.set_axisbelow(True)
        fig.tight_layout()
        fig.savefig(RESULTS_DIR / f"feature_importance_{target.removesuffix('_cf')}.png",
                    dpi=CHART_DPI, bbox_inches="tight")
        plt.close(fig)


def _load_parameters(connection: sqlite3.Connection) -> dict[str, float]:
    rows = connection.execute("SELECT param_key,param_value FROM SYSTEM_PARAMETER").fetchall()
    parameters = {str(row["param_key"]): float(row["param_value"]) for row in rows}
    required = (
        "elz_min_load_pct", "sec_kwh_per_kg", "storage_min_pct", "storage_initial_pct",
        "default_pv_mw", "default_wind_mw", "default_elz_mw", "default_storage_kg",
        "default_daily_demand_kg", "r1_curtailment_pct", "r2_unmet_kg",
        "r3_min_utilization_pct", "r4_storage_full_pct",
    )
    missing = [key for key in required if key not in parameters]
    if missing:
        raise ValueError("Missing current system parameters: " + ", ".join(missing))
    return parameters


def _scenarios(parameters: dict[str, float]) -> list[Scenario]:
    """Construct the four requested scenarios using current min/initial percentages."""
    shared = dict(
        pv_capacity_mw=100.0,
        wind_capacity_mw=100.0,
        electrolyzer_mw=50.0,
        min_load_pct=parameters["elz_min_load_pct"],
        kwh_per_kg=parameters["sec_kwh_per_kg"],
        min_storage_pct=parameters["storage_min_pct"],
        initial_storage_pct=parameters["storage_initial_pct"],
        daily_demand_kg=8000.0,
    )
    return [
        Scenario.from_percentages(
            scenario_name="Base", storage_capacity_kg=20000.0, **shared,
        ),
        Scenario.from_percentages(
            scenario_name="Small electrolyzer", storage_capacity_kg=20000.0,
            **{**shared, "electrolyzer_mw": 25.0},
        ),
        Scenario.from_percentages(
            scenario_name="Large storage", storage_capacity_kg=60000.0, **shared,
        ),
        Scenario.from_percentages(
            scenario_name="Higher demand", storage_capacity_kg=20000.0,
            **{**shared, "daily_demand_kg": 16000.0},
        ),
    ]


def _kpis_for(scenario: Scenario, times, solar_cf, wind_cf, thresholds: dict[str, float]) -> dict:
    result = dispatch(scenario, times, solar_cf, wind_cf)
    recommendations = RecommendationEngine.evaluate(result["kpis"], thresholds)
    return {
        "scenario": scenario,
        "kpis": result["kpis"],
        "recommendations": recommendations,
        "steps": len(result["steps"]),
    }


def _scenario_row(record: dict, *, source: str, forecast_run_id: int | None) -> dict:
    scenario: Scenario = record["scenario"]
    row: dict[str, object] = {
        "scenario": scenario.scenario_name,
        "data_source": source,
        "forecast_run_id": "" if forecast_run_id is None else forecast_run_id,
        "hours": record["steps"],
    }
    for key, _ in SCENARIO_INPUT_FIELDS:
        row[key] = getattr(scenario, key)
    for key, _, _unit in KPI_FIELDS:
        row[key] = record["kpis"][key]
    row["recommendations"] = json.dumps(
        record["recommendations"] or [{
            "category": "Within thresholds", "priority": "none", "message": WITHIN_THRESHOLDS,
        }],
        ensure_ascii=False,
    )
    return row


def _compare_scenarios(
    *,
    connection: sqlite3.Connection,
    scenarios: list[Scenario],
    thresholds: dict[str, float],
) -> tuple[list[dict], list[dict], dict, dict]:
    forecast_run = connection.execute(
        "SELECT * FROM FORECAST_RUN WHERE forecast_run_id=?", (FORECAST_RUN_ID,)
    ).fetchone()
    if forecast_run is None or int(forecast_run["horizon_days"]) != 7:
        raise ValueError("Saved forecast run 1 must exist and have a seven-day horizon.")
    forecast = pd.read_sql_query(
        """SELECT forecast_time,solar_cf,wind_cf FROM FORECAST
        WHERE forecast_run_id=? ORDER BY forecast_time""",
        connection, params=(FORECAST_RUN_ID,),
    )
    if len(forecast) != 168:
        raise ValueError(f"Forecast run 1 must contain 168 hourly records; found {len(forecast)}.")
    forecast_times = pd.DatetimeIndex(pd.to_datetime(forecast["forecast_time"], errors="raise"))
    if (forecast_times[1:] - forecast_times[:-1] != pd.Timedelta(hours=1)).any():
        raise ValueError("Saved forecast run 1 is not a contiguous 168-hour LST period.")
    forecast_results = [
        _kpis_for(
            scenario, forecast_times, forecast["solar_cf"].to_numpy(dtype=float),
            forecast["wind_cf"].to_numpy(dtype=float), thresholds,
        )
        for scenario in scenarios
    ]

    historical = pd.read_sql_query(
        """SELECT record_time,solar_cf,wind_cf FROM WEATHER_DATA
        WHERE location_id=? AND record_time >= '2024-01-01' AND record_time < '2025-01-01'
        ORDER BY record_time""",
        connection, params=(LOCATION_ID,),
    )
    if len(historical) != 8784:
        raise ValueError(f"2024 must contain 8,784 real weather records; found {len(historical):,}.")
    historical_times = pd.DatetimeIndex(pd.to_datetime(historical["record_time"], errors="raise"))
    if (historical_times[1:] - historical_times[:-1] != pd.Timedelta(hours=1)).any():
        raise ValueError("2024 historical weather is not contiguous hourly LST data.")
    year_results = [
        _kpis_for(
            scenario, historical_times, historical["solar_cf"].to_numpy(dtype=float),
            historical["wind_cf"].to_numpy(dtype=float), thresholds,
        )
        for scenario in scenarios
    ]
    forecast_rows = [
        _scenario_row(result, source="Saved forecast run 1", forecast_run_id=FORECAST_RUN_ID)
        for result in forecast_results
    ]
    year_rows = [
        _scenario_row(result, source="WEATHER_DATA · 2024 observed capacity factors", forecast_run_id=None)
        for result in year_results
    ]
    provenance = {
        "forecast_start": forecast_times[0].strftime("%d %b %Y %H:%M"),
        "forecast_end": forecast_times[-1].strftime("%d %b %Y %H:%M"),
        "historical_start": historical_times[0].strftime("%d %b %Y %H:%M"),
        "historical_end": historical_times[-1].strftime("%d %b %Y %H:%M"),
    }
    return forecast_rows, year_rows, {
        "records": forecast_results, "times": forecast_times,
    }, {
        "records": year_results, "times": historical_times,
    } | {"provenance": provenance}


def _scenario_markdown(rows: list[dict], *, title: str, details: list[str]) -> str:
    headers = ["Scenario", "Hours"]
    headers.extend(label for _, label in SCENARIO_INPUT_FIELDS)
    headers.extend(label for _, label, _ in KPI_FIELDS)
    headers.append("Recommendations triggered")
    formatted_rows: list[list[object]] = []
    for row in rows:
        recs = json.loads(str(row["recommendations"]))
        rec_text = "; ".join(
            f"{rec['category']} ({rec['priority']}): {rec['message']}" for rec in recs
        )
        formatted_rows.append([
            row["scenario"], row["hours"],
            *[_fmt(float(row[key]), 2) for key, _ in SCENARIO_INPUT_FIELDS],
            *[_fmt(float(row[key]), 3) for key, _, _ in KPI_FIELDS],
            rec_text,
        ])
    return "\n".join([
        f"# {title}",
        "",
        *[f"- {line}" for line in details],
        "- KPI values are calculated with the current dispatch logic; recommendations use the current "
        "R1–R4 thresholds read at evaluation time.",
        "",
        _markdown_table(headers, formatted_rows),
        "",
        "Storage minimum and initial levels are derived from the current configured percentages. "
        "No evaluation scenarios or runs were saved to the main database.",
    ]) + "\n"


def _comparison_chart(rows: list[dict], *, title: str, subtitle: str, path: Path) -> None:
    scenarios = [str(row["scenario"]) for row in rows]
    panels = [
        ("Hydrogen (kg)", [
            ("total_h2_kg", "Total H₂"),
            ("unmet_demand_kg", "Unmet demand"),
        ]),
        ("Energy (MWh)", [("curtailed_mwh", "Curtailed energy")]),
        ("Share (%)", [
            ("utilization_pct", "Utilization"),
            ("curtailment_pct", "Curtailment"),
            ("storage_full_pct", "Storage full"),
        ]),
    ]
    fig, axes = plt.subplots(1, 3, figsize=(17, 6.2))
    width = .23
    for ax, (unit, metrics) in zip(axes, panels):
        centers = np.arange(len(metrics))
        for scenario_index, row in enumerate(rows):
            values = [float(row[key]) for key, _label in metrics]
            positions = centers + (scenario_index - (len(rows) - 1) / 2) * width
            ax.bar(positions, values, width=width, color=RUN_COLORS[scenario_index],
                   label=scenarios[scenario_index])
        ax.set_xticks(centers, [label for _key, label in metrics], rotation=18, ha="right")
        ax.set_xlabel("Performance indicator")
        ax.set_ylabel(unit)
        ax.grid(axis="y", alpha=.8)
        ax.set_axisbelow(True)
        ax.margins(x=.12, y=.18)
    fig.suptitle(title, x=.05, y=.99, ha="left", fontsize=15, fontweight="bold")
    fig.text(.05, .915, subtitle, ha="left", fontsize=9, color="#475569")
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", bbox_to_anchor=(.60, .865),
               ncol=3, frameon=False)
    fig.tight_layout(rect=(0, 0, 1, .79), w_pad=2.2)
    fig.savefig(path, dpi=CHART_DPI, bbox_inches="tight")
    plt.close(fig)


def _save_scenario_outputs(
    forecast_rows: list[dict],
    year_rows: list[dict],
    forecast_data: dict,
    year_data: dict,
    thresholds: dict[str, float],
) -> None:
    for rows, suffix in ((forecast_rows, "7day"), (year_rows, "2024")):
        pd.DataFrame(rows).to_csv(RESULTS_DIR / f"scenario_comparison_{suffix}.csv",
                                  index=False, float_format="%.12g")

    seven_day_details = [
        "Input: the exact 168 hourly capacity factors stored in forecast run 1 "
        f"({forecast_data['times'][0]} through {forecast_data['times'][-1]} LST).",
        "Scenarios: Base (100 MW PV, 100 MW wind, 50 MW electrolyzer, 20,000 kg storage, "
        "8,000 kg/day demand); Small electrolyzer changes only electrolyzer capacity to 25 MW; "
        "Large storage changes only storage capacity to 60,000 kg; Higher demand changes only "
        "daily demand to 16,000 kg/day.",
        "Hourly steps: 168 per scenario. No new forecast was generated.",
        "Current thresholds: " + ", ".join(
            f"{key}={thresholds[key]:g}" for key in (
                "r1_curtailment_pct", "r2_unmet_kg", "r3_min_utilization_pct", "r4_storage_full_pct",
            )
        ) + ".",
    ]
    year_details = [
        "Input: all 8,784 real 2024 Duqm WEATHER_DATA capacity-factor records; no forecast values.",
        f"Period: {year_data['provenance']['historical_start']} through "
        f"{year_data['provenance']['historical_end']} NASA local solar time (LST).",
        "The same four scenarios as the seven-day comparison are evaluated for 8,784 hourly steps.",
        "Current thresholds: " + ", ".join(
            f"{key}={thresholds[key]:g}" for key in (
                "r1_curtailment_pct", "r2_unmet_kg", "r3_min_utilization_pct", "r4_storage_full_pct",
            )
        ) + ".",
    ]
    (RESULTS_DIR / "scenario_comparison_7day.md").write_text(
        _scenario_markdown(forecast_rows, title="Seven-day scenario comparison", details=seven_day_details),
        encoding="utf-8",
    )
    (RESULTS_DIR / "scenario_comparison_2024.md").write_text(
        _scenario_markdown(year_rows, title="2024 historical scenario comparison", details=year_details),
        encoding="utf-8",
    )
    _comparison_chart(
        forecast_rows,
        title="Seven-day scenario comparison · saved forecast run 1",
        subtitle="168 hourly forecast capacity-factor rows · NASA local solar time (LST)",
        path=RESULTS_DIR / "scenario_comparison_7day.png",
    )
    _comparison_chart(
        year_rows,
        title="2024 historical scenario comparison · observed weather",
        subtitle="8,784 hourly Duqm capacity-factor rows from WEATHER_DATA · LST",
        path=RESULTS_DIR / "scenario_comparison_2024.png",
    )


def regenerate_scenario_outputs() -> None:
    """Regenerate only the two scenario tables and charts from approved saved data."""
    if not DB_PATH.is_file():
        raise FileNotFoundError(f"Approved main database was not found: {DB_PATH}")
    database_before = _file_sha256(DB_PATH)
    with closing(_read_only_connection(DB_PATH)) as connection:
        location = connection.execute(
            "SELECT name FROM LOCATION WHERE location_id=?", (LOCATION_ID,)
        ).fetchone()
        if location is None or location["name"] != "Duqm":
            raise ValueError("Scenario evaluation expects the approved Duqm location at ID 1.")
        parameters = _load_parameters(connection)
        thresholds = {key: parameters[key] for key in (
            "r1_curtailment_pct", "r2_unmet_kg", "r3_min_utilization_pct", "r4_storage_full_pct",
        )}
        scenarios = _scenarios(parameters)
        forecast_rows, year_rows, forecast_data, year_data = _compare_scenarios(
            connection=connection, scenarios=scenarios, thresholds=thresholds,
        )
    _save_scenario_outputs(forecast_rows, year_rows, forecast_data, year_data, thresholds)
    if _file_sha256(DB_PATH) != database_before:
        raise AssertionError("The main database changed while regenerating scenario outputs.")
    print("Regenerated only the six scenario comparison outputs from saved forecast run 1 and real 2024 weather.")


def _readonly_weather(connection: sqlite3.Connection, *, year: int | None = None) -> pd.DataFrame:
    if year is None:
        sql = """SELECT record_time,solar_irradiance,wind_speed,temperature,humidity,solar_cf,wind_cf
                 FROM WEATHER_DATA WHERE location_id=? ORDER BY record_time"""
        params = (LOCATION_ID,)
    else:
        sql = """SELECT record_time,solar_irradiance,wind_speed,temperature,humidity,solar_cf,wind_cf
                 FROM WEATHER_DATA WHERE location_id=? AND record_time>=? AND record_time<?
                 ORDER BY record_time"""
        params = (LOCATION_ID, f"{year}-01-01", f"{year + 1}-01-01")
    return pd.read_sql_query(sql, connection, params=params)


def _benchmark_csv_import(contents: bytes, filename: str) -> tuple[float, int]:
    timings: list[float] = []
    expected_rows = 0
    with tempfile.TemporaryDirectory(prefix="hydrogen-csv-benchmark-") as temp:
        root = Path(temp)
        database = DatabaseManager(root / "import.db")
        seed(database)
        manager = DataManager(database)
        first = manager.preview(contents, filename, LOCATION_ID)
        expected_rows = len(first["data"])
        if expected_rows == 0:
            raise ValueError("The CSV import benchmark source cleaned to zero rows.")
        consent = first["key"] if first["requires_confirmation"] else None
        for _ in range(PERFORMANCE_REPEATS):
            with database.connection() as connection:
                connection.execute("DELETE FROM WEATHER_DATA WHERE location_id=?", (LOCATION_ID,))
            started = perf_counter()
            result = manager.commit(contents, filename, LOCATION_ID, confirmation_key=consent)
            timings.append(perf_counter() - started)
            if result["inserted"] != expected_rows or result["skipped"] != 0:
                raise AssertionError(
                    f"CSV benchmark inserted {result['inserted']} rows, expected {expected_rows}."
                )
    return float(np.mean(timings)), expected_rows


def _create_training_database(root: Path, weather: pd.DataFrame) -> tuple[DatabaseManager, ForecastModel]:
    database = DatabaseManager(root / "training.db")
    seed(database)
    with database.connection() as connection:
        connection.executemany(
            """INSERT INTO WEATHER_DATA(location_id,record_time,solar_irradiance,wind_speed,
            temperature,humidity,solar_cf,wind_cf) VALUES (1,?,?,?,?,?,?,?)""",
            [
                (
                    str(row.record_time), float(row.solar_irradiance), float(row.wind_speed),
                    float(row.temperature), float(row.humidity), float(row.solar_cf), float(row.wind_cf),
                )
                for row in weather.itertuples(index=False)
            ],
        )
    return database, ForecastModel(
        database, model_dir=root / "models", backup_dir=root / "backups",
    )


def _benchmark_model_training(weather: pd.DataFrame, saved_metrics: pd.DataFrame) -> tuple[float, float]:
    timings: list[float] = []
    with tempfile.TemporaryDirectory(prefix="hydrogen-training-benchmark-") as temp:
        root = Path(temp)
        latest_database = None
        latest_model = None
        previous_run_root = None
        for index in range(PERFORMANCE_REPEATS):
            if previous_run_root is not None:
                shutil.rmtree(previous_run_root)
            run_root = root / f"training-{index + 1}"
            run_root.mkdir()
            database, model = _create_training_database(run_root, weather)
            model.model_dir.mkdir(parents=True, exist_ok=True)
            prior_rows = []
            for row in saved_metrics.to_dict("records"):
                source_path = Path(row["model_path"])
                copied_path = model.model_dir / source_path.name
                shutil.copy2(source_path, copied_path)
                prior_rows.append((
                    LOCATION_ID, 1, row["target"], row["algorithm"], row["trained_at"],
                    float(row["mae"]), float(row["rmse"]), float(row["r2_score"]),
                    int(row["is_active"]), str(copied_path),
                ))
            with database.connection() as connection:
                connection.executemany(
                    """INSERT INTO MODEL_RUN(location_id,user_id,target,algorithm,trained_at,
                    mae,rmse,r2_score,is_active,model_path) VALUES (?,?,?,?,?,?,?,?,?,?)""",
                    prior_rows,
                )
            started = perf_counter()
            report = model.train(LOCATION_ID, 1)
            timings.append(perf_counter() - started)
            if len(report["metrics"]) != 4 or not np.isfinite(
                report["metrics"][["mae", "rmse", "r2_score"]].to_numpy(dtype=float)
            ).all():
                raise AssertionError("An isolated training repetition did not produce four finite model rows.")
            latest_database, latest_model = database, model
            previous_run_root = run_root
        training_mean = float(np.mean(timings))
        if latest_database is None or latest_model is None:
            raise AssertionError("No isolated model-training benchmark completed.")
        forecast_mean = _benchmark_forecast(latest_database, latest_model)
        return training_mean, forecast_mean


def _benchmark_forecast(database: DatabaseManager, model: ForecastModel) -> float:
    timings: list[float] = []
    for _ in range(PERFORMANCE_REPEATS):
        started = perf_counter()
        run_id = model.generate(LOCATION_ID, 2, 7)
        timings.append(perf_counter() - started)
        rows = database.query("SELECT COUNT(*) AS n FROM FORECAST WHERE forecast_run_id=?", (run_id,))
        if int(rows[0]["n"]) != 168:
            raise AssertionError(f"Temporary forecast run {run_id} contains {rows[0]['n']} rows, expected 168.")
    return float(np.mean(timings))


def _benchmark_year_simulation(
    scenario: Scenario, times: pd.DatetimeIndex, solar: np.ndarray, wind: np.ndarray,
) -> float:
    timings: list[float] = []
    for _ in range(PERFORMANCE_REPEATS):
        started = perf_counter()
        result = dispatch(scenario, times, solar, wind)
        timings.append(perf_counter() - started)
        if len(result["steps"]) != 8784:
            raise AssertionError("A historical-year simulation did not process all 8,784 hours.")
    return float(np.mean(timings))


def _save_performance(rows: list[dict]) -> None:
    frame = pd.DataFrame(rows, columns=[
        "operation", "iterations", "average_seconds", "average_milliseconds",
        "workload", "measurement_scope",
    ])
    frame.to_csv(RESULTS_DIR / "performance.csv", index=False, float_format="%.9g")


def _validate_outputs() -> None:
    missing = [name for name in EXPECTED_OUTPUTS if not (RESULTS_DIR / name).is_file()]
    if missing:
        raise AssertionError("Missing evaluation outputs: " + ", ".join(missing))
    for name in ("model_metrics.csv", "scenario_comparison_7day.csv",
                 "scenario_comparison_2024.csv", "performance.csv"):
        frame = pd.read_csv(RESULTS_DIR / name)
        expected = {"model_metrics.csv": 4, "scenario_comparison_7day.csv": 4,
                    "scenario_comparison_2024.csv": 4, "performance.csv": 4}[name]
        if len(frame) != expected:
            raise AssertionError(f"{name} has {len(frame)} rows; expected {expected}.")
    for name in EXPECTED_OUTPUTS:
        if name.endswith(".png"):
            with Image.open(RESULTS_DIR / name) as image:
                dpi = image.info.get("dpi", (0, 0))
                if min(dpi) < 150 or image.width < 1500 or image.height < 600:
                    raise AssertionError(f"{name} has insufficient resolution: {image.size}, {dpi} DPI.")
                image.verify()


def _print_summary(metrics: pd.DataFrame, forecast_rows: list[dict], year_rows: list[dict],
                   performance_rows: list[dict]) -> None:
    print("Saved model metrics (source values; Active marks the saved active model):")
    for row in metrics.sort_values(["target", "algorithm"]).to_dict("records"):
        print(
            f"  {row['target']} · {row['algorithm']}: MAE={row['mae']:.6f}, "
            f"RMSE={row['rmse']:.6f}, R²={row['r2_score']:.6f}, "
            f"Active={'yes' if row['is_active'] else 'no'}"
        )
    for title, rows in (("Seven-day forecast run 1", forecast_rows), ("Historical 2024", year_rows)):
        print(f"{title} comparison:")
        for row in rows:
            print(
                f"  {row['scenario']}: H2={float(row['total_h2_kg']):,.3f} kg, "
                f"utilization={float(row['utilization_pct']):.3f}%, "
                f"unmet={float(row['unmet_demand_kg']):,.3f} kg, "
                f"curtailment={float(row['curtailed_mwh']):,.3f} MWh "
                f"({float(row['curtailment_pct']):.3f}%), "
                f"storage-full={float(row['storage_full_pct']):.3f}%, "
                f"recommendations={'; '.join(json.loads(str(row['recommendations']))[i]['category'] for i in range(len(json.loads(str(row['recommendations']))))) or 'none'}"
            )
    print("Average performance (10 measured runs each):")
    for row in performance_rows:
        print(f"  {row['operation']}: {row['average_seconds']:.6f} s "
              f"({row['average_milliseconds']:.2f} ms) — {row['workload']}")
    print(f"All {len(EXPECTED_OUTPUTS)} files saved under {RESULTS_DIR}.")


def run_evaluation() -> None:
    if not DB_PATH.is_file():
        raise FileNotFoundError(f"Approved main database was not found: {DB_PATH}")
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    database_before = _file_sha256(DB_PATH)

    with closing(_read_only_connection(DB_PATH)) as connection:
        location = connection.execute(
            "SELECT location_id,name FROM LOCATION WHERE location_id=?", (LOCATION_ID,)
        ).fetchone()
        if location is None or location["name"] != "Duqm":
            raise ValueError("Evaluation expects the approved Duqm location at ID 1.")
        weather = _readonly_weather(connection)
        if len(weather) != 17544:
            raise ValueError(f"Expected 17,544 real Duqm hourly rows; found {len(weather):,}.")
        metrics, diagnostics, summaries = _source_model_report(connection)
        parameters = _load_parameters(connection)
        thresholds = {key: parameters[key] for key in (
            "r1_curtailment_pct", "r2_unmet_kg", "r3_min_utilization_pct", "r4_storage_full_pct",
        )}
        scenarios = _scenarios(parameters)
        forecast_rows, year_rows, forecast_data, year_data = _compare_scenarios(
            connection=connection, scenarios=scenarios, thresholds=thresholds,
        )
        weather_2024 = _readonly_weather(connection, year=2024)
        if len(weather_2024) != 8784:
            raise ValueError(f"Expected 8,784 real 2024 rows for timing; found {len(weather_2024):,}.")

    _save_model_outputs(metrics, diagnostics, summaries)
    _save_scenario_outputs(forecast_rows, year_rows, forecast_data, year_data, thresholds)

    csv_path = ROOT / "data/sample/nasa_power_19.6600_57.7000_2023-2024_combined.csv"
    if not csv_path.is_file():
        raise FileNotFoundError(f"CSV benchmark source was not found: {csv_path}")
    csv_mean, csv_rows = _benchmark_csv_import(csv_path.read_bytes(), csv_path.name)
    training_mean, forecast_mean = _benchmark_model_training(weather, metrics)
    year_times = pd.DatetimeIndex(pd.to_datetime(weather_2024["record_time"], errors="raise"))
    year_mean = _benchmark_year_simulation(
        scenarios[0], year_times,
        weather_2024["solar_cf"].to_numpy(dtype=float),
        weather_2024["wind_cf"].to_numpy(dtype=float),
    )
    performance_rows = [
        {
            "operation": "CSV import",
            "iterations": PERFORMANCE_REPEATS,
            "average_seconds": csv_mean,
            "average_milliseconds": csv_mean * 1000,
            "workload": f"{csv_rows:,} NASA hourly rows",
            "measurement_scope": "Full parse, clean, capacity-factor calculation and insert into isolated temporary SQLite DB",
        },
        {
            "operation": "Model training",
            "iterations": PERFORMANCE_REPEATS,
            "average_seconds": training_mean,
            "average_milliseconds": training_mean * 1000,
            "workload": f"{len(weather):,} real Duqm rows; four saved model artifacts",
            "measurement_scope": "Full ForecastModel service including a temporary backup of four prior artifacts, fitting, new artifacts and DB writes",
        },
        {
            "operation": "Seven-day forecast",
            "iterations": PERFORMANCE_REPEATS,
            "average_seconds": forecast_mean,
            "average_milliseconds": forecast_mean * 1000,
            "workload": "168 hourly forecast steps",
            "measurement_scope": "Full forecast generation and persistence in the isolated temporary SQLite DB",
        },
        {
            "operation": "One-year simulation",
            "iterations": PERFORMANCE_REPEATS,
            "average_seconds": year_mean,
            "average_milliseconds": year_mean * 1000,
            "workload": "8,784 real 2024 capacity-factor rows; Base scenario",
            "measurement_scope": "Database-free dispatch using observed NASA local solar time (LST) records",
        },
    ]
    _save_performance(performance_rows)
    _validate_outputs()

    database_after = _file_sha256(DB_PATH)
    if database_after != database_before:
        raise RuntimeError("The main database changed during evaluation; inspect for external writes.")
    _print_summary(metrics, forecast_rows, year_rows, performance_rows)
    print("Main database SHA-256 unchanged; evaluation simulation records were not saved.")


if __name__ == "__main__":
    run_evaluation()
