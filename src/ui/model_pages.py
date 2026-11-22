"""Model training and forecast presentation. All modelling lives in ForecastModel."""
from __future__ import annotations

import html
import logging
from typing import Any, Optional

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src.forecast_model import ForecastModel
from src.ui.formatting import display_table, display_value, friendly_datetime
from src.ui.theme import PRIMARY, algorithm_color, chart_layout, empty_state, kpi_card, page_header

_LOG = logging.getLogger("hydrogen.ui")
SOLAR = "#F59E0B"
WIND = "#0EA5E9"
H2 = "#10B981"
BASELINE = "#94A3B8"
ACTUAL = "#0F172A"
_HOVER_DATE = "%d %b %Y, %H:%M LST"
_TARGETS = {"solar_cf": "Solar CF", "wind_cf": "Wind CF"}


# ---------- shared helpers ----------

def _user_id(user: Any) -> Optional[int]:
    for key in ("user_id", "id"):
        try:
            value = user[key] if isinstance(user, dict) else getattr(user, key, None)
        except (KeyError, TypeError, IndexError):
            value = None
        if value is not None:
            return int(value)
    return None


def _section(title: str, note: str = "") -> None:
    note_html = (f"<span style='color:#64748B;font-size:.85rem;margin-left:.5rem'>{html.escape(note)}</span>"
                 if note else "")
    st.markdown(f"<h4 style='margin:1.25rem 0 .5rem'>{html.escape(title)}{note_html}</h4>",
                unsafe_allow_html=True)


def _label(target: Any) -> str:
    return _TARGETS.get(str(target), str(target))


def _layout(fig: go.Figure, title: str, x_title: str, y_title: str, height: int = 360,
            legend: bool = True, right: int = 24) -> go.Figure:
    return chart_layout(fig, title, x_title, y_title, height=height, legend=legend, right=right)


def _plot(fig: go.Figure) -> None:
    st.plotly_chart(fig, use_container_width=True, config={"displaylogo": False})


def _locations(database) -> Optional[list]:
    try:
        return database.query("SELECT location_id, name, latitude, longitude FROM LOCATION ORDER BY name")
    except Exception as exc:  # noqa: BLE001
        _LOG.error("Location query failed (%s)", type(exc).__name__)
        st.error("Stored locations could not be read. Check the database and try again.")
        if st.button("Retry", type="primary"):
            st.rerun()
        return None


def _location_select(locations: list, key: str) -> int:
    options = {int(r["location_id"]): r for r in locations}
    return st.selectbox(
        "Site location", list(options), key=key,
        format_func=lambda i: f"{options[i]['name']} ({display_value(options[i]['latitude'], 2)}, "
                              f"{display_value(options[i]['longitude'], 2)})")


def _safe_call(action: str, func, *args):
    """Run a service call; friendly ValueError text, generic message otherwise. Returns (ok, value)."""
    try:
        return True, func(*args)
    except ValueError as exc:
        st.error(str(exc))
    except Exception as exc:  # noqa: BLE001 - never expose internals
        _LOG.error("%s failed (%s)", action, type(exc).__name__)
        st.error(f"{action} failed unexpectedly. Please try again or contact the administrator.")
    return False, None


# ---------- training ----------

def _training_kpis(metrics: pd.DataFrame, summary: dict) -> None:
    train = summary.get("training_rows")
    test = summary.get("test_rows")
    total = (train or 0) + (test or 0) if train is not None and test is not None else None
    share = f"{train / total * 100:.1f}% of {display_value(total)}" if total else None
    cols = st.columns(4)
    with cols[0]:
        kpi_card("Training rows", display_value(train), "rows", delta=share, color="#334155")
    with cols[1]:
        kpi_card("Test rows", display_value(test), "rows",
                 delta="Most recent hours, chronological, no shuffling", color="#6366F1")
    for col, (target, color) in zip(cols[2:], [("solar_cf", SOLAR), ("wind_cf", WIND)]):
        rows = metrics[(metrics["target"] == target) & (metrics["is_active"].astype(bool))]
        with col:
            if rows.empty:
                kpi_card(f"{_label(target)} R² (active)", "—", color=color, delta="No active model")
            else:
                row = rows.iloc[0]
                kpi_card(f"{_label(target)} R² (active)", display_value(row["r2_score"], 3),
                         delta=f"{row['algorithm']}", color=color)


