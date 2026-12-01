"""Phase 5B: admin settings, account controls and manual backups."""
from datetime import datetime, timezone
import bcrypt
import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from src.auth import User
from src.config import DEFAULT_PARAMETERS, ROOT
from src.domain import Scenario
from src.scenario_service import ScenarioService
from src.settings_service import (
    PARAMETER_UNITS,
    PASSWORD_MAX_UTF8_BYTES,
    SettingsService,
    validate_new_password,
)
from src.simulation_engine import SimulationEngine


def parameter_values(database):
    return {
        row["param_key"]: float(row["param_value"])
        for row in database.query("SELECT param_key,param_value FROM SYSTEM_PARAMETER")
    }


def test_parameters_table_contains_every_approved_value_and_units(database):
    table = SettingsService(database).parameters(1)
    assert len(table) == len(DEFAULT_PARAMETERS)
    assert {row["param_key"] for row in table} == set(DEFAULT_PARAMETERS)
    assert all(row["description"] and row["unit"] == PARAMETER_UNITS[row["param_key"]] for row in table)
    assert all("updated_by" in row and "updated_at" in row for row in table)


def test_parameter_update_validates_and_audits_only_changed_values(database):
    service = SettingsService(database)
    values = parameter_values(database)
    values["r1_curtailment_pct"] = 5
    changed = service.update_parameters(1, values)
    assert changed == ["r1_curtailment_pct"]
    row = database.query(
        "SELECT param_value,updated_by,updated_at FROM SYSTEM_PARAMETER WHERE param_key=?",
        ("r1_curtailment_pct",),
    )[0]
    assert row["param_value"] == 5
    assert row["updated_by"] == 1
    assert datetime.fromisoformat(row["updated_at"]).tzinfo is not None
    unchanged = database.query(
        "SELECT updated_by,updated_at FROM SYSTEM_PARAMETER WHERE param_key=?",
        ("r2_unmet_kg",),
    )[0]
    assert unchanged["updated_by"] == 1


@pytest.mark.parametrize(
    "key,value",
    [
        ("pv_performance_ratio", 1.01),
        ("pv_noct", 20),
        ("wind_shear_exponent", -0.01),
        ("hub_height_m", 0),
        ("sec_kwh_per_kg", -1),
        ("elz_min_load_pct", 101),
        ("default_pv_mw", -1),
        ("default_storage_kg", 0),
        ("default_daily_demand_kg", -1),
        ("r1_curtailment_pct", -1),
        ("r2_unmet_kg", -1),
        ("r3_min_utilization_pct", 101),
        ("r4_storage_full_pct", 101),
    ],
)
def test_parameter_update_rejects_out_of_range_values_without_writes(database, key, value):
    service = SettingsService(database)
    values = parameter_values(database)
    values[key] = value
    with pytest.raises(ValueError):
        service.update_parameters(1, values)
    assert parameter_values(database)[key] == float(DEFAULT_PARAMETERS[key][0])


def test_parameter_validation_allows_approved_signed_coefficient_and_checks_relations(database):
    service = SettingsService(database)
    values = parameter_values(database)
    values["pv_temp_coefficient"] = -0.02
    values["wind_cut_in"], values["wind_rated"], values["wind_cut_out"] = 5, 10, 30
    assert service.update_parameters(1, values)

    values["wind_rated"] = values["wind_cut_in"]
    with pytest.raises(ValueError, match="cut-in < rated < cut-out"):
        service.update_parameters(1, values)
    values = parameter_values(database)
    values["storage_initial_pct"] = values["storage_min_pct"]
    with pytest.raises(ValueError, match="less than initial"):
        service.update_parameters(1, values)


def test_parameter_update_requires_complete_numeric_finite_values(database):
    service = SettingsService(database)
    values = parameter_values(database)
    with pytest.raises(ValueError, match="incomplete"):
        service.update_parameters(1, {key: value for key, value in values.items() if key != "r4_storage_full_pct"})
    values["r1_curtailment_pct"] = float("nan")
    with pytest.raises(ValueError, match="finite"):
        service.update_parameters(1, values)


def test_parameter_and_account_mutations_are_admin_only(database):
    service = SettingsService(database)
    values = parameter_values(database)
    with pytest.raises(ValueError, match="Access denied"):
        service.update_parameters(2, values)
    with pytest.raises(ValueError, match="Access denied"):
        service.create_user(3, "not_allowed", "viewer", "LongEnough1!")
    with pytest.raises(ValueError, match="Access denied"):
        service.reset_password(2, 3, "LongEnough1!")
    with pytest.raises(ValueError, match="Access denied"):
        service.create_backup(3)


