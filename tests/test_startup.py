"""First-run database initialization preserves any existing project data."""
from database.seed import seed
from src.db import DatabaseManager


def test_startup_seeds_a_missing_database(tmp_path):
    database = DatabaseManager(tmp_path / "new" / "app.db")
    assert not database.db_path.exists()

    assert database.ensure_seeded()
    assert database.has_application_tables()
    assert {row["role"] for row in database.query("SELECT role FROM USER")} == {
        "admin", "planner", "viewer"
    }
    assert database.query("SELECT name FROM LOCATION WHERE name='Duqm'")


def test_startup_seeds_an_existing_empty_database(tmp_path):
    path = tmp_path / "empty.db"
    path.touch()
    database = DatabaseManager(path)

    assert database.ensure_seeded()
    assert database.has_application_tables()
    assert len(database.query("SELECT * FROM SYSTEM_PARAMETER")) > 0


def test_startup_does_not_reset_existing_users_passwords_or_parameters(database):
    database.execute(
        "UPDATE USER SET password_hash=? WHERE user_id=1",
        ("preserve-this-existing-hash",),
    )
    database.execute(
        "UPDATE SYSTEM_PARAMETER SET param_value=? WHERE param_key=?",
        (5.0, "r1_curtailment_pct"),
    )
    database.execute(
        """INSERT INTO WEATHER_DATA
        (location_id,record_time,solar_irradiance,wind_speed,temperature,humidity,solar_cf,wind_cf)
        VALUES (1,'2025-01-01T00:00:00',0,0,25,50,0,0)"""
    )
    seed_count = len(database.query("SELECT * FROM USER"))

    assert not database.ensure_seeded()
    assert database.query("SELECT password_hash FROM USER WHERE user_id=1")[0][0] == \
        "preserve-this-existing-hash"
    assert database.get_parameter("r1_curtailment_pct") == 5.0
    assert len(database.query("SELECT * FROM WEATHER_DATA")) == 1
    assert len(database.query("SELECT * FROM USER")) == seed_count
