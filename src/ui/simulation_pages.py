"""Simulation, Compare and History presentation. Services own validation, roles and writes."""
from __future__ import annotations

import html
import logging
import re
import uuid
from typing import Any, Optional

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src.domain import Scenario
from src.recommendation_engine import WITHIN_THRESHOLDS
from src.scenario_service import ScenarioService
from src.simulation_engine import SimulationEngine
from src.ui.formatting import display_table, display_value, friendly_datetime
from src.ui.simulation_charts import (CURTAILED, HYDROGEN, STORAGE, compare_bars_figures,
                                      compare_storage_figure, demand_figure, power_flow_figure, storage_figure)
from src.ui.theme import MUTED, PRIMARY, empty_state, kpi_html, page_header, priority_badge

_LOG = logging.getLogger("hydrogen.ui")
_SELECTED = "sim_selected_run_id"       # plain state: survives page navigation
_SCENARIO = "sim_selected_scenario_id"
_FORECAST = "sim_selected_forecast_id"
_FLASH = "sim_flash"
_FIELDS = {  # widget key -> (label, default parameter key, fallback, step, format)
    "pv": ("PV capacity (MW)", "default_pv_mw", 100.0, 5.0, ",.2f"),
    "wind": ("Wind capacity (MW)", "default_wind_mw", 100.0, 5.0, ",.2f"),
    "elz": ("Electrolyzer capacity (MW)", "default_elz_mw", 50.0, 5.0, ",.2f"),
    "minload": ("Electrolyzer minimum load (%)", "elz_min_load_pct", 10.0, 1.0, ",.2f"),
    "sec": ("Specific energy consumption, SEC (kWh/kg)", "sec_kwh_per_kg", 52.0, 0.5, ",.2f"),
    "storage": ("Storage capacity (kg)", "default_storage_kg", 20000.0, 500.0, ",.2f"),
    "minpct": ("Minimum storage (% of capacity)", "storage_min_pct", 10.0, 1.0, ",.2f"),
    "initpct": ("Initial storage (% of capacity)", "storage_initial_pct", 50.0, 1.0, ",.2f"),
    "demand": ("Daily hydrogen demand (kg/day)", "default_daily_demand_kg", 8000.0, 100.0, ",.2f"),
}
_INPUT_ROWS = (
    ("pv_capacity_mw", "PV capacity", "MW"), ("wind_capacity_mw", "Wind capacity", "MW"),
    ("electrolyzer_mw", "Electrolyzer capacity", "MW"), ("min_load_pct", "Minimum load", "%"),
    ("kwh_per_kg", "Specific energy consumption", "kWh/kg"), ("storage_capacity_kg", "Storage capacity", "kg"),
    ("min_storage_kg", "Minimum storage", "kg"), ("initial_storage_kg", "Initial storage", "kg"),
    ("daily_demand_kg", "Daily demand", "kg/day"),
)
_STEP_LABELS = {
    "step_time": "Time (LST)", "available_mw": "Available (MW)", "electrolyzer_mw": "Electrolyzer (MW)",
    "h2_produced_kg": "H2 produced (kg)", "storage_level_kg": "Storage (kg)", "demand_met_kg": "Demand met (kg)",
    "unmet_kg": "Unmet (kg)", "curtailed_mwh": "Curtailed (MWh)",
}


# ---------- helpers ----------

def _section(title: str, note: str = "") -> None:
    note_html = (f"<span style='color:{MUTED};font-size:.85rem;margin-left:.5rem'>{html.escape(note)}</span>"
                 if note else "")
    st.markdown(f"<h4 style='margin:1.4rem 0 .5rem'>{html.escape(title)}{note_html}</h4>",
                unsafe_allow_html=True)


def _plot(fig: go.Figure) -> None:
    st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False, "displaylogo": False})


def _call(action: str, func, *args, **kwargs):
    """Return (ok, value); ValueError text is user-facing, others are logged generically."""
    try:
        return True, func(*args, **kwargs)
    except ValueError as exc:
        st.error(str(exc))
    except Exception as exc:  # noqa: BLE001 - never expose internals
        _LOG.error("%s failed (%s)", action, type(exc).__name__)
        st.error(f"{action} failed unexpectedly. Please try again or contact the administrator.")
    return False, None