def test_password_policy_and_user_creation_store_only_bcrypt_hash(database):
    service = SettingsService(database)
    password = "StrongExample9!"
    validate_new_password(password)
    user_id = service.create_user(1, "  new-planner  ", "planner", password)
    row = database.query("SELECT username,password_hash,role FROM USER WHERE user_id=?", (user_id,))[0]
    assert row["username"] == "new-planner"
    assert row["role"] == "planner"
    assert row["password_hash"].startswith("$2b$12$")
    assert bcrypt.checkpw(password.encode(), row["password_hash"].encode())
    assert password not in row["password_hash"]
    assert all("password_hash" not in account for account in service.users(1))
    with pytest.raises(ValueError, match="already exists"):
        service.create_user(1, "new-planner", "viewer", "StrongExample9!")


@pytest.mark.parametrize(
    "password",
    [
        "Short1!",
        "lowercaseonly1!",
        "UPPERCASEONLY1!",
        "NoDigitsHere!!",
        "NoSymbolHere123",
        "LongButWayTooLong" * 6 + "1Aa!",
    ],
)
def test_password_policy_rejects_weak_or_bcrypt_oversized_passwords(password):
    with pytest.raises(ValueError):
        validate_new_password(password)
    assert PASSWORD_MAX_UTF8_BYTES == 72


def test_password_reset_hashes_new_value_and_clears_lockout(database):
    service = SettingsService(database)
    database.execute("UPDATE USER SET failed_attempts=5,locked_until=? WHERE user_id=3",
                     ("2099-01-01T00:00:00+00:00",))
    service.reset_password(1, 3, "ResetExample9!")
    row = database.query(
        "SELECT password_hash,failed_attempts,locked_until FROM USER WHERE user_id=3"
    )[0]
    assert row["password_hash"].startswith("$2b$12$")
    assert bcrypt.checkpw(b"ResetExample9!", row["password_hash"].encode())
    assert row["failed_attempts"] == 0 and row["locked_until"] is None
    assert User.login(database, "viewer", "ResetExample9!") is not None


def test_users_keep_role_change_prohibited(database):
    service = SettingsService(database)
    before = database.query("SELECT role FROM USER WHERE user_id=1")[0]["role"]
    assert before == "admin"
    assert not hasattr(service, "change_role")
    assert [user["role"] for user in service.users(1) if user["user_id"] == 1] == ["admin"]


def test_tc24_delete_user_success_and_self_delete_blocked(database, record_property):
    service = SettingsService(database)
    target_id = service.create_user(1, "empty-delete-target", "viewer", "DeleteExample9!")

    service.delete_user(1, target_id)
    assert not database.query("SELECT 1 FROM USER WHERE user_id=?", (target_id,))
    with pytest.raises(ValueError, match="own account"):
        service.delete_user(1, 1)
    assert database.query("SELECT role FROM USER WHERE user_id=1")[0]["role"] == "admin"
    record_property("TC24_actual", "Empty user deleted; self-deletion blocked; administrator remains.")


def test_tc24_user_with_parameter_history_cannot_be_deleted(database, record_property):
    service = SettingsService(database)
    target_id = service.create_user(1, "recorded-user", "planner", "DeleteExample9!")
    database.execute(
        "UPDATE SYSTEM_PARAMETER SET updated_by=? WHERE param_key=?",
        (target_id, "r1_curtailment_pct"),
    )

    with pytest.raises(
        ValueError,
        match="This user has saved records and cannot be deleted. Reset the password instead.",
    ):
        service.delete_user(1, target_id)
    assert database.query("SELECT 1 FROM USER WHERE user_id=?", (target_id,))
    record_property("TC24_actual", "User with parameter history retained; deletion blocked with reset-password guidance.")


def test_manual_backup_contains_database_and_model_files_and_is_listed(database, tmp_path):
    model_dir = tmp_path / "models"
    model_dir.mkdir()
    (model_dir / "solar.joblib").write_bytes(b"model bytes for isolated test")
    backup_dir = tmp_path / "backups"
    service = SettingsService(database, model_dir=model_dir, backup_dir=backup_dir)
    created = service.create_backup(1)
    assert created.parent == backup_dir and created.name.endswith(".tar.gz")
    import tarfile
    with tarfile.open(created) as archive:
        assert "app.db" in archive.getnames()
        assert "models/solar.joblib" in archive.getnames()
    listed = service.backups(1)
    assert listed[0]["filename"] == created.name
    assert listed[0]["size_bytes"] == created.stat().st_size


