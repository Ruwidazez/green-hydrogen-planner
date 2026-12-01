"""Phase 4 numerical, atomicity, authorization and history regressions.

All writes use the isolated database fixture. The real-year measurement is a
separate read-only benchmark, not a synthetic one-year FORECAST_RUN.
"""
from dataclasses import asdict, replace
from datetime import datetime
import sqlite3
from uuid import uuid4

import numpy as np
import pandas as pd
import pytest

from src.domain import Scenario
from src.storage import HydrogenStorage
from src.scenario_service import ScenarioService
from src.simulation_engine import SimulationEngine, dispatch
from src.recommendation_engine import RecommendationEngine, THRESHOLD_KEYS, WITHIN_THRESHOLDS
from src.ui.simulation_charts import RUN_COLORS


@pytest.fixture
def scenario():
    return Scenario("Base", 100., 100., 50., 10., 52., 20000., 2000., 10000., 8000.)


def forecast_fixture(database, *, location=1, days=1, start="2025-01-01", solar=.5, wind=.3):
    """Approved-schema test forecast, no fitting or production artifacts."""
    with database.connection() as connection:
        ids = []
        for target in ("solar_cf", "wind_cf"):
            ids.append(connection.execute(
                """INSERT INTO MODEL_RUN(location_id,user_id,target,algorithm,trained_at,mae,rmse,
                r2_score,is_active,model_path) VALUES (?,1,?,'Random Forest','2025-01-01T00:00:00+00:00',
                .1,.1,.8,0,'test-only.joblib')""", (location, target)).lastrowid)
        times = pd.date_range(start, periods=24 * days, freq="h")
        run = connection.execute(
            """INSERT INTO FORECAST_RUN(location_id,user_id,solar_model_id,wind_model_id,start_time,
            horizon_days,created_at) VALUES (?,2,?,?,?,?,?)""",
            (location, *ids, times[0].isoformat(), days, "2025-01-01T00:00:00+00:00")).lastrowid
        connection.executemany(
            """INSERT INTO FORECAST(forecast_run_id,forecast_time,solar_cf,wind_cf,available_mw,h2_kg)
            VALUES (?,?,?,?,?,?)""",
            # Intentionally wrong default power/hydrogen: dispatch MUST ignore these fields.
            [(run, t.isoformat(), solar, wind, 9999., 9999.) for t in times])
    return run


def save(database, scenario, forecast, action=None, user=2):
    return ScenarioService(database).save(scenario, 1, user, action or uuid4().hex, forecast)


def simulate(scenario, solar, wind=None):
    wind = np.zeros(len(solar)) if wind is None else np.array(wind, dtype=float)
    return dispatch(scenario, pd.date_range("2025-01-01", periods=len(solar), freq="h"),
                    np.array(solar, dtype=float), wind)


def test_tc08_finite_validation_and_percent_conversion(scenario):
    invalid = [
        {"scenario_name": " "}, {"electrolyzer_mw": 0}, {"pv_capacity_mw": -1}, {"wind_capacity_mw": 0},
        {"kwh_per_kg": 0}, {"storage_capacity_kg": 0}, {"min_load_pct": -1}, {"min_load_pct": 101},
        {"initial_storage_kg": 20001}, {"initial_storage_kg": 2000}, {"min_storage_kg": -1},
        {"daily_demand_kg": -1}, {"pv_capacity_mw": True}, {"min_load_pct": "10"},
    ]
    for key in asdict(scenario):
        if key != "scenario_name":
            invalid.extend([{key: float("nan")}, {key: float("inf")}, {key: float("-inf")}])
    for changes in invalid:
        with pytest.raises(ValueError):
            replace(scenario, **changes)
    values = asdict(scenario)
    del values["min_storage_kg"], values["initial_storage_kg"]
    converted = Scenario.from_percentages(**values, min_storage_pct=10, initial_storage_pct=50)
    assert converted == scenario
    for lo, initial in ((-1, 50), (0, 101), (10, 10), (0, float("nan")), (True, 50)):
        with pytest.raises(ValueError):
            Scenario.from_percentages(**values, min_storage_pct=lo, initial_storage_pct=initial)