def _token(name: str) -> str:
    """One uuid per explicit action; rotated only after success so retries stay idempotent."""
    key = f"sim_token_{name}"
    if key not in st.session_state:
        st.session_state[key] = uuid.uuid4().hex
    return st.session_state[key]


def _rotate(name: str) -> None:
    st.session_state[f"sim_token_{name}"] = uuid.uuid4().hex


def _pick(label: str, options: list, state_key: str, fmt, **kwargs):
    """Selectbox persisted in plain session state (widget state is dropped on navigation)."""
    current = st.session_state.get(state_key)
    index = options.index(current) if current in options else 0
    value = st.selectbox(label, options, index=index, format_func=fmt, **kwargs)
    st.session_state[state_key] = value
    return value


def _forecast_end(start: Any, days: Any) -> Any:
    try:
        return pd.Timestamp(start) + pd.Timedelta(hours=int(days) * 24 - 1)
    except (TypeError, ValueError):
        return None


def _forecast_label(row: dict) -> str:
    return (f"Forecast run {row['forecast_run_id']} · {friendly_datetime(row['start_time'])} · "
            f"{row['horizon_days']} d · by {row.get('username', '—')}")


def run_label(row: dict) -> str:
    return (f"Run {row['run_id']} · {row.get('scenario_name', '—')} · "
            f"{friendly_datetime(row.get('run_at'), 'UTC')}")


# ---------- shared run details (viewer-safe: no links or actions) ----------

def kpi_grid(kpis: dict) -> None:
    cards = (
        ("Total hydrogen", kpis["total_h2_kg"], 1, "kg", HYDROGEN),
        ("Electrolyzer utilization", kpis["utilization_pct"], 1, "%", PRIMARY),
        ("Unmet demand", kpis["unmet_demand_kg"], 1, "kg", "#334155"),
        ("Curtailed energy", kpis["curtailed_mwh"], 1, "MWh", CURTAILED),
        ("Curtailment share", kpis["curtailment_pct"], 1, "% of available", CURTAILED),
        ("Storage full", kpis["storage_full_pct"], 1, "% of hours", STORAGE),
    )
    # One responsive grid keeps six cards balanced at 3/2/1 columns. Independent
    # Streamlit three-column rows otherwise stretch their final card at mid widths.
    st.markdown('<div class="ghp-kpi-grid">' + "".join(
        kpi_html(label, display_value(value, dec), unit, color=color)
        for label, value, dec, unit, color in cards) + "</div>", unsafe_allow_html=True)


def recommendation_cards(recommendations: list[dict]) -> None:
    if not recommendations:
        st.markdown(f'<div class="ghp-card" style="border-left:4px solid {HYDROGEN}">'
                    f'<span class="ghp-tag">Within thresholds</span>'
                    f'<p style="margin:.6rem 0 0">{html.escape(WITHIN_THRESHOLDS)}</p></div>',
                    unsafe_allow_html=True)
        return
    colors = {"high": "#B91C1C", "medium": "#B45309"}
    for rec in recommendations:
        color = colors.get(str(rec.get("priority")).lower(), PRIMARY)
        st.markdown(
            f'<div class="ghp-card" style="border-left:4px solid {color};margin-bottom:.6rem">'
            f'{priority_badge(rec.get("priority"))}'
            f'<span style="margin-left:.5rem;font-weight:600">{html.escape(str(rec.get("category", "")))}</span>'
            f'<p style="margin:.55rem 0 0">{html.escape(str(rec.get("message", "")))}</p></div>',
            unsafe_allow_html=True)


def inputs_table(record: dict, extra: Optional[list] = None) -> None:
    capacity = record.get("storage_capacity_kg") or 0
    rows = [("Scenario name", record.get("scenario_name"), "")]
    for key, label, unit in _INPUT_ROWS:
        value = display_value(record.get(key), 2)
        if key in ("min_storage_kg", "initial_storage_kg") and capacity:
            value += f" ({display_value(record[key] / capacity * 100, 2)}% of capacity)"
        rows.append((label, value, unit))
    rows += extra or []
    st.dataframe(pd.DataFrame(rows, columns=["Input", "Saved value", "Unit"]).astype(str),
                 hide_index=True, use_container_width=True)