def test_backup_size_is_displayed_in_megabytes():
    from src.ui.settings_pages import format_backup_size_mb

    assert format_backup_size_mb(int(91.1 * 1024 * 1024)) == "91.1 MB"


def test_parameter_values_keep_precision_and_group_large_numbers():
    from src.ui.settings_pages import _ascii_number, _number_from_text

    assert _ascii_number(-0.004) == "-0.004"
    assert _ascii_number(20000) == "20,000"
    assert _number_from_text("20,000") == 20000


def _saved_forecast(database, solar=0.27, wind=0.27):
    """Create a deterministic one-day forecast for the TC20 rule boundary."""
    with database.connection() as connection:
        model_ids = []
        for target in ("solar_cf", "wind_cf"):
            model_ids.append(connection.execute(
                """INSERT INTO MODEL_RUN(location_id,user_id,target,algorithm,trained_at,mae,rmse,
                r2_score,is_active,model_path)
                VALUES (1,1,?,'Random Forest','2025-01-01T00:00:00+00:00',.1,.1,.8,0,'test-only')""",
                (target,),
            ).lastrowid)
        times = pd.date_range("2025-01-01", periods=24, freq="h")
        forecast_id = connection.execute(
            """INSERT INTO FORECAST_RUN(location_id,user_id,solar_model_id,wind_model_id,start_time,
            horizon_days,created_at) VALUES (1,2,?,?,?,?,?)""",
            (*model_ids, times[0].isoformat(), 1, "2025-01-01T00:00:00+00:00"),
        ).lastrowid
        connection.executemany(
            """INSERT INTO FORECAST(forecast_run_id,forecast_time,solar_cf,wind_cf,available_mw,h2_kg)
            VALUES (?,?,?,?,?,?)""",
            [(forecast_id, time.isoformat(), solar, wind, 54., 0.) for time in times],
        )
    return int(forecast_id)


def test_tc20_updated_r1_threshold_applies_to_next_run_and_is_audited(database, record_property):
    forecast_id = _saved_forecast(database)
    scenario = Scenario(
        "Threshold test", 100., 100., 50., 10., 52.,
        100000., 10000., 50000., 0.,
    )
    scenario_id = ScenarioService(database).save(scenario, 1, 2, "tc20-save", forecast_id)
    engine = SimulationEngine(database)

    first_run = engine.run(scenario_id, forecast_id, 2, "tc20-first")
    first_categories = [
        row["category"] for row in database.query(
            "SELECT category FROM RECOMMENDATION WHERE run_id=?", (first_run,)
        )
    ]
    assert "R1" not in first_categories

    values = parameter_values(database)
    values["r1_curtailment_pct"] = 5
    assert SettingsService(database).update_parameters(1, values) == ["r1_curtailment_pct"]
    second_run = engine.run(scenario_id, forecast_id, 2, "tc20-second")
    recommendation = database.query(
        "SELECT message FROM RECOMMENDATION WHERE run_id=? AND category='R1'", (second_run,)
    )
    assert recommendation and "threshold 5.0%" in recommendation[0]["message"]
    saved = database.query(
        "SELECT param_value,updated_by,updated_at FROM SYSTEM_PARAMETER WHERE param_key='r1_curtailment_pct'"
    )[0]
    assert saved["param_value"] == 5
    assert saved["updated_by"] == 1
    assert datetime.fromisoformat(saved["updated_at"]).tzinfo is not None
    record_property(
        "TC20_actual",
        f"Next run triggered R1 at threshold 5.0%; parameter updated by user {saved['updated_by']} "
        f"at {saved['updated_at']} UTC.",
    )


@pytest.mark.parametrize("role_id", [2, 3])
def test_settings_direct_page_denies_planner_and_viewer(database, monkeypatch, role_id):
    from src.db import DatabaseManager

    original = DatabaseManager.__init__
    monkeypatch.setattr(
        DatabaseManager, "__init__",
        lambda self, db_path=None: original(self, db_path if db_path is not None else database.db_path),
    )
    app = AppTest.from_file(ROOT / "pages/settings.py", default_timeout=15)
    app.session_state["user_id"] = role_id
    app.session_state["last_activity"] = datetime.now(timezone.utc).isoformat()
    app.run()
    assert not app.exception
    assert any(error.value == "Access denied" for error in app.error)


