"""Phase 1 requirements: security, access, schema and seeding."""
from datetime import datetime, timedelta, timezone
import sqlite3
import bcrypt
import pytest

from database.seed import seed
from src.auth import User, hash_password, session_user
from src.config import DEFAULT_PARAMETERS


def test_exact_approved_schema(database):
    """Table and column names match Chapter 4 exactly."""
    expected = {
        "USER": "user_id username password_hash role failed_attempts locked_until created_at",
        "LOCATION": "location_id name latitude longitude",
        "WEATHER_DATA": "record_id location_id record_time solar_irradiance wind_speed temperature humidity solar_cf wind_cf",
        "MODEL_RUN": "model_id location_id user_id target algorithm trained_at mae rmse r2_score is_active model_path",
        "FORECAST_RUN": "forecast_run_id location_id user_id solar_model_id wind_model_id start_time horizon_days created_at",
        "FORECAST": "forecast_id forecast_run_id forecast_time solar_cf wind_cf available_mw h2_kg",
        "SCENARIO": "scenario_id location_id scenario_name pv_capacity_mw wind_capacity_mw electrolyzer_mw min_load_pct kwh_per_kg storage_capacity_kg min_storage_kg initial_storage_kg daily_demand_kg created_at",
        "SIMULATION_RUN": "run_id scenario_id forecast_run_id user_id run_at total_h2_kg utilization_pct unmet_demand_kg curtailed_mwh storage_full_pct",
        "SIMULATION_STEP": "step_id run_id step_time available_mw electrolyzer_mw h2_produced_kg storage_level_kg demand_met_kg unmet_kg curtailed_mwh",
        "RECOMMENDATION": "recommendation_id run_id category message priority",
        "SYSTEM_PARAMETER": "param_key param_value description updated_by updated_at",
    }
    names = {r["name"] for r in database.query("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'")}
    assert names == set(expected)
    for table, columns in expected.items():
        # Identifiers come exclusively from this fixed approved allowlist.
        assert [r["name"] for r in database.query(f"PRAGMA table_info({table})")] == columns.split()


def test_seed_repeatable_preserves_edits(database):
    database.execute("UPDATE SYSTEM_PARAMETER SET param_value = ? WHERE param_key = ?", (7, "r1_curtailment_pct"))
    seed(database)
    assert len(database.query("SELECT user_id FROM USER")) == 3
    assert len(database.query("SELECT location_id FROM LOCATION")) == 1
    assert len(database.query("SELECT param_key FROM SYSTEM_PARAMETER")) == len(DEFAULT_PARAMETERS)
    assert database.get_parameter("r1_curtailment_pct") == 7
    location = database.query("SELECT * FROM LOCATION")[0]
    assert (location["latitude"], location["longitude"]) == (19.66, 57.70)


@pytest.mark.parametrize("role", ["admin", "planner", "viewer"])
def test_tc01_valid_login(database, role, record_property):
    user = User.login(database, role, f"{role.title()}@123")
    assert user is not None and user.role == role
    record_property("TC01_actual", f"Access granted with the {user.role} role.")
    row = database.query("SELECT password_hash FROM USER WHERE username = ?", (role,))[0]
    assert row["password_hash"].startswith("$2b$12$")
    assert bcrypt.checkpw(f"{role.title()}@123".encode(), row["password_hash"].encode())


@pytest.mark.parametrize("username,password", [("admin", "wrong"), ("missing", "wrong"), ("admin' OR 1=1 --", "wrong"), ("admin", "x" * 73)])
def test_tc02_invalid_login(database, username, password, record_property):
    assert User.login(database, username, password) is None
    record_property("TC02_actual", "Access denied; no authenticated user returned.")


def test_tc23_lockout_and_recovery(database, record_property):
    now = datetime(2026, 11, 18, tzinfo=timezone.utc)
    for _ in range(5):
        assert User.login(database, "admin", "wrong", now) is None
    row = database.query("SELECT failed_attempts,locked_until FROM USER WHERE username = ?", ("admin",))[0]
    assert row["failed_attempts"] == 5
    assert datetime.fromisoformat(row["locked_until"]) == now + timedelta(minutes=15)
    assert User.login(database, "admin", "Admin@123", now + timedelta(minutes=14, seconds=59)) is None
    assert User.login(database, "admin", "Admin@123", now + timedelta(minutes=15)) is not None
    row = database.query("SELECT failed_attempts,locked_until FROM USER WHERE username = ?", ("admin",))[0]
    assert tuple(row) == (0, None)
    record_property("TC23_actual", "Account locked after 5 failures for 15 minutes; recovered after expiry.")