def provenance(run: dict) -> None:
    end = _forecast_end(run.get("start_time"), run.get("horizon_days"))
    left, right = st.columns(2)
    with left:
        st.markdown(
            f'<div class="ghp-card"><span class="ghp-tag">Simulation run</span><ul>'
            f'<li>Run ID {html.escape(display_value(run.get("run_id")))}</li>'
            f'<li>Saved {html.escape(friendly_datetime(run.get("run_at"), "UTC"))}</li>'
            f'<li>By {html.escape(display_value(run.get("username")))}</li>'
            f'<li>Scenario {html.escape(display_value(run.get("scenario_id")))} · '
            f'{html.escape(display_value(run.get("scenario_name")))}</li></ul></div>', unsafe_allow_html=True)
    with right:
        st.markdown(
            f'<div class="ghp-card"><span class="ghp-tag">Forecast input</span><ul>'
            f'<li>Forecast run ID {html.escape(display_value(run.get("forecast_run_id")))}</li>'
            f'<li>Location {html.escape(display_value(run.get("location_name")))}</li>'
            f'<li>{html.escape(friendly_datetime(run.get("start_time")))} to '
            f'{html.escape(friendly_datetime(end))}</li>'
            f'<li>Horizon {html.escape(display_value(run.get("horizon_days")))} days</li></ul></div>',
            unsafe_allow_html=True)


def render_run_details(report: dict, steps_height: int = 320) -> None:
    """Full stored result: provenance, KPIs, charts, advice, saved inputs and hourly steps."""
    run, steps = report["run"], report["steps"]
    provenance(run)
    st.caption("Stored outputs and recommendation messages exactly as saved; nothing is recomputed "
               "with current parameters. Step times are NASA local solar time (LST); run time is UTC.")
    _section("Key results")
    kpi_grid(report["kpis"])
    _section("Recommendations", "highest priority first")
    recommendation_cards(report["recommendations"])
    _plot(power_flow_figure(steps))
    st.caption("Curtailed energy per hour equals curtailed power over one hour (MW = MWh per step).")
    left, right = st.columns(2)
    with left:
        _plot(storage_figure(steps, run["storage_capacity_kg"], run["min_storage_kg"]))
    with right:
        _plot(demand_figure(steps))
    _section("Saved scenario inputs")
    inputs_table(run)
    _section("Hourly steps", f"{display_value(len(steps))} hours")
    shown = steps[[c for c in _STEP_LABELS if c in steps]].copy()
    shown["step_time"] = shown["step_time"].map(friendly_datetime)
    st.dataframe(display_table(shown.rename(columns=_STEP_LABELS), 3), hide_index=True,
                 use_container_width=True, height=steps_height)


# ---------- simulation page ----------

def _defaults(database) -> dict:
    """Use stored defaults only; a failed/missing setting must not invent inputs."""
    rows = database.query("SELECT param_key,param_value FROM SYSTEM_PARAMETER")
    params = {r["param_key"]: float(r["param_value"]) for r in rows}
    import math
    if any(param not in params or not math.isfinite(params[param]) for _, param, *_ in _FIELDS.values()):
        raise ValueError("Stored scenario defaults are missing or invalid. Ask the administrator to check them.")
    return params


def _fill_form(values: dict) -> None:
    """Fill numeric text controls with stable Western-digit formatting."""
    for key, value in values.items():
        if key in _FIELDS:
            value = _format_input(key, value)
        st.session_state[f"sim_f_{key}"] = value


_ARABIC_DIGITS = str.maketrans(
    "٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹",
    "01234567890123456789",
)


def _westernize_numeric_text(value: object) -> str:
    """Normalize Arabic numerals/separators so values re-render as Western text."""
    return (str(value).translate(_ARABIC_DIGITS).replace("٫", ".").replace("٬", "")
            .replace(",", "").replace("−", "-").strip())


def _format_input(key: str, value: object) -> str:
    """Render inputs with Western digits, two decimals and grouped thousands."""
    fmt = _FIELDS[key][4]
    try:
        return format(float(value), fmt)
    except (TypeError, ValueError, OverflowError):
        return _westernize_numeric_text(value)