def _metrics_table(metrics: pd.DataFrame) -> None:
    _section("Model metrics", "lowest test RMSE per target is activated")
    frame = metrics.sort_values(["target", "rmse"]).copy()
    shown = pd.DataFrame({
        "Target": frame["target"].map(_label),
        "Algorithm": frame["algorithm"],
        "MAE": frame["mae"],
        "RMSE": frame["rmse"],
        "R²": frame["r2_score"],
        "Status": frame["is_active"].map(lambda a: "Active" if bool(a) else "Not active"),
        "Trained (UTC)": frame["trained_at"].map(friendly_datetime),
    })
    st.dataframe(display_table(shown, 3), hide_index=True, use_container_width=True)


def _baseline_info(metrics: pd.DataFrame) -> None:
    for target in metrics["target"].dropna().unique():
        active = metrics[(metrics["target"] == target) & (metrics["is_active"].astype(bool))]
        if active.empty:
            continue
        algo = str(active.iloc[0]["algorithm"])
        if "linear" in algo.lower() or "baseline" in algo.lower():
            st.info(f"For {_label(target)}, the baseline ({algo}) achieved the lowest test RMSE and is the "
                    "active model. The Random Forest did not outperform it on this test period.",
                    icon=":material/info:")


def _r2_outcome(metrics: pd.DataFrame) -> None:
    """TC19 requires RF superiority for both targets and solar RF R² ≥ 0.70."""
    checks = []
    details = []
    for target in ("solar_cf", "wind_cf"):
        group = metrics[metrics["target"] == target].set_index("algorithm")
        if not {"Random Forest", "Linear Regression"}.issubset(group.index):
            st.warning("TC19 cannot be assessed until all four models are available.")
            return
        rf, baseline = group.loc["Random Forest"], group.loc["Linear Regression"]
        better = float(rf["rmse"]) < float(baseline["rmse"])
        checks.append(better)
        details.append(f"{_label(target)} RF RMSE {rf['rmse']:.4f} "
                       f"{'<' if better else '≥'} baseline {baseline['rmse']:.4f}")
        if target == "solar_cf":
            checks.append(float(rf["r2_score"]) >= .70)
            details.append(f"Solar RF R² {rf['r2_score']:.4f} (required ≥ 0.70)")
    message = f"TC19 {'PASS' if all(checks) else 'FAIL'} — " + "; ".join(details) + ". Reported as measured."
    (st.success if all(checks) else st.warning)(message)


def rmse_figure(metrics: pd.DataFrame) -> go.Figure:
    fig = go.Figure()
    targets = [t for t in ("solar_cf", "wind_cf") if t in set(metrics["target"])]
    order = {"Random Forest": 0, "Linear Regression": 1}
    for algo in sorted(metrics["algorithm"].dropna().unique(), key=lambda a: (order.get(a, 9), a)):
        sub = metrics[metrics["algorithm"] == algo].set_index("target")
        ys = [sub["rmse"].get(t) for t in targets]
        fig.add_trace(go.Bar(x=[_label(t) for t in targets], y=ys, name=str(algo),
                             marker_color=algorithm_color(algo),
                             text=[display_value(y, 3) for y in ys], textposition="outside",
                             cliponaxis=False,
                             hovertemplate=f"{algo}<br>RMSE %{{y:.3f}}<extra></extra>"))
    fig.update_layout(barmode="group", hovermode="closest")
    peak = max([float(v) for v in metrics["rmse"].dropna()] or [0.0])
    fig.update_yaxes(range=[0, max(peak * 1.22, .01)])
    return _layout(fig, "RMSE comparison (lower is better)", "Target", "RMSE (capacity factor)", height=400)


