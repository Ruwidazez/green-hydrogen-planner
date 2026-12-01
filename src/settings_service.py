"""Administrator-only configuration, user administration and backup operations."""
from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime, timezone
import math
from numbers import Real
from pathlib import Path
import sqlite3

from src.auth import hash_password, utc_now
from src.config import DEFAULT_PARAMETERS, MODEL_DIR
from src.db import DatabaseManager


PARAMETER_UNITS = {
    "pv_performance_ratio": "fraction",
    "pv_temp_coefficient": "1/°C",
    "pv_noct": "°C",
    "wind_shear_exponent": "dimensionless",
    "hub_height_m": "m",
    "wind_cut_in": "m/s",
    "wind_rated": "m/s",
    "wind_cut_out": "m/s",
    "sec_kwh_per_kg": "kWh/kg",
    "elz_min_load_pct": "%",
    "storage_min_pct": "%",
    "storage_initial_pct": "%",
    "default_pv_mw": "MW",
    "default_wind_mw": "MW",
    "default_elz_mw": "MW",
    "default_storage_kg": "kg",
    "default_daily_demand_kg": "kg/day",
    "r1_curtailment_pct": "%",
    "r2_unmet_kg": "kg",
    "r3_min_utilization_pct": "%",
    "r4_storage_full_pct": "%",
}

# Inclusive/exclusive bounds are (minimum, maximum, minimum-inclusive,
# maximum-inclusive). The signed PV coefficient is the approved exception to
# the nonnegative rule; EnergyCalculator requires NOCT > 20 °C.
PARAMETER_LIMITS = {
    "pv_performance_ratio": (0.0, 1.0, False, True),
    "pv_temp_coefficient": (-0.02, 0.0, True, True),
    "pv_noct": (20.0, 100.0, False, True),
    "wind_shear_exponent": (0.0, 1.0, True, True),
    "hub_height_m": (0.0, 300.0, False, True),
    "wind_cut_in": (0.0, 40.0, True, True),
    "wind_rated": (0.0, 40.0, True, True),
    "wind_cut_out": (0.0, 40.0, True, True),
    "sec_kwh_per_kg": (0.0, 1000.0, False, True),
    "elz_min_load_pct": (0.0, 100.0, True, True),
    "storage_min_pct": (0.0, 100.0, True, True),
    "storage_initial_pct": (0.0, 100.0, True, True),
    "default_pv_mw": (0.0, 1_000_000.0, False, True),
    "default_wind_mw": (0.0, 1_000_000.0, False, True),
    "default_elz_mw": (0.0, 1_000_000.0, False, True),
    "default_storage_kg": (0.0, 1_000_000_000_000.0, False, True),
    "default_daily_demand_kg": (0.0, 1_000_000_000_000.0, True, True),
    "r1_curtailment_pct": (0.0, 100.0, True, True),
    "r2_unmet_kg": (0.0, 1_000_000_000_000.0, True, True),
    "r3_min_utilization_pct": (0.0, 100.0, True, True),
    "r4_storage_full_pct": (0.0, 100.0, True, True),
}

ALLOWED_ROLES = ("admin", "planner", "viewer")
PASSWORD_MIN_LENGTH = 12
PASSWORD_MAX_UTF8_BYTES = 72  # bcrypt's input limit
_PARAMETER_KEYS = frozenset(DEFAULT_PARAMETERS)


def validate_parameter_values(values: Mapping[str, object]) -> dict[str, float]:
    """Validate a complete SYSTEM_PARAMETER value set without mutating storage."""
    if not isinstance(values, Mapping) or set(values) != _PARAMETER_KEYS:
        raise ValueError("The parameter table is incomplete or contains unknown entries.")

    normalized: dict[str, float] = {}
    for key in DEFAULT_PARAMETERS:
        raw = values[key]
        if isinstance(raw, bool) or not isinstance(raw, Real):
            raise ValueError(f"{key} must be a numeric value.")
        number = float(raw)
        if not math.isfinite(number):
            raise ValueError(f"{key} must be finite.")
        low, high, low_inclusive, high_inclusive = PARAMETER_LIMITS[key]
        below = number < low if low_inclusive else number <= low
        above = number > high if high_inclusive else number >= high
        if below or above:
            left, right = ("≤" if low_inclusive else "<"), ("≤" if high_inclusive else "<")
            raise ValueError(f"{key} must be {left} {low:g} and {right} {high:g} {PARAMETER_UNITS[key]}.")
        normalized[key] = number

    if not (normalized["wind_cut_in"] < normalized["wind_rated"] < normalized["wind_cut_out"]):
        raise ValueError("Wind speeds must satisfy cut-in < rated < cut-out.")
    if normalized["storage_min_pct"] >= normalized["storage_initial_pct"]:
        raise ValueError("Minimum storage must be less than initial storage.")
    return normalized