def _normalize_form_inputs() -> None:
    """Canonicalize input digits and precision before the submitted page rerenders."""
    for key in _FIELDS:
        state_key = f"sim_f_{key}"
        if state_key in st.session_state:
            normalized = _westernize_numeric_text(st.session_state[state_key])
            try:
                st.session_state[state_key] = _format_input(key, float(normalized))
            except (ValueError, OverflowError):
                st.session_state[state_key] = normalized


def _parse_numeric_input(key: str) -> float:
    """Validate a decimal text field before constructing the domain scenario."""
    label = _FIELDS[key][0]
    text = _westernize_numeric_text(st.session_state.get(f"sim_f_{key}", ""))
    if text.count(".") > 1 or not re.fullmatch(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)", text):
        raise ValueError(f"{label} must be a valid number.")
    try:
        return float(text)
    except (ValueError, OverflowError) as exc:
        raise ValueError(f"{label} must be a valid number.") from exc


def _default_values(params: dict) -> dict:
    values = {key: float(params[param]) for key, (_, param, *_r) in _FIELDS.items()}
    values["name"] = "Duqm baseline"
    return values


def _record_values(record: dict) -> dict:
    capacity = float(record["storage_capacity_kg"])
    return dict(name=record["scenario_name"], pv=float(record["pv_capacity_mw"]),
                wind=float(record["wind_capacity_mw"]), elz=float(record["electrolyzer_mw"]),
                minload=float(record["min_load_pct"]), sec=float(record["kwh_per_kg"]), storage=capacity,
                minpct=float(record["min_storage_kg"]) / capacity * 100,
                initpct=float(record["initial_storage_kg"]) / capacity * 100,
                demand=float(record["daily_demand_kg"]))


def _apply_template(saved: dict, params: dict) -> None:
    choice = st.session_state.get("sim_template")
    _fill_form(_record_values(saved[choice]) if choice in saved else _default_values(params))


def _scenario_form(service: ScenarioService, user_id: int, location_id: int, forecasts: list,
                   saved: dict, params: dict) -> None:
    _section("1 · Configure scenario", "saving never runs a simulation")
    if "sim_f_pv" not in st.session_state:
        _fill_form(_default_values(params))
    # Normalize prior widget state too, including sessions surviving an upgrade
    # from locale-sensitive number inputs to plain text inputs.
    for key in _FIELDS:
        state_key = f"sim_f_{key}"
        if not isinstance(st.session_state.get(state_key), str):
            st.session_state[state_key] = _format_input(key, st.session_state.get(state_key, 0))
        else:
            normalized = _westernize_numeric_text(st.session_state[state_key])
            try:
                st.session_state[state_key] = _format_input(key, float(normalized))
            except (ValueError, OverflowError):
                st.session_state[state_key] = normalized
    template_options = [0] + list(saved)
    st.selectbox("Start from", template_options, key="sim_template",
                 format_func=lambda i: "System default parameters" if i == 0 else
                 f"Saved scenario {i} · {saved[i]['scenario_name']}",
                 on_change=_apply_template, args=(saved, params),
                 help="Loading a template fills the form. Saving always creates a new scenario record.")
    forecast_ids = [int(f["forecast_run_id"]) for f in forecasts]
    by_id = {int(f["forecast_run_id"]): f for f in forecasts}
    with st.form("scenario_form", border=True):
        st.text_input("Scenario name", key="sim_f_name", max_chars=80)
        left, right = st.columns(2, gap="large")
        for col, keys in ((left, ("pv", "wind", "elz", "minload", "sec")),
                          (right, ("storage", "minpct", "initpct", "demand"))):
            with col:
                for key in keys:
                    label, _, _, _, _fmt = _FIELDS[key]
                    st.text_input(label, key=f"sim_f_{key}", max_chars=32)
        with right:
            current = st.session_state.get(_FORECAST)
            forecast_id = st.selectbox(
                "Forecast to validate against (same location)", forecast_ids,
                index=forecast_ids.index(current) if current in forecast_ids else 0,
                format_func=lambda i: _forecast_label(by_id[i]))
        try:
            capacity = _parse_numeric_input("storage")
            minimum = capacity * _parse_numeric_input("minpct") / 100
            initial = capacity * _parse_numeric_input("initpct") / 100
            st.caption(f"Storage percentages convert to kg for saving: minimum "
                       f"{display_value(minimum, 2)} kg, initial {display_value(initial, 2)} kg.")
        except ValueError:
            st.caption("Enter numeric values using Western digits and a decimal point.")
        submitted = st.form_submit_button(
            "Save as new scenario", type="primary", icon=":material/save:",
            on_click=_normalize_form_inputs)
    if not submitted:
        return
    s = st.session_state
    try:
        numbers = {key: _parse_numeric_input(key) for key in _FIELDS}
    except ValueError as exc:
        st.error(str(exc))
        return
    ok, scenario = _call("Scenario validation", Scenario.from_percentages,
                         scenario_name=s["sim_f_name"], pv_capacity_mw=numbers["pv"],
                         wind_capacity_mw=numbers["wind"], electrolyzer_mw=numbers["elz"],
                         min_load_pct=numbers["minload"], kwh_per_kg=numbers["sec"],
                         storage_capacity_kg=numbers["storage"], daily_demand_kg=numbers["demand"],
                         min_storage_pct=numbers["minpct"], initial_storage_pct=numbers["initpct"])
    if not ok:
        return
    ok, scenario_id = _call("Saving the scenario", service.save, scenario, location_id, user_id,
                            _token("save"), forecast_id)
    if ok:
        _rotate("save")
        st.session_state[_SCENARIO] = scenario_id
        st.session_state[_FORECAST] = forecast_id
        st.session_state[_FLASH] = f"Scenario {scenario_id} saved. It has not been run yet."
        st.rerun()


