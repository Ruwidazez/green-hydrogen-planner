"""Phase 4 interactive components, isolated from the main SQLite database."""
from dataclasses import replace
from datetime import datetime, timezone
from uuid import uuid4

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from src.config import ROOT
from src.db import DatabaseManager
from src.domain import Scenario
from src.scenario_service import ScenarioService
from src.simulation_engine import SimulationEngine
from src.ui.simulation_charts import (
    compare_bars_figures, compare_storage_figure, daily_frame, daily_h2_demand_figure,
    demand_figure, power_flow_figure, storage_figure,
)
from tests.test_phase4 import forecast_fixture


@pytest.fixture
def isolated(database, monkeypatch):
    original = DatabaseManager.__init__
    def initialize(self, db_path=None):
        original(self, db_path if db_path is not None else database.db_path)
    monkeypatch.setattr(DatabaseManager, "__init__", initialize)
    return database


def page(name, user=2):
    # Register the actual router so empty-state links exercise real page targets.
    app = AppTest.from_file(ROOT / "app.py", default_timeout=20)
    app.session_state["user_id"] = user
    app.session_state["last_activity"] = datetime.now(timezone.utc).isoformat()
    app.run()
    return app.switch_page(f"pages/{name}.py").run() if name != "dashboard" else app


def button(app, label):
    return next(b for b in app.button if b.label == label)


def select(app, label):
    return next(b for b in app.selectbox if b.label == label)


def seed_runs(database, count=2, different_horizon=False):
    scenario = Scenario("Saved base", 100., 100., 50., 10., 52., 20000., 2000., 10000., 8000.)
    forecast = forecast_fixture(database)
    engine = SimulationEngine(database)
    ids = []
    for i in range(count):
        f = forecast_fixture(database, days=7, start="2025-02-01") if i and different_horizon else forecast
        sid = ScenarioService(database).save(replace(scenario, scenario_name=f"Saved option {i}"),
                                              1, 2, uuid4().hex, f)
        ids.append(engine.run(sid, f, 2, uuid4().hex))
    return ids


def test_tc08_tc09_form_save_run_and_reruns(isolated, record_property):
    forecast_fixture(isolated)
    app = page("simulation")
    assert not app.exception and not app.error
    assert not app.number_input
    next(n for n in app.text_input if n.label == "Electrolyzer capacity (MW)").set_value("0.00")
    button(app, "Save as new scenario").click().run()
    assert any("positive" in e.value for e in app.error)
    assert not isolated.query("SELECT * FROM SCENARIO")
    record_property("TC08_actual", "Zero electrolyzer capacity rejected; 0 scenarios and runs saved.")
    next(n for n in app.text_input if n.label == "Electrolyzer capacity (MW)").set_value("50.00")
    button(app, "Save as new scenario").click().run()
    assert not app.exception and not app.error
    assert any("has not been run" in s.value for s in app.success)
    assert len(isolated.query("SELECT * FROM SCENARIO")) == 1
    assert not isolated.query("SELECT * FROM SIMULATION_RUN")
    app.run()
    assert len(isolated.query("SELECT * FROM SCENARIO")) == 1
    button(app, "Run simulation").click().run()
    assert not app.exception and not app.error
    assert len(isolated.query("SELECT * FROM SIMULATION_RUN")) == 1
    assert len(isolated.query("SELECT * FROM SIMULATION_STEP")) == 24
    stored = isolated.query(
        "SELECT total_h2_kg,storage_full_pct FROM SIMULATION_RUN ORDER BY run_id DESC LIMIT 1"
    )[0]
    assert 0 <= stored["storage_full_pct"] <= 100
    levels = isolated.query(
        """SELECT min(storage_level_kg) AS lowest,max(storage_level_kg) AS highest
        FROM SIMULATION_STEP WHERE run_id=1"""
    )[0]
    assert 2000 <= levels["lowest"] <= levels["highest"] <= 20000
    record_property(
        "TC09_actual",
        f"1 run and 24 hourly steps saved; {stored['total_h2_kg']:.1f} kg H2; "
        f"storage-full {stored['storage_full_pct']:.1f}%.",
    )
    assert len(app.get("plotly_chart")) == 3
    app.run()
    assert len(isolated.query("SELECT * FROM SIMULATION_RUN")) == 1
    # New page/session defaults to latest saved run without any mutation.
    reopened = page("simulation")
    assert select(reopened, "Saved simulation run").value == 1
    assert len(reopened.get("plotly_chart")) == 3