def validate_new_password(password: str) -> None:
    """Apply the settings-page password policy before bcrypt hashing."""
    if not isinstance(password, str):
        raise ValueError("Password must be text.")
    encoded = password.encode("utf-8")
    if len(password) < PASSWORD_MIN_LENGTH:
        raise ValueError(f"Password must be at least {PASSWORD_MIN_LENGTH} characters.")
    if len(encoded) > PASSWORD_MAX_UTF8_BYTES:
        raise ValueError("Password must be at most 72 UTF-8 bytes for bcrypt.")
    if not any(char.islower() for char in password):
        raise ValueError("Password must include a lowercase letter.")
    if not any(char.isupper() for char in password):
        raise ValueError("Password must include an uppercase letter.")
    if not any(char.isdigit() for char in password):
        raise ValueError("Password must include a number.")
    if not any(not char.isalnum() and not char.isspace() for char in password):
        raise ValueError("Password must include a symbol.")


def _authorize_admin(connection, user_id: int) -> None:
    """Recheck the current account and lockout state at each service boundary."""
    row = connection.execute("SELECT role,locked_until FROM USER WHERE user_id=?", (user_id,)).fetchone()
    locked = row and row["locked_until"] and datetime.fromisoformat(row["locked_until"]) > utc_now()
    if row is None or row["role"] != "admin" or locked:
        raise ValueError("Access denied")