def _run_panel(engine: SimulationEngine, user_id: int, forecasts: list, saved: dict) -> None:
    _section("2 · Run a saved scenario", "explicit action only")
    if not saved:
        empty_state("No saved scenarios for this location yet. Save the form above, then run it here.")
        return
    by_id = {int(f["forecast_run_id"]): f for f in forecasts}
    left, right = st.columns(2, gap="large")
    with left:
        scenario_id = _pick("Saved scenario", list(saved), _SCENARIO,
                            lambda i: f"Scenario {i} · {saved[i]['scenario_name']}")
    with right:
        forecast_id = _pick("Saved forecast", list(by_id), _FORECAST, lambda i: _forecast_label(by_id[i]))
    record = saved[scenario_id]
    st.caption("The run uses ONLY the saved inputs below for scenario "
               f"{scenario_id} and forecast run {forecast_id}. Unsaved form edits are ignored; "
               "dispatch recomputes power from the forecast's stored capacity factors.")
    forecast = by_id[forecast_id]
    inputs_table(record, [("Forecast run", forecast_id, ""),
                          ("Forecast window", f"{friendly_datetime(forecast['start_time'])} to "
                           f"{friendly_datetime(_forecast_end(forecast['start_time'], forecast['horizon_days']))}",
                           "LST")])
    if st.button("Run simulation", type="primary", icon=":material/play_arrow:"):
        with st.spinner("Running hourly dispatch and saving results..."):
            ok, run_id = _call("Simulation", engine.run, scenario_id, forecast_id, user_id, _token("run"))
        if ok:
            _rotate("run")
            st.session_state[_SELECTED] = run_id
            st.session_state[_FLASH] = f"Simulation run {run_id} saved with its hourly steps and recommendations."
            st.rerun()


def _results(engine: SimulationEngine, user_id: int) -> None:
    _section("3 · Saved results")
    ok, runs = _call("Loading saved runs", engine.history, user_id)
    if not ok:
        if st.button("Retry", key="sim_retry_runs"):
            st.rerun()
        return
    if not runs:
        empty_state("No saved simulation runs yet. Results appear here after you run a saved scenario.")
        return
    by_id = {int(r["run_id"]): r for r in runs}
    if st.session_state.get(_SELECTED) not in by_id:
        st.session_state[_SELECTED] = next(iter(by_id))  # newest
    run_id = _pick("Saved simulation run", list(by_id), _SELECTED, lambda i: run_label(by_id[i]))
    ok, report = _call("Loading the run", engine.report, run_id, user_id)
    if ok:
        render_run_details(report)