def test_admin_settings_page_renders_tabs_and_parameter_table(database, monkeypatch):
    from src.db import DatabaseManager

    original = DatabaseManager.__init__
    monkeypatch.setattr(
        DatabaseManager, "__init__",
        lambda self, db_path=None: original(self, db_path if db_path is not None else database.db_path),
    )
    app = AppTest.from_file(ROOT / "pages/settings.py", default_timeout=20)
    app.session_state["user_id"] = 1
    app.session_state["last_activity"] = datetime.now(timezone.utc).isoformat()
    app.run()
    assert not app.exception
    assert not app.error
    assert any("System Settings" in text.value for text in app.markdown)
    assert {tab.label for tab in app.tabs} == {"Parameters", "Users", "Backups"}
    assert any(widget.key == "settings_parameter_r1_curtailment_pct" for widget in app.text_input)
    rendered = "\n".join(item.value for item in app.markdown)
    assert all(name in rendered for name in (
        "Plant defaults", "Calculation parameters", "Recommendation thresholds (R1–R4)",
        "Name", "Value", "Unit", "Description", "Daily hydrogen demand",
        "default_daily_demand_kg", "Curtailment threshold",
    ))


def test_admin_settings_forms_save_parameters_create_user_and_reset_password(database, monkeypatch):
    from src.db import DatabaseManager

    original = DatabaseManager.__init__
    monkeypatch.setattr(
        DatabaseManager, "__init__",
        lambda self, db_path=None: original(self, db_path if db_path is not None else database.db_path),
    )
    app = AppTest.from_file(ROOT / "pages/settings.py", default_timeout=20)
    app.session_state["user_id"] = 1
    app.session_state["last_activity"] = datetime.now(timezone.utc).isoformat()
    app.run()
    assert not app.exception and not app.error

    next(widget for widget in app.text_input if widget.key == "settings_parameter_r1_curtailment_pct").set_value("5")
    next(button for button in app.form_submit_button if button.label == "Save parameters").click().run()
    assert database.get_parameter("r1_curtailment_pct") == 5
    assert not app.exception and not app.error

    next(widget for widget in app.text_input if widget.key == "settings_create_username").set_value("ui-created")
    next(widget for widget in app.text_input if widget.key == "settings_create_password").set_value("CreateExample9!")
    next(widget for widget in app.text_input if widget.key == "settings_create_confirm").set_value("CreateExample9!")
    next(button for button in app.form_submit_button if button.label == "Create user").click().run()
    row = database.query("SELECT password_hash,role FROM USER WHERE username='ui-created'")[0]
    assert row["role"] == "planner"
    assert bcrypt.checkpw(b"CreateExample9!", row["password_hash"].encode())
    assert "CreateExample9!" not in app.session_state.values()
    assert not app.exception and not app.error

    next(widget for widget in app.selectbox if widget.key == "settings_reset_target").set_value(3)
    next(widget for widget in app.text_input if widget.key == "settings_reset_password").set_value("ResetExample9!")
    next(widget for widget in app.text_input if widget.key == "settings_reset_confirm").set_value("ResetExample9!")
    next(button for button in app.form_submit_button if button.label == "Reset password").click().run()
    assert User.login(database, "viewer", "ResetExample9!") is not None
    assert "ResetExample9!" not in app.session_state.values()
    assert not app.exception and not app.error


def test_tc24_settings_page_confirms_deletion_of_empty_user(database, monkeypatch):
    target_id = SettingsService(database).create_user(
        1, "ui-delete-target", "viewer", "DeleteExample9!"
    )
    from src.db import DatabaseManager

    original = DatabaseManager.__init__
    monkeypatch.setattr(
        DatabaseManager, "__init__",
        lambda self, db_path=None: original(self, db_path if db_path is not None else database.db_path),
    )
    app = AppTest.from_file(ROOT / "pages/settings.py", default_timeout=20)
    app.session_state["user_id"] = 1
    app.session_state["last_activity"] = datetime.now(timezone.utc).isoformat()
    app.run()
    assert not app.exception and not app.error

    next(widget for widget in app.selectbox if widget.key == "settings_delete_target").set_value(target_id)
    next(button for button in app.button if button.label == "Delete user").click().run()
    assert any("Are you sure? This cannot be undone." in item.value for item in app.warning)
    next(button for button in app.button if button.label == "Confirm delete").click().run()

    assert not database.query("SELECT 1 FROM USER WHERE user_id=?", (target_id,))
    assert not app.exception and not app.error
