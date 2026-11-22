"""Shared Dashboard presentation and honest later-phase shells."""
from __future__ import annotations

import html
from typing import Any, Optional

import streamlit as st

from src.ui.formatting import friendly_datetime
from src.ui.theme import TAGLINE, empty_state, kpi_card, logo, page_header

_PLACEHOLDER_SCOPE: dict[str, list[str]] = {
    "import data": ["Import hourly NASA POWER or generic CSV weather records",
                "Inspect irradiance (W/m²), wind speed (m/s) and temperature (°C)",
                "Validate gaps and ranges; calculate solar and wind capacity factors"],
    "model training": ["Train Random Forest and Linear Regression for both capacity factors",
                       "Evaluate chronological test data using MAE, RMSE and R²",
                       "Activate the best model per target using measured RMSE"],
    "forecast": ["Forecast solar PV and wind power (MW) for 1–7 days",
                 "Estimate hourly hydrogen production (kg)",
                 "Export forecast series for simulation"],
    "simulation": ["Simulate electrolyzer hydrogen output (kg H2)",
                   "Model specific energy consumption (kWh/kg) and capacity factor",
                   "Run scenarios across plant sizing options"],
    "compare scenarios": ["Compare 2–4 saved runs using KPIs and storage levels"],
    "history": ["Browse saved forecast and simulation runs, newest first"],
    "reports": ["Export saved results, inputs and recommendations as PDF or CSV"],
    "system settings": ["Edit default parameters and recommendation thresholds",
                        "Create users and reset passwords",
                        "Back up the SQLite database and saved models"],
}


def _first(row: Any, key: str, idx: int) -> Any:
    """Extract a field from a dict-like, tuple-like or DataFrame row."""
    if row is None:
        return None
    try:
        return row[key]
    except (KeyError, TypeError, IndexError):
        pass
    try:
        return row[idx]
    except (KeyError, TypeError, IndexError):
        return None