def _delete_saved_scenario(service: ScenarioService, user_id: int, saved: dict) -> None:
    if not saved:
        return
    with st.expander("Delete a saved scenario"):
        scenario_id = _pick(
            "Scenario to delete",
            list(saved),
            "sim_delete_scenario_target",
            lambda i: f"Scenario {i} · {saved[i]['scenario_name']}",
        )
        st.caption("Only scenarios with no saved simulation runs can be deleted.")
        if st.button("Delete scenario", key="sim_delete_scenario_request"):
            st.session_state["sim_delete_scenario_confirm_id"] = int(scenario_id)

        pending_id = st.session_state.get("sim_delete_scenario_confirm_id")
        pending = saved.get(int(pending_id)) if pending_id is not None else None
        if pending is None:
            st.session_state.pop("sim_delete_scenario_confirm_id", None)
            return

        st.warning(f"Are you sure? This cannot be undone. Delete {pending['scenario_name']}?")
        confirm_col, cancel_col = st.columns(2)
        with confirm_col:
            if st.button("Confirm deletion", type="primary", key="sim_delete_scenario_confirm"):
                ok, deleted_id = _call(
                    "Scenario deletion",
                    service.delete,
                    int(pending_id),
                    user_id,
                    _token("delete_scenario"),
                )
                st.session_state.pop("sim_delete_scenario_confirm_id", None)
                if ok:
                    _rotate("delete_scenario")
                    st.session_state.pop("sim_delete_scenario_target", None)
                    if st.session_state.get(_SCENARIO) == deleted_id:
                        st.session_state.pop(_SCENARIO, None)
                    if st.session_state.get("sim_template") == deleted_id:
                        st.session_state.pop("sim_template", None)
                    st.session_state[_FLASH] = f"Deleted scenario {deleted_id}."
                    st.rerun()
        with cancel_col:
            if st.button("Cancel", key="sim_delete_scenario_cancel"):
                st.session_state.pop("sim_delete_scenario_confirm_id", None)
                st.rerun()


def _locations(database) -> Optional[list]:
    ok, rows = _call("Reading locations", database.query,
                     "SELECT location_id,name FROM LOCATION ORDER BY name")
    return rows if ok else None


def render_simulation_page(database, user) -> None:
    page_header("Simulation", "Size a Duqm hydrogen plant against a saved NASA-based forecast.", icon="H2")
    flash = st.session_state.pop(_FLASH, None)
    if flash:
        st.success(flash)
    opened = st.session_state.pop("sim_open_run", None)
    if opened is not None:
        st.session_state[_SELECTED] = opened
    service, engine = ScenarioService(database), SimulationEngine(database)
    locations = _locations(database)
    if locations is None:
        return
    if not locations:
        empty_state("No stored locations exist. Seed the database first.")
        return
    names = {int(r["location_id"]): r["name"] for r in locations}
    location_id = _pick("Site location", list(names), "sim_location_id", lambda i: names[i])
    ok, all_forecasts = _call("Loading forecasts", engine.history, user.user_id, forecasts=True)
    ok2, scenarios = _call("Loading scenarios", service.list, user.user_id, location_id)
    if not (ok and ok2):
        return
    forecasts = [f for f in all_forecasts if int(f["location_id"]) == location_id
                 and 1 <= int(f["horizon_days"]) <= 7]
    saved = {int(r["scenario_id"]): r for r in scenarios}
    if not forecasts:
        empty_state("No saved forecast exists for this location. Simulations run only on saved forecasts; "
                    "none is generated automatically.")
        st.page_link("pages/forecast.py", label="Generate a forecast on the Forecast page",
                     icon=":material/arrow_forward:")
    else:
        valid_defaults, params = _call("Reading scenario defaults", _defaults, database)
        if valid_defaults:
            _scenario_form(service, user.user_id, location_id, forecasts, saved, params)
        _run_panel(engine, user.user_id, forecasts, saved)
    _delete_saved_scenario(service, user.user_id, saved)
    _results(engine, user.user_id)


# ---------- compare page ----------

