"""Database-free hourly dispatch plus authorized, atomic saved-run operations."""
from __future__ import annotations

from dataclasses import asdict
import numpy as np
import pandas as pd

from src.auth import utc_now
from src.domain import Scenario, SimulationResult
from src.electrolyzer import Electrolyzer
from src.storage import HydrogenStorage
from src.scenario_service import SCENARIO_FIELDS, ScenarioService, authorize, once
from src.recommendation_engine import RecommendationEngine

STEP_FIELDS = ("step_time", "available_mw", "electrolyzer_mw", "h2_produced_kg",
               "storage_level_kg", "demand_met_kg", "unmet_kg", "curtailed_mwh")
KPI_FIELDS = tuple(SimulationResult.__dataclass_fields__)


def dispatch(scenario: Scenario, times, solar_cf, wind_cf) -> dict:
    """Equations 4.5–4.7, then storage limit, minimum-load recheck, then demand.

    No database calls or settings access. Accepts arbitrary hourly duration for
    the historical-year benchmark; persisted forecasts stay limited to 1–7 days.
    """
    scenario.__post_init__()
    times = pd.DatetimeIndex(times)
    if not len(times) or times.hasnans or times.tz is not None \
            or (times != times.floor("h")).any() \
            or (len(times) > 1 and not ((times[1:] - times[:-1]) == pd.Timedelta(hours=1)).all()):
        raise ValueError("Simulation times must be contiguous hourly local solar time.")
    available, potential, _ = Electrolyzer.production(
        solar_cf, wind_cf, scenario.pv_capacity_mw, scenario.wind_capacity_mw,
        scenario.electrolyzer_mw, scenario.min_load_pct, scenario.kwh_per_kg)
    if available.ndim != 1 or len(available) != len(times) or not np.isfinite(available).all():
        raise ValueError("Capacity factors must match the simulation's hourly times and yield finite power.")
    tank = HydrogenStorage(scenario.storage_capacity_kg, scenario.min_storage_kg, scenario.initial_storage_kg)
    minimum = scenario.electrolyzer_mw * (scenario.min_load_pct / 100)
    demand = scenario.daily_demand_kg / 24
    output = np.empty((len(times), 7), dtype=float)
    storage_full_hours = np.zeros(len(times), dtype=bool)
    for index, (power, requested) in enumerate(zip(available, potential)):
        # Headroom belongs to the start of the hour: later demand cannot enlarge it.
        pre_withdrawal_used = min(float(requested), tank.headroom_kg * (scenario.kwh_per_kg / 1000))
        limited_by_storage = float(requested) > pre_withdrawal_used
        used = pre_withdrawal_used
        if used < minimum:
            used = 0.0
        produced = used * (1000 / scenario.kwh_per_kg)
        # Floating point round-off must not create an apparent overfill.
        produced = min(produced, tank.headroom_kg)
        used = produced * (scenario.kwh_per_kg / 1000)
        tank.store(produced)
        # Count storage saturation before demand withdrawal, plus any hour in
        # which the tank limited production, even if demand immediately lowers
        # the recorded end-of-hour level.
        storage_full_hours[index] = limited_by_storage or tank.level_kg >= .99 * scenario.storage_capacity_kg
        supplied = tank.withdraw(demand)
        output[index] = power, used, produced, tank.level_kg, supplied, demand - supplied, max(0., power - used)
    if not np.isfinite(output).all():
        raise ValueError("Scenario calculations overflowed. Use smaller capacities or a realistic SEC.")
    steps = pd.DataFrame(output, columns=STEP_FIELDS[1:])
    steps.insert(0, "step_time", [t.isoformat() for t in times])
    result = SimulationResult(
        total_h2_kg=float(output[:, 2].sum()),
        utilization_pct=float(np.clip(np.mean(output[:, 1] / scenario.electrolyzer_mw) * 100, 0, 100)),
        unmet_demand_kg=float(output[:, 5].sum()),
        curtailed_mwh=float(output[:, 6].sum()),
        storage_full_pct=float(storage_full_hours.mean() * 100))
    kpis = asdict(result)
    total_available = float(available.sum())
    kpis["curtailment_pct"] = result.curtailed_mwh / total_available * 100 if total_available else 0.0
    if not all(np.isfinite(list(kpis.values()))):
        raise ValueError("Scenario totals overflowed. Use smaller inputs.")
    return dict(steps=steps, kpis=kpis)