class Dashboard:
    """Renders the authenticated page shells and the login form."""

    def __init__(self, database: Any, user: Optional[Any] = None) -> None:
        """Store database handle and current user."""
        self.database = database
        self.user = user

    def _dataset_summary(self) -> tuple[Optional[int], Any, Any, Optional[str]]:
        """Query real weather dataset coverage. Returns (count, start, end, error)."""
        try:
            result = self.database.query(
                "SELECT COUNT(*) AS count, MIN(record_time) AS start, MAX(record_time) AS end FROM WEATHER_DATA"
            )
        except Exception as exc:  # noqa: BLE001
            return None, None, None, str(exc)
        row: Any = result
        if hasattr(result, "iloc"):
            row = result.iloc[0] if len(result) else None
        elif isinstance(result, (list, tuple)) and result and not isinstance(result[0], (int, float)):
            row = result[0]
        count = _first(row, "count", 0)
        try:
            count = int(count) if count is not None else 0
        except (TypeError, ValueError):
            count = 0
        return count, _first(row, "start", 1), _first(row, "end", 2), None

    def show_home(self) -> None:
        """Render home overview with the actual weather dataset summary."""
        name = ""
        if self.user is not None:
            name = (self.user.get("username") if isinstance(self.user, dict)
                    else getattr(self.user, "username", str(self.user))) or ""
        page_header("Dashboard", f"Welcome{', ' + name if name else ''}. {TAGLINE}", icon="H2")

        count, start, end, error = self._dataset_summary()
        if error is not None:
            st.error("Weather dataset could not be read. Check the database connection and try again.")
            if st.button("Retry", type="primary"):
                st.rerun()
            return

        st.markdown("#### Weather dataset")
        c1, c2, c3 = st.columns(3)
        with c1:
            kpi_card("Records", count, "rows")
        with c2:
            kpi_card("Earliest record · LST", start)
        with c3:
            kpi_card("Latest record · LST", end)

        st.markdown("<div style='height:1rem'></div>", unsafe_allow_html=True)
        if not count:
            empty_state("No weather records loaded yet. Forecasts and hydrogen simulations "
                        "become available once site weather data is imported.")
        st.caption("Weather and forecast timestamps: NASA local solar time (LST). Audit timestamps: UTC.")
        self._latest_forecast()
        self._latest_simulation()

    def _latest_forecast(self) -> None:
        """Latest saved forecast, labelled separately from simulation provenance."""
        st.markdown("#### Latest forecast")
        from src.forecast_model import ForecastModel
        from src.ui.model_pages import _forecast_chart
        try:
            latest = self.database.query(
                """SELECT f.forecast_run_id,f.start_time,f.horizon_days,f.created_at,l.name,u.username
                FROM FORECAST_RUN f JOIN LOCATION l ON l.location_id=f.location_id
                JOIN USER u ON u.user_id=f.user_id ORDER BY f.forecast_run_id DESC LIMIT 1""")
            report = ForecastModel(self.database).forecast_report(latest[0]["forecast_run_id"]) if latest else None
        except Exception:  # noqa: BLE001
            st.error("The latest forecast could not be read. Try again shortly.")
            return
        if not latest:
            empty_state("No forecast has been saved yet. Planners and administrators can generate one "
                        "on the Forecast page.")
            return
        row = latest[0]
        st.caption(f"Forecast run {row['forecast_run_id']} · {row['name']} · starts "
                   f"{friendly_datetime(row['start_time'])} · {row['horizon_days']} days · by {row['username']} · "
                   f"created {friendly_datetime(row['created_at'], 'UTC')}")
        kpi_card("Forecast hydrogen · horizon total", report["data"]["h2_kg"].sum(), "kg",
                 delta="Production estimate before storage constraints", color="#10B981")
        st.caption("Power areas use current default capacities; the saved power line and hydrogen retain "
                   "original values. No parameter snapshots are stored under the approved schema.")
        _forecast_chart(report["data"], report["pv_mw"], report["wind_mw"])

    def _latest_simulation(self) -> None:
        """Latest saved simulation run: stored KPIs, daily H2 vs demand and stored advice."""
        st.markdown("#### Latest simulation")
        from src.simulation_engine import SimulationEngine
        from src.ui.simulation_charts import daily_h2_demand_figure
        from src.ui.simulation_pages import kpi_grid, provenance, recommendation_cards
        engine = SimulationEngine(self.database)
        user_id = getattr(self.user, "user_id", None)
        try:
            runs = engine.history(user_id)
            report = engine.report(runs[0]["run_id"], user_id) if runs else None
        except Exception:  # noqa: BLE001
            st.error("Saved simulation results could not be read. Try again shortly.")
            return
        if report is None:
            empty_state("No simulation has been saved yet. Utilisation, unmet demand, curtailment and "
                        "recommendations appear here after a planner runs a saved scenario.")
            return
        provenance(report["run"])
        kpi_grid(report["kpis"])
        st.plotly_chart(daily_h2_demand_figure(report["steps"]), use_container_width=True,
                        config={"displayModeBar": False, "displaylogo": False})
        st.markdown("##### Stored recommendations")
        recommendation_cards(report["recommendations"])

    def show_placeholder(self, title: str, phase: int) -> None:
        """Render an honest placeholder describing the scoped feature for a later phase."""
        page_header(title, f"Planned for Phase {phase}. Not yet available in this build.")
        scope = _PLACEHOLDER_SCOPE.get(title.strip().lower(), [])
        items = "".join(f"<li>{html.escape(s)}</li>" for s in scope) or \
            "<li>Scope for this module will be defined in the referenced phase.</li>"
        st.markdown(
            f'<div class="ghp-card"><span class="ghp-tag">Phase {phase}</span>'
            f"<h3 style='margin-top:.75rem'>Intended scope</h3><ul>{items}</ul></div>",
            unsafe_allow_html=True,
        )
        st.markdown("<div style='height:1rem'></div>", unsafe_allow_html=True)
        empty_state("No results are shown here until this module is implemented.")

    def show_login(self) -> tuple[str, str] | None:
        """Render centered sign-in form. Returns (username, password) on submit, else None."""
        _, mid, _ = st.columns([1, 1.4, 1])
        with mid:
            st.markdown(
                f'<div class="ghp-login-head">{logo(44)}<div class="tag">{html.escape(TAGLINE)}</div></div>',
                unsafe_allow_html=True,
            )
            with st.form("login_form", clear_on_submit=True):
                st.markdown("##### Sign in")
                username = st.text_input("Username", autocomplete="username")
                password = st.text_input("Password", type="password", autocomplete="current-password")
                submitted = st.form_submit_button("Sign in", type="primary", use_container_width=True)
            st.markdown('<div class="ghp-foot">Duqm Special Economic Zone, Oman</div>',
                        unsafe_allow_html=True)
        if submitted:
            return username.strip(), password
        return None