def render_compare_page(database, user) -> None:
    page_header("Compare Scenarios", "Two to four saved runs, side by side. Nothing is re-run.", icon="CS")
    engine = SimulationEngine(database)
    ok, runs = _call("Loading saved runs", engine.history, user.user_id)
    if not ok:
        return
    if len(runs) < 2:
        empty_state("At least two saved simulation runs are needed to compare. Run scenarios on the "
                    "Simulation page first.")
        st.page_link("pages/simulation.py", label="Open Simulation", icon=":material/arrow_forward:")
        return
    by_id = {int(r["run_id"]): r for r in runs}
    previous = [i for i in st.session_state.get("cmp_run_ids", list(by_id)[:2]) if i in by_id]
    chosen = st.multiselect("Saved runs (2–4)", list(by_id), default=previous, max_selections=4,
                            format_func=lambda i: run_label(by_id[i]))
    st.session_state["cmp_run_ids"] = chosen
    if len(chosen) < 2:
        st.info("Select at least two saved runs.")
        return
    ok, reports = _call("Comparison", engine.compare, chosen, user.user_id)
    if not ok:
        return
    labels = [f"Run {r['run']['run_id']}" for r in reports]
    st.caption(" · ".join(f"Run {r['run']['run_id']} = {r['run']['scenario_name']}" for r in reports))
    windows = {(r["run"]["start_time"], r["run"]["horizon_days"]) for r in reports}
    horizons = {r["run"]["horizon_days"] for r in reports}
    if len(windows) > 1:
        st.warning(("Horizons differ" if len(horizons) > 1 else "Forecast date ranges differ") +
                   ". Totals cover each run's own period and are not resampled or normalised; "
                   "compare totals with care.")
    _section("Key results")
    rows = {}
    for label, r in zip(labels, reports):
        run, k = r["run"], r["kpis"]
        end = _forecast_end(run["start_time"], run["horizon_days"])
        rows[label] = {
            "Location": run["location_name"], "Forecast run": run["forecast_run_id"],
            "Period (LST)": f"{friendly_datetime(run['start_time'])} to {friendly_datetime(end)}",
            "Horizon (days)": run["horizon_days"],
            "Total H2 (kg)": display_value(k["total_h2_kg"], 1),
            "Utilization (%)": display_value(k["utilization_pct"], 1),
            "Unmet demand (kg)": display_value(k["unmet_demand_kg"], 1),
            "Curtailed (MWh)": display_value(k["curtailed_mwh"], 1),
            "Curtailment (% of available)": display_value(k["curtailment_pct"], 1),
            "Storage full (% of hours)": display_value(k["storage_full_pct"], 1),
            "Recommendations": len(r["recommendations"]) or "Within thresholds",
        }
    st.dataframe(pd.DataFrame(rows).astype(str), use_container_width=True)
    for fig in compare_bars_figures(reports, labels):
        _plot(fig)
    _plot(compare_storage_figure(reports, labels))
    st.caption("Each storage line is plotted on its own saved LST timestamps; no alignment or resampling.")
    _section("Saved inputs")
    inputs = {label: {lbl + f" ({unit})": display_value(r["run"][key], 2) for key, lbl, unit in _INPUT_ROWS}
              for label, r in zip(labels, reports)}
    st.dataframe(pd.DataFrame(inputs).astype(str), use_container_width=True)


# ---------- history page ----------

def _filters(frame: pd.DataFrame, prefix: str, search_col: Optional[str] = None) -> pd.DataFrame:
    cols = st.columns(3 if search_col else 2)
    with cols[0]:
        locs = st.multiselect("Location", sorted(frame["location_name"].unique()), key=f"{prefix}_loc")
    with cols[1]:
        users = st.multiselect("User", sorted(frame["username"].unique()), key=f"{prefix}_user")
    text = ""
    if search_col:
        with cols[2]:
            text = st.text_input("Scenario name contains", key=f"{prefix}_q")
    if locs:
        frame = frame[frame["location_name"].isin(locs)]
    if users:
        frame = frame[frame["username"].isin(users)]
    if text.strip():
        frame = frame[frame[search_col].str.contains(text.strip(), case=False, regex=False)]
    return frame