def _rmse_chart(metrics: pd.DataFrame) -> None:
    _plot(rmse_figure(metrics))


def _importance_chart(diagnostics: dict, target: str) -> None:
    imp = (diagnostics.get(target) or {}).get("importance") or {}
    if not imp:
        empty_state(f"No Random Forest feature importance was saved for {_label(target)}.")
        return
    series = pd.Series(imp, dtype=float).sort_values()
    fig = go.Figure(go.Bar(x=series.values, y=series.index, orientation="h", marker_color=PRIMARY,
                           text=[display_value(v, 3) for v in series.values], textposition="outside",
                           cliponaxis=False,
                           hovertemplate="%{y}<br>Importance %{x:.3f}<extra></extra>"))
    fig.update_layout(hovermode="closest", showlegend=False)
    fig.update_xaxes(range=[0, max(float(series.max()) * 1.2, .01)])
    _plot(_layout(fig, f"Feature importance · {_label(target)} Random Forest",
                  "Share of total importance", "Feature", height=max(400, 28 * len(series) + 140),
                  legend=False))


def _actual_vs_predicted(diagnostics: dict, target: str) -> None:
    fig = actual_vs_predicted_figure(diagnostics, target)
    if fig is None:
        empty_state(f"No test-period predictions were saved for {_label(target)}.")
        return
    _plot(fig)


def actual_vs_predicted_figure(diagnostics: dict, target: str) -> Optional[go.Figure]:
    diag = diagnostics.get(target) or {}
    times = pd.to_datetime(pd.Series(diag.get("times") or []), errors="coerce")
    if times.empty:
        return None
    # Diagnostics persist the first 168 held-out observations. Do not split this
    # into calendar weeks, which would display only a partial week by default.
    mask = times.notna().to_numpy()
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=times[mask], y=pd.Series(diag.get("actual") or [])[mask], name="Actual",
                             mode="lines", line=dict(color=ACTUAL, width=1.8),
                             hovertemplate="Actual %{y:.3f}<extra></extra>"))
    for algo, preds in (diag.get("predictions") or {}).items():
        fig.add_trace(go.Scatter(x=times[mask], y=pd.Series(preds)[mask], name=f"Predicted · {algo}",
                                 mode="lines", line=dict(color=algorithm_color(algo, SOLAR),
                                                         width=1.5, dash="dash"),
                                 hovertemplate=f"{algo} %{{y:.3f}}<extra></extra>"))
    fig.update_xaxes(hoverformat=_HOVER_DATE)
    return _layout(fig, f"Actual vs predicted · {_label(target)} · first test week, hourly",
                   "Local solar time (LST)", f"{_label(target)} (0–1)", height=440)


def _render_report(report: dict) -> None:
    metrics = report.get("metrics")
    summary = report.get("summary") or {}
    diagnostics = report.get("diagnostics") or {}
    if not isinstance(metrics, pd.DataFrame) or metrics.empty:
        empty_state("The saved training report contains no metrics. Retrain to regenerate it.")
        return
    st.caption(f"Chronological 80/20 split · test period {friendly_datetime(summary.get('test_start'))} → "
               f"{friendly_datetime(summary.get('test_end'))}")
    st.caption(f"{display_value(summary.get('source_rows'))} source observations; "
               f"{display_value(summary.get('excluded_rows'))} excluded for incomplete elapsed-hour lag windows; "
               f"{display_value(summary.get('feature_rows'))} usable rows split 80/20.")
    _training_kpis(metrics, summary)
    _r2_outcome(metrics)
    _baseline_info(metrics)
    _metrics_table(metrics)
    if report.get("backup_path"):
        st.caption(f"Previous model artifacts backed up to {report['backup_path']}")
    left, right = st.columns(2, gap="large")
    with left:
        _rmse_chart(metrics)
    targets = [t for t in ("solar_cf", "wind_cf") if t in diagnostics] or ["solar_cf"]
    target = st.radio("Diagnostics target", targets, format_func=_label, horizontal=True, key="train_target")
    with right:
        _importance_chart(diagnostics, target)
    _actual_vs_predicted(diagnostics, target)