def test_storage_protects_reserve_and_capacity():
    tank = HydrogenStorage(100., 10., 50.)
    assert tank.store(80) == 50
    assert tank.level_kg == 100
    assert tank.withdraw(200) == 90
    assert tank.level_kg == 10
    assert tank.withdraw(1) == 0
    for amount in (-1, float("nan"), float("inf"), True):
        with pytest.raises(ValueError):
            tank.store(amount)
        with pytest.raises(ValueError):
            tank.withdraw(amount)


def test_tc17_available_below_and_exact_minimum(scenario):
    s = replace(scenario, daily_demand_kg=0)
    steps = simulate(s, [.04999, .05])["steps"]
    assert steps["electrolyzer_mw"].tolist() == pytest.approx([0, 5])
    assert steps["curtailed_mwh"].tolist() == pytest.approx([4.999, 0])
    assert steps["h2_produced_kg"].iloc[1] == pytest.approx(5000 / 52)


def test_storage_limited_shutdown_and_exact_minimum_no_future_offtake_headroom(scenario):
    # At SEC50 a 5MW minimum needs exactly 100kg of headroom.
    for headroom, expected_power in ((99, 0), (100, 5), (101, 5.05)):
        s = replace(scenario, kwh_per_kg=50., initial_storage_kg=20000. - headroom,
                    daily_demand_kg=2400.)
        step = simulate(s, [.8])["steps"].iloc[0]
        assert step["electrolyzer_mw"] == pytest.approx(expected_power)
        assert step["storage_level_kg"] == pytest.approx(s.initial_storage_kg + expected_power * 20 - 100)
        assert step["curtailed_mwh"] == pytest.approx(80 - expected_power)
    s = replace(scenario, initial_storage_kg=20000., daily_demand_kg=2400.)
    step = simulate(s, [1.])["steps"].iloc[0]
    assert step["h2_produced_kg"] == 0
    assert step["demand_met_kg"] == 100
    assert step["storage_level_kg"] == 19900


def test_reserve_zero_generation_zero_demand_and_full_storage(scenario):
    s = replace(scenario, daily_demand_kg=240000.)
    result = simulate(s, [0, 0])
    assert result["steps"]["storage_level_kg"].tolist() == [2000, 2000]
    assert result["steps"]["demand_met_kg"].tolist() == [8000, 0]
    assert result["kpis"]["curtailment_pct"] == 0
    assert result["kpis"]["unmet_demand_kg"] == 12000
    result = simulate(replace(scenario, initial_storage_kg=20000., daily_demand_kg=0), [1., 1.])
    assert result["kpis"]["total_h2_kg"] == 0
    assert result["kpis"]["storage_full_pct"] == 100
    assert result["kpis"]["curtailment_pct"] == 100


def test_storage_full_counts_capacity_limited_hour_before_withdrawal_and_triggers_r4(scenario):
    # On 03 Jan, 300kg headroom limits 50MW production to 15.6MW/300kg.
    # The hourly 250kg demand immediately drops the end level below 99%.
    s = replace(scenario, initial_storage_kg=19700., daily_demand_kg=6000.)
    times = pd.date_range("2025-01-03", periods=1, freq="h")
    result = dispatch(s, times, np.array([.8]), np.array([0.]))
    step = result["steps"].iloc[0]
    assert step["electrolyzer_mw"] == pytest.approx(15.6)
    assert step["storage_level_kg"] == pytest.approx(19750.)
    assert step["storage_level_kg"] < .99 * s.storage_capacity_kg
    assert result["kpis"]["storage_full_pct"] == 100
    thresholds = dict(zip(THRESHOLD_KEYS, (10., 0., 40., 20.)))
    advice = RecommendationEngine.evaluate(result["kpis"], thresholds)
    assert "R4" in [item["category"] for item in advice]