def test_success_resets_failed_counter(database):
    User.login(database, "planner", "wrong")
    assert User.login(database, "planner", "Planner@123") is not None
    assert database.query("SELECT failed_attempts FROM USER WHERE username = ?", ("planner",))[0][0] == 0


def test_tc13_viewer_permissions():
    viewer = User(1, "viewer", "viewer")
    for page in ("dashboard", "history", "reports"):
        assert viewer.can_access(page)
    for page in ("import", "training", "forecast", "simulation", "compare", "settings", "unknown"):
        assert not viewer.can_access(page)


def test_planner_permissions():
    planner = User(1, "planner", "planner")
    assert all(planner.can_access(p) for p in ("dashboard", "forecast", "simulation", "compare", "history", "reports"))
    assert all(not planner.can_access(p) for p in ("import", "training", "settings"))


def test_session_idle_timeout_and_logout(database):
    now = datetime.now(timezone.utc)
    state = {"user_id": 3, "last_activity": now.isoformat(), "private_filter": "old"}
    assert session_user(state, database, now + timedelta(seconds=1799), touch=False) is not None
    assert state["last_activity"] == now.isoformat()
    assert session_user(state, database, now + timedelta(seconds=1800)) is None
    assert "user_id" not in state and "private_filter" not in state
    assert state["session_expired"]
    User.logout(state)
    assert not state


def test_session_reloads_role_and_rejects_missing_account(database):
    now = datetime.now(timezone.utc)
    state = {"user_id": 3, "last_activity": now.isoformat()}
    database.execute("UPDATE USER SET role = ? WHERE user_id = ?", ("planner", 3))
    assert session_user(state, database, now).role == "planner"
    state["user_id"] = 9999
    assert session_user(state, database, now) is None
    assert not state


def test_foreign_keys_enabled_every_connection(database):
    for _ in range(2):
        with database.connection() as connection:
            assert connection.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    with pytest.raises(sqlite3.IntegrityError):
        database.execute("INSERT INTO SYSTEM_PARAMETER VALUES (?,?,?,?,?)", ("invalid_fk", 1, "test", 9999, "2026-11-18T00:00:00+00:00"))

def test_all_foreign_keys_have_full_indexes(database):
    """Every FK is the leftmost column of a complete non-partial index."""
    tables = ("WEATHER_DATA", "MODEL_RUN", "FORECAST_RUN", "FORECAST", "SCENARIO",
              "SIMULATION_RUN", "SIMULATION_STEP", "RECOMMENDATION", "SYSTEM_PARAMETER")
    for table in tables:
        foreign_keys = database.query(f"PRAGMA foreign_key_list({table})")
        indexed = set()
        for index in database.query(f"PRAGMA index_list({table})"):
            if index["partial"] == 0:
                # Names read from SQLite-generated schema metadata, not user input.
                name = index["name"].replace('"', '""')
                columns = database.query(f'PRAGMA index_info("{name}")')
                indexed.add(columns[0]["name"])
        assert all(key["from"] in indexed for key in foreign_keys), table


def test_transaction_rolls_back(database):
    with pytest.raises(sqlite3.IntegrityError):
        with database.connection() as connection:
            connection.execute("INSERT INTO LOCATION(name,latitude,longitude) VALUES (?,?,?)", ("Rollback", 1, 2))
            connection.execute("INSERT INTO LOCATION(name,latitude,longitude) VALUES (?,?,?)", ("Invalid", 1000, 2))
    assert not database.query("SELECT 1 FROM LOCATION WHERE name = ?", ("Rollback",))


@pytest.mark.parametrize("sql,params", [
    ("INSERT INTO USER(username,password_hash,role,created_at) VALUES (?,?,?,?)", ("bad", "hash", "root", "2026-11-18")),
    ("INSERT INTO USER(username,password_hash,role,created_at) VALUES (?,?,?,?)", ("viewer", "hash", "viewer", "2026-11-18")),
    ("UPDATE SYSTEM_PARAMETER SET param_value = ? WHERE param_key = ?", (101, "elz_min_load_pct")),
    ("INSERT INTO RECOMMENDATION(run_id,category,message,priority) VALUES (?,?,?,?)", (1, "R1", "test", "critical")),
])
def test_schema_constraints(database, sql, params):
    with pytest.raises(sqlite3.IntegrityError):
        database.execute(sql, params)


def test_missing_parameter_fails_explicitly(database):
    with pytest.raises(KeyError):
        database.get_parameter("missing")


@pytest.mark.parametrize("password", ["", "x" * 73])
def test_invalid_password_hash_length(password):
    with pytest.raises(ValueError):
        hash_password(password)