def render_training_page(database, user) -> None:
    """Admin-only: train Random Forest vs Linear Regression baseline, show persisted report."""
    page_header("Model Training",
                "Random Forest vs Linear Regression baseline on NASA observations · chronological 80/20 split",
                icon="ML")
    locations = _locations(database)
    if locations is None:
        return
    if not locations:
        empty_state("No stored locations exist. Seed the database and import weather data first.")
        return
    model = ForecastModel(database)
    left, right = st.columns([2, 1], gap="large", vertical_alignment="bottom")
    with left:
        location_id = _location_select(locations, "train_location")
    with right:
        clicked = st.button("Train models", type="primary", icon=":material/model_training:",
                            use_container_width=True)
    if clicked:
        with st.spinner("Training models on the chronological split..."):
            ok, _ = _safe_call("Model training", model.train, location_id, _user_id(user))
        if ok:
            st.success("Training complete. Metrics saved and the lowest-RMSE model activated per target.")
    ok, report = _safe_call("Loading the training report", model.training_report, location_id)
    if not ok:
        return
    if not report:
        empty_state("No trained models exist for this location yet. Press Train models to fit and "
                    "evaluate them on imported observations.")
        return
    _render_report(report)


# ---------- forecast ----------

def _forecast_kpis(data: pd.DataFrame, pv: Any, wind: Any, elz: Any) -> None:
    cols = st.columns(4)
    h2 = data["h2_kg"].sum()
    with cols[0]:
        kpi_card("PV capacity", display_value(pv, 1), "MW", color=SOLAR, delta="Current settings")
    with cols[1]:
        kpi_card("Wind capacity", display_value(wind, 1), "MW", color=WIND, delta="Current settings")
    with cols[2]:
        kpi_card("Electrolyser", display_value(elz, 1), "MW", color="#334155", delta="Current settings")
    with cols[3]:
        kpi_card("Hydrogen, horizon total", display_value(h2, 1), "kg", color=H2)


def _forecast_chart(data: pd.DataFrame, pv: float, wind: float) -> None:
    power, hydrogen = forecast_figures(data, pv, wind)
    _plot(power)
    _plot(hydrogen)


def forecast_figures(data: pd.DataFrame, pv: float, wind: float) -> tuple:
    times = pd.to_datetime(data["forecast_time"], errors="coerce")
    fig = go.Figure()
    for col, capacity, name, color in [("solar_cf", pv, "Solar power", SOLAR),
                                       ("wind_cf", wind, "Wind power", WIND)]:
        fig.add_trace(go.Scatter(x=times, y=data[col] * capacity, name=f"{name} (MW)", stackgroup="power",
                                 mode="lines", line=dict(color=color, width=1),
                                 hovertemplate=f"%{{x|%d %b %Y, %H:%M}} LST<br>{name} %{{y:,.2f}} MW<extra></extra>"))
    fig.add_trace(go.Scatter(x=times, y=data["available_mw"], name="Saved available power (MW)",
                             mode="lines", line=dict(color="#334155", width=1, dash="dot"),
                             hovertemplate="Saved power %{y:,.2f} MW<extra></extra>"))
    fig.update_xaxes(hoverformat=_HOVER_DATE)
    fig = _layout(fig, "Forecast renewable power", "Local solar time (LST)",
                  "Renewable power (MW, stacked)", height=460)
    hydrogen = go.Figure(go.Scatter(
        x=times, y=data["h2_kg"], name="Hydrogen", mode="lines", line=dict(color=H2, width=2),
        hovertemplate="%{x|%d %b %Y, %H:%M} LST<br>%{y:,.2f} kg<extra></extra>"))
    hydrogen = _layout(hydrogen, "Hourly hydrogen production · without storage constraints",
                       "Local solar time (LST)", "Hydrogen (kg/h)", height=340, legend=False)
    return fig, hydrogen