def test_tc09_hourly_conservation_kpi_formula_randomized(scenario):
    rng = np.random.default_rng(51)
    for min_load, demand in ((0, 0), (10, 8000), (100, 50000)):
        s = replace(scenario, min_load_pct=min_load, daily_demand_kg=demand)
        result = simulate(s, rng.random(168), rng.random(168))
        steps, kpi = result["steps"], result["kpis"]
        np.testing.assert_allclose(steps.available_mw, steps.electrolyzer_mw + steps.curtailed_mwh, atol=1e-10)
        np.testing.assert_allclose(steps.h2_produced_kg, steps.electrolyzer_mw * 1000 / s.kwh_per_kg, atol=1e-10)
        np.testing.assert_allclose(steps.demand_met_kg + steps.unmet_kg, demand / 24, atol=1e-10)
        before = np.r_[s.initial_storage_kg, steps.storage_level_kg.to_numpy()[:-1]]
        np.testing.assert_allclose(steps.storage_level_kg - before,
                                   steps.h2_produced_kg - steps.demand_met_kg, atol=1e-9)
        assert (steps.storage_level_kg >= s.min_storage_kg).all()
        assert (steps.storage_level_kg <= s.storage_capacity_kg).all()
        assert (steps.h2_produced_kg <= s.storage_capacity_kg - before + 1e-9).all()
        assert kpi["total_h2_kg"] == pytest.approx(steps.h2_produced_kg.sum())
        assert kpi["utilization_pct"] == pytest.approx(steps.electrolyzer_mw.sum() / (s.electrolyzer_mw * 168) * 100)
        headroom_before = s.storage_capacity_kg - before
        potential = np.minimum(steps.available_mw.to_numpy(), s.electrolyzer_mw)
        potential = np.where(potential >= s.electrolyzer_mw * s.min_load_pct / 100, potential, 0)
        storage_limited_power = np.minimum(potential, headroom_before * s.kwh_per_kg / 1000)
        storage_limited = potential > storage_limited_power
        before_withdrawal = before + steps.h2_produced_kg.to_numpy()
        full_hour = storage_limited | (before_withdrawal >= .99 * s.storage_capacity_kg)
        assert kpi["storage_full_pct"] == pytest.approx(full_hour.mean() * 100)


def test_invalid_capacity_factors_timestamps_and_lengths(scenario):
    for solar in ([float("nan")], [-.1], [1.1], ["0.5"], [True]):
        with pytest.raises(ValueError):
            dispatch(scenario, ["2025-01-01"], solar, np.zeros(1))
    for times in ([], ["2025-01-01T00:30"], ["2025-01-01T00:00+00:00"],
                  ["2025-01-01", "2025-01-01"], ["2025-01-01", "2025-01-01T02:00"]):
        with pytest.raises(ValueError):
            dispatch(scenario, times, np.zeros(len(times)), np.zeros(len(times)))
    with pytest.raises(ValueError):
        dispatch(scenario, ["2025-01-01"], np.zeros(2), np.zeros(2))


def test_tc11_rule_boundaries_priority_and_correct_r4(record_property):
    thresholds = dict(zip(THRESHOLD_KEYS, (10., 0., 40., 20.)))
    kpi = dict(curtailment_pct=10., unmet_demand_kg=0., utilization_pct=40., storage_full_pct=20.)
    assert RecommendationEngine.evaluate(kpi, thresholds) == []
    active = dict(curtailment_pct=10.1, unmet_demand_kg=.1, utilization_pct=39.9, storage_full_pct=20.1)
    advice = RecommendationEngine.evaluate(active, thresholds)
    assert [r["category"] for r in advice] == ["R2", "R1", "R4", "R3"]
    assert [r["priority"] for r in advice] == ["high", "medium", "medium", "low"]
    assert "storage capacity or hydrogen demand (offtake)" in advice[2]["message"]
    assert "electrolyzer" not in advice[2]["message"]
    assert "10.1%" in advice[1]["message"] and "0.1 kg" in advice[0]["message"]
    assert "threshold 10.0%" in advice[1]["message"]
    record_property("TC11_actual", "R1 triggered at 10.1% versus 10.0%; priority Medium.")
    assert WITHIN_THRESHOLDS == "The scenario operates within all configured thresholds."
    for value in (float("nan"), float("inf"), -1, True, "5", 101):
        with pytest.raises(ValueError):
            RecommendationEngine.evaluate(kpi, {**thresholds, "r1_curtailment_pct": value})
    with pytest.raises(ValueError):
        RecommendationEngine.evaluate(kpi, {})


