"""Authorized immutable scenario saves and explicit-action receipts.

The fixed schema has no request-token column. Receipts are process-local, scoped
to database/user/action; Streamlit only invokes mutations on explicit clicks.
They prevent replay within the running app, not across a process restart.
"""
from __future__ import annotations

from collections import OrderedDict
from dataclasses import asdict, fields
from threading import RLock
from typing import Callable

from src.auth import utc_now
from src.domain import Scenario

_LOCK = RLock()
_RECEIPTS: OrderedDict = OrderedDict()
SCENARIO_FIELDS = tuple(f.name for f in fields(Scenario))


def authorize(connection, user_id: int, *, write: bool = False) -> None:
    """Re-read identity/role/lock at the service boundary; never trust UI roles."""
    row = connection.execute("SELECT role,locked_until FROM USER WHERE user_id=?", (user_id,)).fetchone()
    roles = ("admin", "planner") if write else ("admin", "planner", "viewer")
    from datetime import datetime
    if row is None or row["role"] not in roles \
            or (row["locked_until"] and datetime.fromisoformat(row["locked_until"]) > utc_now()):
        raise ValueError("Access denied")


def once(database, user_id: int, action_id: str, payload: tuple, operation: Callable[[], int]) -> int:
    """Serialize explicit events, remembering only successful operations."""
    if not isinstance(action_id, str) or not action_id.strip():
        raise ValueError("An explicit action identifier is required.")
    key = (str(database.db_path.resolve()), user_id, action_id)
    with _LOCK:
        if key in _RECEIPTS:
            previous_payload, result = _RECEIPTS[key]
            if previous_payload != payload:
                raise ValueError("This action was already used with different inputs. Submit a new action.")
            return result
        result = operation()
        _RECEIPTS[key] = (payload, result)
        # Bounded replay window, far larger than one interactive session.
        if len(_RECEIPTS) > 4096:
            _RECEIPTS.popitem(last=False)
        return result


class ScenarioService:
    """Create new records only; never mutate inputs referenced by saved runs."""
    def __init__(self, database):
        self.database = database

    def save(self, scenario: Scenario, location_id: int, user_id: int, action_id: str,
             forecast_run_id: int) -> int:
        """Validate same-location forecast even when saving without running."""
        scenario.__post_init__()
        with self.database.connection() as connection:
            authorize(connection, user_id, write=True)
        def operation():
            with self.database.connection() as connection:
                connection.execute("BEGIN IMMEDIATE")
                authorize(connection, user_id, write=True)
                self.validate_forecast(connection, location_id, forecast_run_id)
                values = asdict(scenario)
                values["scenario_name"] = scenario.scenario_name.strip()
                cursor = connection.execute(
                    f"INSERT INTO SCENARIO(location_id,{','.join(SCENARIO_FIELDS)},created_at) "
                    f"VALUES ({','.join('?' for _ in range(len(SCENARIO_FIELDS) + 2))})",
                    (location_id, *values.values(), utc_now().isoformat()))
                return int(cursor.lastrowid)
        return once(self.database, user_id, action_id,
                    ("save", location_id, forecast_run_id, *asdict(scenario).values()), operation)

    @staticmethod
    def validate_forecast(connection, location_id: int, forecast_run_id: int):
        row = connection.execute("SELECT * FROM FORECAST_RUN WHERE forecast_run_id=?",
                                 (forecast_run_id,)).fetchone()
        if row is None or row["location_id"] != location_id:
            raise ValueError("Select an existing forecast from the scenario's location.")
        if not 1 <= row["horizon_days"] <= 7:
            raise ValueError("Forecast horizon must be 1–7 days.")
        return dict(row)

    def list(self, user_id: int, location_id: int | None = None) -> list[dict]:
        with self.database.connection() as connection:
            authorize(connection, user_id, write=True)
            return [dict(row) for row in connection.execute(
                "SELECT * FROM SCENARIO WHERE (? IS NULL OR location_id=?) "
                "ORDER BY created_at DESC,scenario_id DESC", (location_id, location_id))]

    def delete(self, scenario_id: int, user_id: int, action_id: str) -> int:
        """Delete an unused scenario; simulation history remains immutable."""
        with self.database.connection() as connection:
            authorize(connection, user_id, write=True)

        def operation() -> int:
            with self.database.connection() as connection:
                connection.execute("BEGIN IMMEDIATE")
                authorize(connection, user_id, write=True)
                if not connection.execute(
                    "SELECT 1 FROM SCENARIO WHERE scenario_id=?", (scenario_id,)
                ).fetchone():
                    raise ValueError("Select an existing saved scenario.")
                if connection.execute(
                    "SELECT 1 FROM SIMULATION_RUN WHERE scenario_id=? LIMIT 1", (scenario_id,)
                ).fetchone():
                    raise ValueError(
                        "This scenario has saved simulation runs and cannot be deleted, to keep the audit trail."
                    )
                connection.execute("DELETE FROM SCENARIO WHERE scenario_id=?", (scenario_id,))
                return int(scenario_id)

        return once(database=self.database, user_id=user_id, action_id=action_id,
                    payload=("delete", int(scenario_id)), operation=operation)

    def get(self, scenario_id: int, user_id: int) -> tuple[dict, Scenario]:
        with self.database.connection() as connection:
            authorize(connection, user_id, write=True)
            row = connection.execute("SELECT * FROM SCENARIO WHERE scenario_id=?", (scenario_id,)).fetchone()
            if row is None:
                raise ValueError("Select an existing saved scenario.")
            record = dict(row)
            return record, Scenario(**{key: record[key] for key in SCENARIO_FIELDS})