_COLUMN_LABELS = {
    "forecast_time": "Time (LST)", "solar_cf": "Solar CF", "wind_cf": "Wind CF", "solar_mw": "Solar (MW)",
    "wind_mw": "Wind (MW)", "available_mw": "Available power (MW)", "h2_kg": "Hydrogen (kg)",
}


def _forecast_table(data: pd.DataFrame, run_id: Any) -> None:
    _section("Hourly forecast", f"{display_value(len(data))} hours")
    hidden = {"forecast_id", "forecast_run_id", "run_id"}
    frame = data[[c for c in data.columns if c not in hidden]]
    shown = frame.copy()
    if "forecast_time" in shown:
        shown["forecast_time"] = shown["forecast_time"].map(friendly_datetime)
    shown = shown.rename(columns=_COLUMN_LABELS)
    st.dataframe(display_table(shown, 3), hide_index=True, use_container_width=True, height=360)
    export = frame.copy()
    if "forecast_time" in export:
        export["forecast_time"] = pd.to_datetime(export["forecast_time"], errors="coerce") \
            .dt.strftime("%Y-%m-%dT%H:%M:%S")
        export = export.rename(columns={"forecast_time": "forecast_time_lst"})
    st.download_button("Download CSV", export.to_csv(index=False).encode("utf-8"),
                       file_name=f"forecast_run_{run_id}.csv", mime="text/csv",
                       icon=":material/download:")


def _render_forecast(report: dict) -> None:
    run = report.get("run") or {}
    data = report.get("data")
    if not isinstance(data, pd.DataFrame) or data.empty:
        empty_state("This forecast run contains no hourly rows.")
        return
    created = run.get("created_at") or run.get("generated_at")
    parts = [f"Run {display_value(run.get('forecast_run_id', run.get('run_id')))}"]
    if created:
        parts.append(f"generated {friendly_datetime(created)}")
    if "forecast_time" in data:
        times = pd.to_datetime(data["forecast_time"], errors="coerce")
        parts.append(f"{friendly_datetime(times.min())} → {friendly_datetime(times.max())}")
    st.caption(" · ".join(parts))
    st.caption("Solar/wind power areas use current capacities, not a stored parameter snapshot. "
               "The saved available-power line and hydrogen values retain the original calculations. "
               "Forecast dates follow the last NASA observation, not today's date.")
    _forecast_kpis(data, report.get("pv_mw"), report.get("wind_mw"), report.get("elz_mw"))
    _forecast_chart(data, report["pv_mw"], report["wind_mw"])
    _forecast_table(data, run.get("forecast_run_id", run.get("run_id")))


def render_forecast_page(database, user) -> None:
    """Generate and review the latest persisted renewable and hydrogen forecast."""
    page_header("Forecast", "Hourly solar, wind and hydrogen outlook from the active models.", icon="FC")
    locations = _locations(database)
    if locations is None:
        return
    if not locations:
        empty_state("No stored locations exist. Seed the database before forecasting.")
        return
    model = ForecastModel(database)
    left, mid, right = st.columns([1.6, 1.4, 1.1], gap="medium", vertical_alignment="bottom")
    with left:
        location_id = _location_select(locations, "forecast_location")
    with mid:
        horizon = st.slider("Horizon (days)", 1, 7, 3, key="forecast_horizon")
    with right:
        clicked = st.button("Generate forecast", type="primary", icon=":material/insights:",
                            use_container_width=True)
    if clicked:
        with st.spinner("Generating forecast..."):
            ok, _ = _safe_call("Forecast generation", model.generate, location_id, _user_id(user), horizon)
        if ok:
            st.success("Forecast generated and saved.")
    ok, run_id = _safe_call("Loading the latest forecast", model.latest_forecast_id, location_id)
    if not ok:
        return
    if run_id is None:
        empty_state("No forecast has been generated for this location. Choose a horizon and press "
                    "Generate forecast.")
        return
    ok, report = _safe_call("Loading the forecast", model.forecast_report, run_id)
    if ok and report:
        _render_forecast(report)