def test_recommendation_values_are_readable_and_western_digits():
    thresholds = dict(zip(THRESHOLD_KEYS, (20., 0., 40., 20.)))
    kpis = dict(curtailment_pct=25.9716, unmet_demand_kg=12567.891,
                utilization_pct=39.4, storage_full_pct=0.)
    messages = {r["category"]: r["message"] for r in RecommendationEngine.evaluate(kpis, thresholds)}
    assert "26.0%" in messages["R1"] and "25.9716" not in messages["R1"]
    assert "12,567.9 kg" in messages["R2"]
    assert "39.4%" in messages["R3"]


def test_compare_run_palette_is_distinct_from_energy_semantics():
    energy_colors = {"#F59E0B", "#0EA5E9", "#10B981", "#EF4444", "#6366F1"}
    assert len(RUN_COLORS) >= 4
    assert len(set(RUN_COLORS)) == len(RUN_COLORS)
    assert not energy_colors.intersection(RUN_COLORS)


def test_atomic_save_run_replay_stored_messages_and_threshold_changes(database, scenario):
    forecast = forecast_fixture(database)
    scenario_id = save(database, scenario, forecast, action="save")
    assert save(database, scenario, forecast, action="save") == scenario_id
    assert not database.query("SELECT * FROM SIMULATION_RUN")
    engine = SimulationEngine(database)
    run = engine.run(scenario_id, forecast, 2, "run")
    assert engine.run(scenario_id, forecast, 2, "run") == run
    assert len(engine.history(2)) == 1
    report = engine.report(run, 3)
    assert len(report["steps"]) == 24
    assert report["steps"]["available_mw"].iloc[0] == 80  # NOT 9999 saved forecast default power
    assert report["kpis"]["total_h2_kg"] != 9999 * 24
    assert datetime.fromisoformat(report["run"]["run_at"]).utcoffset().total_seconds() == 0
    assert report["recommendations"]
    database.execute("UPDATE SYSTEM_PARAMETER SET param_value=100 WHERE param_key='r1_curtailment_pct'")
    database.execute("UPDATE SYSTEM_PARAMETER SET param_value=100 WHERE param_key='r4_storage_full_pct'")
    database.execute("UPDATE SYSTEM_PARAMETER SET param_value=0 WHERE param_key='r3_min_utilization_pct'")
    second = engine.run(scenario_id, forecast, 2, "new-run")
    assert engine.report(second, 2)["recommendations"] == []
    original = engine.report(run, 2)
    pd.testing.assert_frame_equal(original["steps"], report["steps"])
    assert original["kpis"] == report["kpis"] and original["recommendations"] == report["recommendations"]
    changed = save(database, replace(scenario, electrolyzer_mw=25), forecast)
    assert changed != scenario_id
    assert engine.report(run, 2)["run"]["electrolyzer_mw"] == 50
    with pytest.raises(ValueError, match="different inputs"):
        save(database, replace(scenario, electrolyzer_mw=25), forecast, action="save")


@pytest.mark.parametrize("user_id", [1, 2])
def test_tc25_delete_unused_scenario_for_admin_and_planner(database, scenario, user_id, record_property):
    forecast = forecast_fixture(database)
    scenario_id = save(database, scenario, forecast, user=user_id)

    assert ScenarioService(database).delete(scenario_id, user_id, f"tc25-delete-{user_id}") == scenario_id
    assert not database.query("SELECT 1 FROM SCENARIO WHERE scenario_id=?", (scenario_id,))
    record_property("TC25_actual", f"Unrun scenario deleted by authorized user {user_id}.")


