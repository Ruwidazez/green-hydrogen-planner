"""SQLite access; every connection enforces referential integrity."""
from contextlib import contextmanager
from collections.abc import Iterator, Sequence
from pathlib import Path
import sqlite3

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
