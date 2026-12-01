"""SQLite access; every connection enforces referential integrity."""
from contextlib import contextmanager
from collections.abc import Iterator, Sequence
from pathlib import Path
import sqlite3
import math
from datetime import datetime
import tarfile
import tempfile
import shutil
from uuid import uuid4

from src.config import DB_PATH, ROOT


class DatabaseManager:
    """Own connections, parameterized access and atomic transactions."""

    def __init__(self, db_path: Path | str = DB_PATH) -> None:
        self.db_path = Path(db_path)

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        """Commit on success, roll back on error, and always close."""
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.db_path, timeout=30)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def initialize(self) -> None:
        """Create the approved schema; preserve existing rows."""
        with self.connection() as connection:
            connection.executescript((ROOT / "database/schema.sql").read_text())

    def has_application_tables(self) -> bool:
        """Return whether this database already contains application tables."""
        if not self.db_path.is_file():
            return False
        with self.connection() as connection:
            row = connection.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' "
                "AND name NOT LIKE 'sqlite_%' LIMIT 1"
            ).fetchone()
        return row is not None

    def ensure_seeded(self) -> bool:
        """Initialize a missing or empty database without resetting existing data."""
        if self.has_application_tables():
            return False
        from database.seed import seed

        seed(self)
        return True

    def query(self, sql: str, parameters: Sequence[object] = ()) -> list[sqlite3.Row]:
        """Execute a parameterized read and return detached rows."""
        with self.connection() as connection:
            return connection.execute(sql, parameters).fetchall()

    def execute(self, sql: str, parameters: Sequence[object] = ()) -> int:
        """Execute a parameterized write and return the inserted row ID."""
        with self.connection() as connection:
            cursor = connection.execute(sql, parameters)
            return int(cursor.lastrowid or 0)

    def get_parameter(self, key: str) -> float:
        """Read a stored parameter; fail explicitly if missing."""
        rows = self.query("SELECT param_value FROM SYSTEM_PARAMETER WHERE param_key = ?", (key,))
        if not rows:
            raise KeyError(f"Missing system parameter: {key}")
        return float(rows[0]["param_value"])

    def backup(self, model_dir: Path, backup_dir: Path) -> Path:
        """Snapshot SQLite via its backup API and all models before retraining.

        The archive is published only after both copies succeed. A failed backup
        aborts training; it must never silently overwrite a previous backup.
        """
        backup_dir.mkdir(parents=True, exist_ok=True)
        name = datetime.now().strftime("%Y%m%dT%H%M%S") + "_" + uuid4().hex[:8]
        target = backup_dir / f"hydrogen_{name}.tar.gz"
        with tempfile.TemporaryDirectory(dir=backup_dir) as temporary:
            root = Path(temporary)
            with self.connection() as source:
                destination = sqlite3.connect(root / "app.db")
                try:
                    source.backup(destination)
                finally:
                    destination.close()
            if model_dir.exists():
                shutil.copytree(model_dir, root / "models")
            archive = root / "snapshot.tar.gz"
            with tarfile.open(archive, "w:gz") as output:
                output.add(root / "app.db", arcname="app.db")
                if (root / "models").exists():
                    output.add(root / "models", arcname="models")
            archive.replace(target)
        return target

    def insert_weather(self, location_id: int, records) -> tuple[int, int]:
        """Atomically insert valid weather; ignore ONLY location/time conflicts.

        Validation stays inside the transaction so a late invalid record or
        constraint failure rolls back every earlier insert in this batch.
        """
        inserted = skipped = 0
        with self.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            if not connection.execute("SELECT 1 FROM LOCATION WHERE location_id = ?", (location_id,)).fetchone():
                raise ValueError("Select an existing stored location.")
            for record in records:
                timestamp = datetime.fromisoformat(record.record_time)
                if timestamp.tzinfo is not None or timestamp.minute or timestamp.second or timestamp.microsecond \
                        or timestamp.isoformat(timespec="seconds") != record.record_time:
                    raise ValueError("Weather timestamps must be canonical hourly ISO local solar time.")
                values = (record.solar_irradiance, record.wind_speed, record.temperature,
                          record.humidity, record.solar_cf, record.wind_cf)
                if any(isinstance(value, bool) or not math.isfinite(value) for value in values):
                    raise ValueError("All weather observations and capacity factors must be finite numbers.")
                g, wind, _, humidity, solar_cf, wind_cf = values
                if not (0 <= g <= 1400 and 0 <= wind <= 40 and 0 <= humidity <= 100
                        and 0 <= solar_cf <= 1 and 0 <= wind_cf <= 1):
                    raise ValueError("Weather observations or capacity factors are outside the allowed ranges.")
                cursor = connection.execute(
                    """INSERT INTO WEATHER_DATA
                    (location_id,record_time,solar_irradiance,wind_speed,temperature,humidity,solar_cf,wind_cf)
                    VALUES (?,?,?,?,?,?,?,?)
                    ON CONFLICT(location_id,record_time) DO NOTHING""",
                    (location_id, record.record_time, *values))
                inserted += cursor.rowcount
                skipped += 1 - cursor.rowcount
        return inserted, skipped