def test_simulation_numeric_text_fields_stay_western_and_normalize_arabic_digits(isolated):
    forecast_fixture(isolated)
    app = page("simulation")
    assert not app.exception and not app.error
    fields = {item.label: item for item in app.text_input}
    assert fields["PV capacity (MW)"].value == "100.00"
    assert fields["Storage capacity (kg)"].value == "20,000.00"
    assert all(not any(char in value for char in "٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹")
               for item in fields.values() for value in [item.value])
    fields["Electrolyzer capacity (MW)"].set_value("٥٠٫٠٠")
    button(app, "Save as new scenario").click().run()
    assert not app.exception and not app.error
    assert isolated.query("SELECT electrolyzer_mw FROM SCENARIO")[0]["electrolyzer_mw"] == 50
    normalized = next(item for item in app.text_input if item.label == "Electrolyzer capacity (MW)")
    assert normalized.value == "50.00"
    assert not app.number_input


def test_invalid_numeric_text_is_rejected_without_saving(isolated):
    forecast_fixture(isolated)
    app = page("simulation")
    next(item for item in app.text_input if item.label == "Electrolyzer capacity (MW)") \
        .set_value("not-a-number")
    button(app, "Save as new scenario").click().run()
    assert any("Electrolyzer capacity (MW) must be a valid number." in error.value for error in app.error)
    assert not isolated.query("SELECT * FROM SCENARIO")


def test_save_changed_template_creates_new_inputs_and_keeps_old_run(isolated):
    run = seed_runs(isolated, 1)[0]
    app = page("simulation")
    select(app, "Start from").select(1).run()
    next(n for n in app.text_input if n.label == "Electrolyzer capacity (MW)").set_value("25.00")
    button(app, "Save as new scenario").click().run()
    assert not app.exception and not app.error
    assert len(isolated.query("SELECT * FROM SCENARIO")) == 2
    assert len(isolated.query("SELECT * FROM SIMULATION_RUN")) == 1
    assert SimulationEngine(isolated).report(run, 2)["run"]["electrolyzer_mw"] == 50
    assert select(app, "Saved scenario").value == 2
    button(app, "Run simulation").click().run()
    assert not app.exception and not app.error
    assert select(app, "Saved simulation run").value == 2
    select(app, "Saved simulation run").select(1).run()
    app.run()
    assert select(app, "Saved simulation run").value == 1
    assert len(isolated.query("SELECT * FROM SIMULATION_RUN")) == 2


def test_tc10_compare_has_unit_separated_figures_and_different_window_warning(isolated, record_property):
    seed_runs(isolated, different_horizon=True)
    app = page("compare")
    assert not app.exception and not app.error
    assert len(app.dataframe) == 2
    assert len(app.get("plotly_chart")) == 4
    record_property("TC10_actual", "2 saved runs compared in 4 charts and 2 result tables.")
    assert any("Horizons differ" in w.value and "not resampled" in w.value for w in app.warning)
    app.multiselect[0].set_value([1]).run()
    assert not app.exception and not app.error
    assert any("at least two" in i.value for i in app.info)
    assert not app.get("plotly_chart")


def test_tc21_viewer_inline_history_filters_and_no_mutating_actions(isolated, record_property):
    runs = seed_runs(isolated)
    app = page("history", 3)
    assert not app.exception and not app.error
    table = app.dataframe[0].value
    assert table["Run"].tolist() == ["2", "1"]
    record_property("TC21_actual", "Viewer history listed 2 saved runs newest first (Run 2, then Run 1).")
    assert table["Forecast run"].tolist() == ["1", "1"]
    assert table["Horizon (days)"].tolist() == ["1", "1"]
    select(app, "Inspect a saved run").select(runs[0]).run()
    assert not app.exception and not app.error
    assert len(app.get("plotly_chart")) == 3
    assert not [b for b in app.button if b.label != "Log out"]
    assert not app.main.get("page_link")  # no forbidden links in inline details
    select(app, "Inspect forecast request").select(1).run()
    assert not app.exception and not app.error
    app.text_input[0].set_value("does not match").run()
    assert any("No runs match" in m.value for m in app.markdown)
    assert len(isolated.query("SELECT * FROM SIMULATION_RUN")) == 2
    assert len(isolated.query("SELECT * FROM FORECAST_RUN")) == 1


def test_tc21_planner_history_page_lists_newest_first(isolated, record_property):
    seed_runs(isolated)
    app = page("history", 2)
    assert not app.exception and not app.error
    runs = app.dataframe[0].value["Run"].tolist()
    assert runs == ["2", "1"]
    record_property("TC21_actual", "Planner history listed 2 saved runs newest first (Run 2, then Run 1).")


