"""Reports-page presentation for authorized, read-only simulation exports."""
from __future__ import annotations

import logging

import pandas as pd
import streamlit as st

from src.auth import User
from src.db import DatabaseManager
from src.report_generator import ReportGenerator
from src.ui.formatting import friendly_datetime
from src.ui.simulation_pages import inputs_table, kpi_grid, provenance, recommendation_cards
from src.ui.theme import empty_state, page_header

_LOG = logging.getLogger("hydrogen.ui")
_SELECTION = "reports_selected_run_id"


def _run_label(run: dict) -> str:
    start = friendly_datetime(run["start_time"])
    end = friendly_datetime(pd.Timestamp(run["start_time"])
                           + pd.Timedelta(hours=int(run["horizon_days"]) * 24 - 1))
    saved = friendly_datetime(run["run_at"], "UTC")
    return f"Run {run['run_id']} · {run['scenario_name']} · {start} to {end} · saved {saved}"


def _load_report(generator: ReportGenerator, run_id: int, user_id: int) -> dict | None:
    try:
        return generator.saved_run(run_id, user_id)
    except ValueError as exc:
        st.error(str(exc))
    except Exception as exc:  # noqa: BLE001 - never expose internals in the UI
        _LOG.error("Report data load failed (%s)", type(exc).__name__)
        st.error("The saved run could not be loaded. Please try again or contact the administrator.")
    return None


def _render_selected_report(generator: ReportGenerator, report: dict) -> None:
    run = report["run"]
    st.caption(
        "Exports use only the saved scenario, hourly steps, KPIs and recommendation messages. "
        "No simulation is rerun; step times are LST and the run timestamp is UTC."
    )
    provenance(run)

    pdf_column, csv_column = st.columns(2)
    with pdf_column:
        st.download_button(
            "Export PDF",
            data=lambda: generator.to_pdf(report),
            file_name=generator.filename(report, "pdf"),
            mime="application/pdf",
            key=f"report_pdf_{run['run_id']}",
            type="primary",
            use_container_width=True,
            help="Title page, saved inputs, KPIs, recommendations and two charts.",
        )
    with csv_column:
        st.download_button(
            "Export CSV",
            data=lambda: generator.to_csv(report),
            file_name=generator.filename(report, "csv"),
            mime="text/csv",
            key=f"report_csv_{run['run_id']}",
            use_container_width=True,
            help="Run details and the saved hourly simulation steps.",
        )

    st.subheader("Key results")
    kpi_grid(report["kpis"])
    st.subheader("Saved scenario inputs")
    inputs_table(run)
    st.subheader("Recommendations")
    recommendation_cards(report["recommendations"])


def render_reports_page(database: DatabaseManager, user: User) -> None:
    """Let any authorized role export a selected run without mutating stored data."""
    page_header("Reports", "Export saved simulation results as PDF or CSV.", icon="RP")
    generator = ReportGenerator(database)
    try:
        runs = generator.available_runs(user.user_id)
    except Exception as exc:  # noqa: BLE001 - never expose internals in the UI
        _LOG.error("Report run list failed (%s)", type(exc).__name__)
        st.error("Saved runs could not be loaded. Please try again or contact the administrator.")
        return
    if not runs:
        empty_state("No saved simulation runs are available to export.")
        return

    by_id = {int(run["run_id"]): run for run in runs}
    choices = [None, *by_id]
    selected = st.selectbox(
        "Choose a saved simulation run",
        choices,
        key=_SELECTION,
        format_func=lambda run_id: "Select a run" if run_id is None else _run_label(by_id[run_id]),
    )
    if selected is None:
        st.info("Select a saved run to review its details and export the report.")
        return
    report = _load_report(generator, int(selected), user.user_id)
    if report is not None:
        _render_selected_report(generator, report)