def test_tc25_scenario_with_saved_runs_cannot_be_deleted(database, scenario, record_property):
    forecast = forecast_fixture(database)
    scenario_id = save(database, scenario, forecast, action="tc25-run-scenario")
    engine = SimulationEngine(database)
    run_id = engine.run(scenario_id, forecast, 2, "tc25-run")

    with pytest.raises(
        ValueError,
        match="This scenario has saved simulation runs and cannot be deleted, to keep the audit trail.",
    ):
        ScenarioService(database).delete(scenario_id, 2, "tc25-delete-blocked")
    assert database.query("SELECT 1 FROM SCENARIO WHERE scenario_id=?", (scenario_id,))
    assert engine.report(run_id, 2)["run"]["scenario_id"] == scenario_id
    record_property("TC25_actual", "Scenario with saved simulation run retained; audit trail preserved.")


def test_tc25_viewer_cannot_delete_scenario(database, scenario):
    forecast = forecast_fixture(database)
    scenario_id = save(database, scenario, forecast)
    with pytest.raises(ValueError, match="Access denied"):
        ScenarioService(database).delete(scenario_id, 3, "tc25-viewer-delete")
    assert database.query("SELECT 1 FROM SCENARIO WHERE scenario_id=?", (scenario_id,))


def test_failure_rolls_back_run_steps_and_recommendations(database, scenario, monkeypatch):
    forecast = forecast_fixture(database)
    scenario_id = save(database, scenario, forecast)
    engine = SimulationEngine(database)
    original = engine._save_steps
    def fail(connection, run_id, steps):
        original(connection, run_id, steps.iloc[:2])
        raise sqlite3.IntegrityError("deliberate test failure")
    monkeypatch.setattr(engine, "_save_steps", fail)
    with pytest.raises(sqlite3.IntegrityError):
        engine.run(scenario_id, forecast, 2, "retry")
    for table in ("SIMULATION_RUN", "SIMULATION_STEP", "RECOMMENDATION"):
        assert not database.query(f"SELECT * FROM {table}")
    monkeypatch.setattr(engine, "_save_steps", original)
    # A failed intent does not consume its receipt.
    assert engine.run(scenario_id, forecast, 2, "retry") > 0
    counts = [len(database.query(f"SELECT * FROM {table}")) for table in
              ("SIMULATION_RUN", "SIMULATION_STEP", "RECOMMENDATION")]
    # Fail after steps are written, at recommendation insertion.
    database.execute("""CREATE TRIGGER fail_advice BEFORE INSERT ON RECOMMENDATION
                     BEGIN SELECT RAISE(ABORT,'test recommendation failure'); END""")
    with pytest.raises(sqlite3.IntegrityError):
        engine.run(scenario_id, forecast, 2, "advice-fail")
    assert counts == [len(database.query(f"SELECT * FROM {table}")) for table in
                      ("SIMULATION_RUN", "SIMULATION_STEP", "RECOMMENDATION")]


def test_tc13_service_roles_cross_location_invalid_forecast_and_missing_runs(database, scenario):
    forecast = forecast_fixture(database)
    second_location = database.execute("INSERT INTO LOCATION(name,latitude,longitude) VALUES ('Other',20,58)")
    other_forecast = forecast_fixture(database, location=second_location)
    service, engine = ScenarioService(database), SimulationEngine(database)
    for user in (3, 999):
        with pytest.raises(ValueError, match="Access denied"):
            save(database, scenario, forecast, user=user)
        with pytest.raises(ValueError, match="Access denied"):
            service.list(user)
        with pytest.raises(ValueError, match="Access denied"):
            engine.run(1, forecast, user, "forbidden")
        with pytest.raises(ValueError, match="Access denied"):
            engine.compare([1, 2], user)
    for selected in (other_forecast, 999):
        with pytest.raises(ValueError, match="location"):
            service.save(scenario, 1, 2, uuid4().hex, selected)
    assert not database.query("SELECT * FROM SCENARIO")
    sid = save(database, scenario, forecast)
    for selected in (other_forecast, 999):
        with pytest.raises(ValueError, match="location"):
            engine.run(sid, selected, 2, uuid4().hex)
    database.execute("DELETE FROM FORECAST WHERE forecast_run_id=? AND forecast_id="
                     "(SELECT MIN(forecast_id) FROM FORECAST WHERE forecast_run_id=?)", (forecast, forecast))
    with pytest.raises(ValueError, match="incomplete"):
        engine.run(sid, forecast, 2, "incomplete")
    with pytest.raises(ValueError, match="existing"):
        engine.report(999, 2)
    assert not engine.history(2)


