"""Seed the approved demo environment without overwriting existing settings."""
from pathlib import Path
import sys
from datetime import datetime, timezone

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.auth import hash_password
from src.config import DEFAULT_PARAMETERS, DB_PATH, ROOT
from src.db import DatabaseManager


def seed(database: DatabaseManager | None = None) -> None:
    """Create schema, demo identities, Duqm and missing parameter defaults."""
    database = database or DatabaseManager(DB_PATH)
    database.initialize()
    now = datetime.now(timezone.utc).isoformat()
    with database.connection() as connection:
        for role in ("admin", "planner", "viewer"):
            if not connection.execute("SELECT 1 FROM USER WHERE username = ?", (role,)).fetchone():
                # Published demo credentials; persist only their salted hashes.
                password = f"{role.title()}@123"
                connection.execute(
                    "INSERT INTO USER(username,password_hash,role,created_at) VALUES (?,?,?,?)",
                    (role, hash_password(password), role, now))
        admin_id = connection.execute("SELECT user_id FROM USER WHERE username = ?", ("admin",)).fetchone()[0]
        if not connection.execute("SELECT 1 FROM LOCATION WHERE name = ? AND latitude = ? AND longitude = ?",
                                  ("Duqm", 19.66, 57.70)).fetchone():
            connection.execute("INSERT INTO LOCATION(name,latitude,longitude) VALUES (?,?,?)", ("Duqm", 19.66, 57.70))
        connection.executemany(
            "INSERT OR IGNORE INTO SYSTEM_PARAMETER(param_key,param_value,description,updated_by,updated_at) VALUES (?,?,?,?,?)",
            [(key, value, description, admin_id, now) for key, (value, description) in DEFAULT_PARAMETERS.items()])
    for folder in ("models", "data/sample", "logs", "results", "backups"):
        (ROOT / folder).mkdir(parents=True, exist_ok=True)


if __name__ == "__main__":
    seed()
    print("Database initialized: Duqm, default parameters and hashed demo accounts ready.")