def test_dashboard_real_simulation_and_forecast_provenance(isolated):
    seed_runs(isolated, 1)
    app = page("dashboard", 3)
    assert not app.exception and not app.error
    text = " ".join(m.value for m in app.markdown)
    assert "Simulation run" in text and "Forecast input" in text
    assert "Latest forecast" in text and "Latest simulation" in text
    assert "No simulation has been saved" not in text
    assert len(app.get("plotly_chart")) == 3  # forecast power, forecast H2, daily simulation


def test_empty_states_do_not_write_and_missing_defaults_fail_honestly(isolated):
    for name in ("simulation", "compare", "history"):
        app = page(name)
        assert not app.exception and not app.error
    assert not isolated.query("SELECT * FROM SCENARIO")
    assert not isolated.query("SELECT * FROM SIMULATION_RUN")
    forecast_fixture(isolated)
    isolated.execute("DELETE FROM SYSTEM_PARAMETER WHERE param_key='default_elz_mw'")
    app = page("simulation")
    assert not app.exception
    assert any("defaults are missing" in e.value for e in app.error)
    assert not any(b.label == "Save as new scenario" for b in app.button)


def test_no_triggered_rules_shows_approved_message_without_fake_rule(isolated):
    for key, value in (("r1_curtailment_pct", 100), ("r2_unmet_kg", 100000),
                       ("r3_min_utilization_pct", 0), ("r4_storage_full_pct", 100)):
        isolated.execute("UPDATE SYSTEM_PARAMETER SET param_value=? WHERE param_key=?", (value, key))
    seed_runs(isolated, 1)
    app = page("simulation")
    text = " ".join(m.value for m in app.markdown)
    assert "The scenario operates within all configured thresholds." in text
    assert not isolated.query("SELECT * FROM RECOMMENDATION")
    assert not app.exception and not app.error


def test_chart_builders_retain_saved_units_reference_levels_and_hourly_points(isolated):
    runs = seed_runs(isolated, different_horizon=True)
    reports = SimulationEngine(isolated).compare(runs, 2)
    r = reports[0]
    steps = r["steps"]
    power = power_flow_figure(steps)
    assert list(power.data[0].y) == list(steps.electrolyzer_mw)
    assert power.data[1].line.color == "#EF4444"
    storage = storage_figure(steps, 20000, 2000)
    assert list(storage.data[1].y) == [20000, 20000]
    assert list(storage.data[2].y) == [2000, 2000]
    assert len(demand_figure(steps).data[0].x) == 24
    daily = daily_frame(steps)
    assert daily.h2_produced_kg.sum() == pytest.approx(steps.h2_produced_kg.sum())
    assert daily_h2_demand_figure(steps).data[0].marker.color == "#10B981"
    bars = compare_bars_figures(reports, ["Run 1", "Run 2"])
    assert [b.layout.yaxis.title.text for b in bars] == ["Hydrogen (kg)", "Energy (MWh)", "Share (%)"]
    overlay = compare_storage_figure(reports, ["Run 1", "Run 2"])
    assert [len(trace.x) for trace in overlay.data] == [24, 168]
    assert pd.Timestamp(overlay.data[0].x[0]) != pd.Timestamp(overlay.data[1].x[0])


def test_tc25_simulation_page_confirms_deletion_of_unrun_scenario(isolated):
    forecast = forecast_fixture(isolated)
    scenario = Scenario("Unrun scenario", 100., 100., 50., 10., 52.,
                        20000., 2000., 10000., 8000.)
    scenario_id = ScenarioService(isolated).save(
        scenario, 1, 2, uuid4().hex, forecast
    )
    app = page("simulation")
    assert not app.exception and not app.error

    button(app, "Delete scenario").click().run()
    assert any("Are you sure? This cannot be undone." in item.value for item in app.warning)
    button(app, "Confirm deletion").click().run()
    assert not isolated.query("SELECT 1 FROM SCENARIO WHERE scenario_id=?", (scenario_id,))
    assert not app.exception and not app.error


def test_tc25_simulation_page_displays_audit_block_for_used_scenario(isolated):
    run_id = seed_runs(isolated, 1)[0]
    scenario_id = isolated.query(
        "SELECT scenario_id FROM SIMULATION_RUN WHERE run_id=?", (run_id,)
    )[0][0]
    app = page("simulation")
    button(app, "Delete scenario").click().run()
    button(app, "Confirm deletion").click().run()

    message = "This scenario has saved simulation runs and cannot be deleted, to keep the audit trail."
    assert any(message in item.value for item in app.error)
    assert isolated.query("SELECT 1 FROM SCENARIO WHERE scenario_id=?", (scenario_id,))
    assert isolated.query("SELECT 1 FROM SIMULATION_RUN WHERE run_id=?", (run_id,))
    assert not app.exception