class SimulationEngine:
    """Run once on explicit intent; save summary, steps and advice together."""
    def __init__(self, database):
        self.database = database

    def run(self, scenario_id: int, forecast_run_id: int, user_id: int, action_id: str) -> int:
        with self.database.connection() as connection:
            authorize(connection, user_id, write=True)
        def operation():
            with self.database.connection() as connection:
                connection.execute("BEGIN IMMEDIATE")
                authorize(connection, user_id, write=True)
                row = connection.execute("SELECT * FROM SCENARIO WHERE scenario_id=?", (scenario_id,)).fetchone()
                if row is None:
                    raise ValueError("Save and select a valid scenario before running.")
                scenario = Scenario(**{key: row[key] for key in SCENARIO_FIELDS})
                forecast = ScenarioService.validate_forecast(connection, row["location_id"], forecast_run_id)
                hours = connection.execute("SELECT forecast_time,solar_cf,wind_cf FROM FORECAST "
                                           "WHERE forecast_run_id=? ORDER BY forecast_time", (forecast_run_id,)).fetchall()
                if len(hours) != forecast["horizon_days"] * 24 \
                        or not hours or hours[0]["forecast_time"] != forecast["start_time"]:
                    raise ValueError("The saved forecast has incomplete or inconsistent hourly data.")
                result = dispatch(scenario, [r["forecast_time"] for r in hours],
                                  np.array([r["solar_cf"] for r in hours]), np.array([r["wind_cf"] for r in hours]))
                thresholds = {r["param_key"]: r["param_value"] for r in connection.execute(
                    "SELECT param_key,param_value FROM SYSTEM_PARAMETER")}
                advice = RecommendationEngine.evaluate(result["kpis"], thresholds)
                cursor = connection.execute(
                    f"INSERT INTO SIMULATION_RUN(scenario_id,forecast_run_id,user_id,run_at,{','.join(KPI_FIELDS)}) "
                    "VALUES (?,?,?,?,?,?,?,?,?)",
                    (scenario_id, forecast_run_id, user_id, utc_now().isoformat(),
                     *(result["kpis"][key] for key in KPI_FIELDS)))
                run_id = int(cursor.lastrowid)
                self._save_steps(connection, run_id, result["steps"])
                connection.executemany(
                    "INSERT INTO RECOMMENDATION(run_id,category,message,priority) VALUES (?,?,?,?)",
                    [(run_id, r["category"], r["message"], r["priority"]) for r in advice])
                return run_id
        return once(self.database, user_id, action_id, ("run", scenario_id, forecast_run_id), operation)

    @staticmethod
    def _save_steps(connection, run_id: int, steps: pd.DataFrame) -> None:
        connection.executemany(
            f"INSERT INTO SIMULATION_STEP(run_id,{','.join(STEP_FIELDS)}) VALUES (?,?,?,?,?,?,?,?,?)",
            [(run_id, *row) for row in steps.itertuples(index=False, name=None)])

    def report(self, run_id: int, user_id: int) -> dict:
        """Read stored outputs/messages only; allowed for viewer inline History."""
        with self.database.connection() as connection:
            authorize(connection, user_id)
            row = connection.execute(
                """SELECT r.*,s.*,l.name AS location_name,f.start_time,f.horizon_days,u.username
                FROM SIMULATION_RUN r JOIN SCENARIO s USING(scenario_id)
                JOIN LOCATION l USING(location_id) JOIN FORECAST_RUN f USING(forecast_run_id)
                JOIN USER u ON r.user_id=u.user_id WHERE r.run_id=?""", (run_id,)).fetchone()
            if row is None:
                raise ValueError("Select an existing saved simulation run.")
            run = dict(row)
            steps = pd.DataFrame([dict(r) for r in connection.execute(
                "SELECT * FROM SIMULATION_STEP WHERE run_id=? ORDER BY step_time,step_id", (run_id,))])
            if steps.empty:
                raise ValueError("This saved run has no hourly steps.")
            recommendations = [dict(r) for r in connection.execute(
                """SELECT * FROM RECOMMENDATION WHERE run_id=?
                ORDER BY CASE priority WHEN 'high' THEN 0 WHEN 'medium' THEN 1 ELSE 2 END,recommendation_id""",
                (run_id,))]
            available = float(steps["available_mw"].sum())
            kpis = {key: run[key] for key in KPI_FIELDS}
            kpis["curtailment_pct"] = float(steps["curtailed_mwh"].sum()) / available * 100 if available else 0.
            return dict(run=run, steps=steps, kpis=kpis, recommendations=recommendations)

    def history(self, user_id: int, *, forecasts: bool = False) -> list[dict]:
        with self.database.connection() as connection:
            authorize(connection, user_id)
            if forecasts:
                sql = """SELECT f.*,l.name AS location_name,u.username FROM FORECAST_RUN f
                JOIN LOCATION l USING(location_id) JOIN USER u USING(user_id)
                ORDER BY f.created_at DESC,f.forecast_run_id DESC"""
            else:
                sql = """SELECT r.*,s.scenario_name,s.location_id,l.name AS location_name,f.start_time,
                f.horizon_days,u.username FROM SIMULATION_RUN r JOIN SCENARIO s USING(scenario_id)
                JOIN LOCATION l USING(location_id) JOIN FORECAST_RUN f USING(forecast_run_id)
                JOIN USER u ON r.user_id=u.user_id ORDER BY r.run_at DESC,r.run_id DESC"""
            return [dict(r) for r in connection.execute(sql)]

    def compare(self, run_ids: list[int], user_id: int) -> list[dict]:
        with self.database.connection() as connection:
            authorize(connection, user_id, write=True)
        if not 2 <= len(run_ids) <= 4 or len(set(run_ids)) != len(run_ids):
            raise ValueError("Select 2–4 distinct saved simulation runs.")
        return [self.report(run_id, user_id) for run_id in run_ids]