def test_tc10_tc21_compare_limits_history_order_and_different_horizons(database, scenario):
    first = forecast_fixture(database)
    second = forecast_fixture(database, days=7, start="2025-02-01")
    sid = save(database, scenario, first)
    engine = SimulationEngine(database)
    runs = [engine.run(sid, f, 2, uuid4().hex) for f in (first, second)]
    assert [r["run_id"] for r in engine.history(3)] == runs[::-1]
    assert [r["forecast_run_id"] for r in engine.history(3, forecasts=True)] == [second, first]
    reports = engine.compare(runs, 2)
    assert [len(r["steps"]) for r in reports] == [24, 168]
    for ids in ([], runs[:1], [runs[0], runs[0]], runs * 3):
        with pytest.raises(ValueError, match="2–4 distinct"):
            engine.compare(ids, 2)
    for count in (3, 4):
        expanded = runs + [engine.run(sid, first, 2, uuid4().hex) for _ in range(count - 2)]
        assert len(engine.compare(expanded, 2)) == count


def test_changed_stored_role_blocks_replayed_action(database, scenario):
    forecast = forecast_fixture(database)
    sid = save(database, scenario, forecast, action="save")
    engine = SimulationEngine(database)
    engine.run(sid, forecast, 2, "run")
    database.execute("UPDATE USER SET role='viewer' WHERE user_id=2")
    with pytest.raises(ValueError, match="Access denied"):
        save(database, scenario, forecast, action="save")
    with pytest.raises(ValueError, match="Access denied"):
        engine.run(sid, forecast, 2, "run")


def test_tc22_supplemental_core_has_no_database_calls_and_handles_8760_hours(scenario, monkeypatch):
    """Synthetic regression only; genuine TC22 measurement is separately documented."""
    from time import perf_counter
    from src.db import DatabaseManager
    def forbidden(*args, **kwargs):
        pytest.fail("Dispatch must not access a database.")
    monkeypatch.setattr(DatabaseManager, "connection", forbidden)
    times = pd.date_range("2023-01-01", periods=8760, freq="h")
    start = perf_counter()
    result = dispatch(scenario, times, np.zeros(8760), np.full(8760, .3))
    elapsed = perf_counter() - start
    assert len(result["steps"]) == 8760
    assert elapsed < 5


def test_report_does_not_recompute_after_current_defaults_change(database, scenario, monkeypatch):
    import src.simulation_engine as module
    forecast = forecast_fixture(database)
    sid = save(database, scenario, forecast)
    engine = SimulationEngine(database)
    run_id = engine.run(sid, forecast, 2, "saved")
    before = engine.report(run_id, 2)
    database.execute("UPDATE SYSTEM_PARAMETER SET param_value=200 WHERE param_key='default_pv_mw'")
    def forbidden(*args, **kwargs):
        pytest.fail("Saved results must not re-run dispatch.")
    monkeypatch.setattr(module, "dispatch", forbidden)
    after = engine.report(run_id, 3)
    assert before["kpis"] == after["kpis"]
    assert before["recommendations"] == after["recommendations"]
    pd.testing.assert_frame_equal(before["steps"], after["steps"])