def _simulation_history(engine: SimulationEngine, user) -> None:
    ok, runs = _call("Loading simulation history", engine.history, user.user_id)
    if not ok:
        return
    if not runs:
        empty_state("No simulation runs have been saved yet.")
        return
    frame = _filters(pd.DataFrame(runs), "hist_sim", "scenario_name")
    st.caption(f"{len(frame)} of {len(runs)} runs · newest first · run time UTC, forecast start LST")
    if frame.empty:
        empty_state("No runs match these filters.")
        return
    table = pd.DataFrame({
        "Run": frame["run_id"], "Saved (UTC)": frame["run_at"].map(lambda v: friendly_datetime(v, "UTC")),
        "Scenario": frame["scenario_name"], "Location": frame["location_name"], "User": frame["username"],
        "Forecast run": frame["forecast_run_id"], "Forecast start (LST)": frame["start_time"].map(friendly_datetime),
        "Horizon (days)": frame["horizon_days"], "Total H2 (kg)": frame["total_h2_kg"],
        "Utilization (%)": frame["utilization_pct"], "Unmet (kg)": frame["unmet_demand_kg"]})
    shown = display_table(table, 1)
    for column in ("Run", "Forecast run", "Horizon (days)"):
        shown[column] = table[column].map(lambda value: display_value(value, 0))
    st.dataframe(shown, hide_index=True, use_container_width=True)
    ids = [None] + [int(i) for i in frame["run_id"]]
    labels = {int(r["run_id"]): run_label(r) for r in runs}
    choice = st.selectbox("Inspect a saved run", ids, key="hist_sim_inspect",
                          format_func=lambda i: "Choose a run" if i is None else labels[i])
    if choice is None:
        return
    if user.can_access("simulation"):
        if st.button("Open on Simulation page", icon=":material/open_in_new:"):
            st.session_state["sim_open_run"] = choice
            st.switch_page("pages/simulation.py")
    ok, report = _call("Loading the run", engine.report, choice, user.user_id)
    if ok:
        with st.container(border=True):
            render_run_details(report, steps_height=260)


def _forecast_history(engine: SimulationEngine, user) -> None:
    ok, runs = _call("Loading forecast history", engine.history, user.user_id, forecasts=True)
    if not ok:
        return
    if not runs:
        empty_state("No forecasts have been saved yet.")
        return
    frame = _filters(pd.DataFrame(runs), "hist_fc")
    st.caption(f"{len(frame)} of {len(runs)} forecasts · newest first")
    if frame.empty:
        empty_state("No forecasts match these filters.")
        return
    table = pd.DataFrame({
        "Forecast run": frame["forecast_run_id"],
        "Created (UTC)": frame["created_at"].map(lambda v: friendly_datetime(v, "UTC")),
        "Location": frame["location_name"], "User": frame["username"],
        "Start (LST)": frame["start_time"].map(friendly_datetime), "Horizon (days)": frame["horizon_days"]})
    st.dataframe(display_table(table, 0), hide_index=True, use_container_width=True)
    by_id = {int(r["forecast_run_id"]): r for r in runs}
    choice = st.selectbox("Inspect forecast request", [None] + [int(i) for i in frame["forecast_run_id"]],
                          key="hist_fc_inspect",
                          format_func=lambda i: "Choose a forecast" if i is None else _forecast_label(by_id[i]))
    if choice is None:
        return
    row = by_id[choice]
    meta = [("Forecast run ID", row["forecast_run_id"]), ("Location", row["location_name"]),
            ("Requested by", row["username"]), ("Created", friendly_datetime(row.get("created_at"), "UTC")),
            ("Start", friendly_datetime(row["start_time"])),
            ("End", friendly_datetime(_forecast_end(row["start_time"], row["horizon_days"]))),
            ("Horizon", f"{row['horizon_days']} days ({int(row['horizon_days']) * 24} hours)")]
    st.dataframe(pd.DataFrame(meta, columns=["Field", "Value"]).astype(str), hide_index=True,
                 use_container_width=True)


def render_history_page(database, user) -> None:
    page_header("History", "Saved forecasts and simulation runs, newest first. Read-only.", icon="HS")
    st.info(
        "Saved simulation runs, hourly results, recommendations, and forecasts are retained as the audit trail "
        "and cannot be deleted."
    )
    engine = SimulationEngine(database)
    sims, forecasts = st.tabs(["Simulation runs", "Forecast runs"])
    with sims:
        _simulation_history(engine, user)
    with forecasts:
        _forecast_history(engine, user)
