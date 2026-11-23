"""UC12 saved-run exports; every test uses the isolated test database."""
from csv import reader
from datetime import datetime, timezone
from io import StringIO
import re

import pytest
from streamlit.testing.v1 import AppTest

from src.config import ROOT
from src.db import DatabaseManager
from src.domain import Scenario
from src import report_generator
from src.report_generator import ReportGenerator
from src.scenario_service import ScenarioService
from src.simulation_engine import SimulationEngine
from src.ui.formatting import display_value, friendly_datetime
from tests.test_phase4 import forecast_fixture


@pytest.fixture
def isolated(database, monkeypatch):
    original = DatabaseManager.__init__

    def initialize(self, db_path=None):
        original(self, db_path if db_path is not None else database.db_path)

    monkeypatch.setattr(DatabaseManager, "__init__", initialize)
    return database


def saved_run(database) -> int:
    forecast_id = forecast_fixture(database)
    scenario = Scenario("UC12 test scenario", 100., 100., 50., 10., 52.,
                        20000., 2000., 10000., 8000.)
    scenario_id = ScenarioService(database).save(scenario, 1, 2, "uc12-save", forecast_id)
    return SimulationEngine(database).run(scenario_id, forecast_id, 2, "uc12-run")


def _app_page(user_id: int) -> AppTest:
    app = AppTest.from_file(ROOT / "app.py", default_timeout=30)
    app.session_state["user_id"] = user_id
    app.session_state["last_activity"] = datetime.now(timezone.utc).isoformat()
    app.run()
    return app.switch_page("pages/reports.py").run()


def test_tc12_csv_contains_run_header_and_matches_saved_hourly_rows(isolated, record_property):
    run_id = saved_run(isolated)
    generator = ReportGenerator(isolated)
    report = generator.saved_run(run_id, 2)
    output = generator.to_csv(report).decode("utf-8")
    rows = list(reader(StringIO(output)))

    assert rows[0] == ["Green Hydrogen Planner", "Simulation report"]
    assert ["Run ID", str(run_id)] in rows
    assert ["Scenario", "UC12 test scenario"] in rows
    assert ["Location", "Duqm"] in rows
    assert any(row[:1] == ["Forecast period (LST)"] for row in rows)
    assert any(row[:1] == ["Run date (UTC)"] for row in rows)

    kpi_section = rows.index(["Key performance indicators"])
    assert rows[kpi_section + 1] == ["Field", "Saved value", "Unit"]
    for key, label, decimals, unit in (
        ("total_h2_kg", "Total hydrogen", 1, "kg"),
        ("utilization_pct", "Electrolyzer utilization", 1, "%"),
        ("curtailed_mwh", "Curtailed energy", 1, "MWh"),
        ("storage_full_pct", "Storage full", 1, "% of hours"),
    ):
        assert [label, display_value(report["kpis"][key], decimals), unit] in rows

    steps_section = rows.index(["Hourly simulation steps"])
    assert rows[steps_section + 1] == [
        "Time (LST)", "Available (MW)", "Electrolyzer (MW)", "H2 produced (kg)",
        "Storage (kg)", "Demand met (kg)", "Unmet (kg)", "Curtailed (MWh)",
    ]
    exported_steps = rows[steps_section + 2:]
    assert len(exported_steps) == len(report["steps"]) == 24
    for exported, step in zip(exported_steps, report["steps"].to_dict("records")):
        assert exported == [
            friendly_datetime(step["step_time"]),
            *(display_value(step[key], 3) for key in (
                "available_mw", "electrolyzer_mw", "h2_produced_kg", "storage_level_kg",
                "demand_met_kg", "unmet_kg", "curtailed_mwh",
            )),
        ]
    assert len(isolated.query("SELECT * FROM SIMULATION_RUN")) == 1
    record_property("TC12_actual", f"CSV export contains saved run {run_id} and {len(exported_steps)} matching hourly steps.")


def test_tc12_pdf_has_cover_tables_page_numbers_and_two_embedded_charts(isolated, record_property):
    run_id = saved_run(isolated)
    generator = ReportGenerator(isolated)
    report = generator.saved_run(run_id, 2)
    output = generator.to_pdf(report)

    assert output.startswith(b"%PDF-")
    assert len(output) > 30000
    assert len(re.findall(rb"/Type\s*/Page\b", output)) == 3
    assert len(re.findall(rb"/Subtype\s*/Image", output)) >= 2
    assert len(re.findall(rb"/Width\s+2420\b", output)) >= 2
    assert len(re.findall(rb"/Height\s+1430\b", output)) >= 2
    assert generator.filename(report, "pdf") == f"duqm_simulation_run_{run_id}.pdf"
    record_property(
        "TC12_actual",
        f"PDF export contains 3 pages, at least 2 embedded charts and saved run {run_id}.",
    )
    with pytest.raises(ValueError, match="CSV or PDF"):
        generator.filename(report, "html")


def test_pdf_page_two_summary_uses_saved_kpis_and_recommendation_count(isolated):
    report = ReportGenerator(isolated).saved_run(saved_run(isolated), 2)
    text = report_generator._automatic_summary(report)
    assert "Saved run summary:" in text
    assert f"{display_value(report['kpis']['total_h2_kg'], 1)} kg hydrogen produced" in text
    assert f"{display_value(report['kpis']['utilization_pct'], 1)}% electrolyzer utilisation" in text
    assert f"{display_value(report['kpis']['unmet_demand_kg'], 1)} kg unmet demand" in text
    assert f"{display_value(report['kpis']['curtailed_mwh'], 1)} MWh curtailed" in text
    count = len(report["recommendations"])
    assert f"{count} recommendation" in text


def test_pdf_chart_assets_have_large_axes_without_duplicate_titles(isolated, monkeypatch):
    import matplotlib.pyplot as plt
    from reportlab.lib.units import inch

    report = ReportGenerator(isolated).saved_run(saved_run(isolated), 2)
    original_subplots = plt.subplots
    captured = []

    def capture_subplots(*args, **kwargs):
        figure, axis = original_subplots(*args, **kwargs)
        captured.append((figure, axis))
        return figure, axis

    monkeypatch.setattr(plt, "subplots", capture_subplots)
    image, _caption = report_generator._chart_image(report, "power")
    figure, axis = captured[0]
    assert figure._suptitle is None
    assert axis.xaxis.label.get_size() == 13
    assert axis.yaxis.label.get_size() == 13
    assert axis.get_xticklabels()[0].get_size() == 12
    assert image.drawWidth == pytest.approx(7.08 * inch)
    assert image.drawHeight > 4.1 * inch


@pytest.mark.parametrize("user_id", [1, 2, 3])
def test_tc12_reports_page_available_and_shows_download_buttons(isolated, user_id, record_property):
    run_id = saved_run(isolated)
    app = _app_page(user_id)
    assert not app.exception and not app.error
    select = next(item for item in app.selectbox if item.label == "Choose a saved simulation run")
    select.select(run_id).run()
    assert not app.exception and not app.error
    assert {item.label for item in app.download_button} == {"Export PDF", "Export CSV"}
    record_property("TC12_actual", "Reports page showed Export PDF and Export CSV actions for the saved run.")
    assert not isolated.query("SELECT * FROM SIMULATION_RUN WHERE run_id != ?", (run_id,))
    assert len(isolated.query("SELECT * FROM SIMULATION_STEP WHERE run_id=?", (run_id,))) == 24