class SettingsService:
    """Authorized access to the approved settings, users and backup features."""

    def __init__(self, database: DatabaseManager, model_dir: Path | None = None,
                 backup_dir: Path | None = None) -> None:
        self.database = database
        self.model_dir = Path(model_dir) if model_dir is not None else MODEL_DIR
        self.backup_dir = Path(backup_dir) if backup_dir is not None else self.model_dir.parent / "backups"

    def parameters(self, user_id: int) -> list[dict]:
        """Return all stored values with their description and display unit."""
        with self.database.connection() as connection:
            _authorize_admin(connection, user_id)
            rows = connection.execute(
                """SELECT p.param_key,p.param_value,p.description,p.updated_by,p.updated_at,
                u.username AS updated_by_username
                FROM SYSTEM_PARAMETER p LEFT JOIN USER u ON p.updated_by=u.user_id
                ORDER BY p.param_key""").fetchall()
        if {row["param_key"] for row in rows} != _PARAMETER_KEYS:
            raise ValueError("Stored system parameters do not match the approved parameter set.")
        return [
            {
                "param_key": row["param_key"],
                "param_value": float(row["param_value"]),
                "description": row["description"],
                "unit": PARAMETER_UNITS[row["param_key"]],
                "updated_by": row["updated_by"],
                "updated_at": row["updated_at"],
                "updated_by_username": row["updated_by_username"],
            }
            for row in rows
        ]

    def update_parameters(self, user_id: int, values: Mapping[str, object]) -> list[str]:
        """Validate and atomically persist changed settings with editor and UTC time."""
        now = utc_now().isoformat()
        with self.database.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            _authorize_admin(connection, user_id)
            normalized = validate_parameter_values(values)
            rows = connection.execute("SELECT param_key,param_value FROM SYSTEM_PARAMETER").fetchall()
            if {row["param_key"] for row in rows} != _PARAMETER_KEYS:
                raise ValueError("Stored system parameters do not match the approved parameter set.")
            current = {row["param_key"]: float(row["param_value"]) for row in rows}
            changed = [key for key in DEFAULT_PARAMETERS if normalized[key] != current[key]]
            for key in changed:
                connection.execute(
                    "UPDATE SYSTEM_PARAMETER SET param_value=?,updated_by=?,updated_at=? WHERE param_key=?",
                    (normalized[key], user_id, now, key))
        return changed

    def users(self, user_id: int) -> list[dict]:
        """List account metadata only; never expose password hashes."""
        with self.database.connection() as connection:
            _authorize_admin(connection, user_id)
            rows = connection.execute(
                "SELECT user_id,username,role,created_at FROM USER ORDER BY username COLLATE NOCASE,user_id"
            ).fetchall()
        return [dict(row) for row in rows]

    def create_user(self, admin_id: int, username: str, role: str, password: str) -> int:
        """Create a role-bound account, storing only its bcrypt hash."""
        with self.database.connection() as connection:
            _authorize_admin(connection, admin_id)
        if not isinstance(username, str):
            raise ValueError("Username must be text.")
        username = username.strip()
        if not 1 <= len(username) <= 100:
            raise ValueError("Username must contain between 1 and 100 characters.")
        if role not in ALLOWED_ROLES:
            raise ValueError("Select a valid account role.")
        validate_new_password(password)
        password_hash = hash_password(password)
        now = utc_now().isoformat()
        try:
            with self.database.connection() as connection:
                connection.execute("BEGIN IMMEDIATE")
                _authorize_admin(connection, admin_id)
                if connection.execute("SELECT 1 FROM USER WHERE username=?", (username,)).fetchone():
                    raise ValueError("That username already exists.")
                cursor = connection.execute(
                    "INSERT INTO USER(username,password_hash,role,created_at) VALUES (?,?,?,?)",
                    (username, password_hash, role, now))
                return int(cursor.lastrowid)
        except sqlite3.IntegrityError as exc:
            # Do not return SQL details or any submitted credentials.
            raise ValueError("That username already exists or the account details are invalid.") from exc

    def reset_password(self, admin_id: int, target_user_id: int, password: str) -> None:
        """Set a new bcrypt password and clear the target account's lockout."""
        with self.database.connection() as connection:
            _authorize_admin(connection, admin_id)
        validate_new_password(password)
        password_hash = hash_password(password)
        with self.database.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            _authorize_admin(connection, admin_id)
            if not connection.execute("SELECT 1 FROM USER WHERE user_id=?", (target_user_id,)).fetchone():
                raise ValueError("Select an existing user.")
            connection.execute(
                "UPDATE USER SET password_hash=?,failed_attempts=0,locked_until=NULL WHERE user_id=?",
                (password_hash, target_user_id))

    def delete_user(self, admin_id: int, target_user_id: int) -> None:
        """Delete an account only when it has no linked history and is not protected."""
        with self.database.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            _authorize_admin(connection, admin_id)
            target = connection.execute(
                "SELECT role FROM USER WHERE user_id=?", (target_user_id,)
            ).fetchone()
            if target is None:
                raise ValueError("Select an existing user.")
            if target_user_id == admin_id:
                raise ValueError("You cannot delete your own account.")
            if target["role"] == "admin":
                remaining_admins = connection.execute(
                    "SELECT COUNT(*) FROM USER WHERE role='admin'"
                ).fetchone()[0]
                if remaining_admins <= 1:
                    raise ValueError("The last remaining administrator cannot be deleted.")

            # These are the approved schema's user-owned or user-audited records.
            # SCENARIO has no creator column and is therefore intentionally not
            # attributed to an account; the UI explains this shared-record limit.
            linked_records = (
                ("MODEL_RUN", "user_id"),
                ("FORECAST_RUN", "user_id"),
                ("SIMULATION_RUN", "user_id"),
                ("SYSTEM_PARAMETER", "updated_by"),
            )
            for table, owner_column in linked_records:
                if connection.execute(
                    f"SELECT 1 FROM {table} WHERE {owner_column}=? LIMIT 1",
                    (target_user_id,),
                ).fetchone():
                    raise ValueError(
                        "This user has saved records and cannot be deleted. Reset the password instead."
                    )
            connection.execute("DELETE FROM USER WHERE user_id=?", (target_user_id,))

    def create_backup(self, user_id: int) -> Path:
        """Create the existing timestamped SQLite and model archive for admins."""
        with self.database.connection() as connection:
            _authorize_admin(connection, user_id)
        return self.database.backup(self.model_dir, self.backup_dir)

    def backups(self, user_id: int) -> list[dict]:
        """List available backup archives newest first."""
        with self.database.connection() as connection:
            _authorize_admin(connection, user_id)
        if not self.backup_dir.exists():
            return []
        entries = []
        for path in self.backup_dir.glob("*.tar.gz"):
            if not path.is_file():
                continue
            stat = path.stat()
            entries.append({
                "filename": path.name,
                "created_at": datetime.fromtimestamp(stat.st_mtime, timezone.utc).isoformat(),
                "size_bytes": stat.st_size,
            })
        return sorted(entries, key=lambda entry: (entry["created_at"], entry["filename"]), reverse=True)
