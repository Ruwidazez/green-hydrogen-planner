"""Local bcrypt authentication explicitly required by the approved design."""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from collections.abc import MutableMapping
import bcrypt

from src.config import LOCKOUT_MINUTES, MAX_LOGIN_FAILURES, SESSION_TIMEOUT_SECONDS
from src.db import DatabaseManager

PAGE_ROLES: dict[str, set[str]] = {
    "dashboard": {"admin", "planner", "viewer"},
    "import": {"admin"},
    "training": {"admin"},
    "forecast": {"admin", "planner"},
    "simulation": {"admin", "planner"},
    "compare": {"admin", "planner"},
    "history": {"admin", "planner", "viewer"},
    "reports": {"admin", "planner", "viewer"},
    "settings": {"admin"},
}


def utc_now() -> datetime:
    """Return timezone-aware security clock time (not NASA data time)."""
    return datetime.now(timezone.utc)


def hash_password(password: str) -> str:
    """Hash a bounded UTF-8 password with bcrypt cost factor 12."""
    encoded = password.encode("utf-8")
    if not 1 <= len(encoded) <= 72:
        raise ValueError("Password must contain between 1 and 72 UTF-8 bytes.")
    return bcrypt.hashpw(encoded, bcrypt.gensalt(rounds=12)).decode()


@dataclass(frozen=True)
class User:
    """A safe session identity; never contains a password or hash."""
    user_id: int
    username: str
    role: str

    def can_access(self, page: str) -> bool:
        """Deny unrecognized pages and roles by default."""
        return self.role in PAGE_ROLES.get(page, set())

    @classmethod
    def login(cls, database: DatabaseManager, username: str, password: str,
              now: datetime | None = None) -> "User | None":
        """Atomically validate credentials and maintain persistent lockout."""
        now = now or utc_now()
        encoded = password.encode("utf-8")
        with database.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute("SELECT * FROM USER WHERE username = ?", (username.strip(),)).fetchone()
            if row is None:
                # A real bcrypt operation reduces username timing differences.
                bcrypt.checkpw(b"invalid", DUMMY_HASH)
                return None
            if row["locked_until"] and datetime.fromisoformat(row["locked_until"]) > now:
                return None
            failures = 0 if row["locked_until"] else row["failed_attempts"]
            valid = False
            if 1 <= len(encoded) <= 72:
                valid = bcrypt.checkpw(encoded, row["password_hash"].encode())
            if valid:
                connection.execute("UPDATE USER SET failed_attempts = 0, locked_until = NULL WHERE user_id = ?",
                                   (row["user_id"],))
                return cls(row["user_id"], row["username"], row["role"])
            failures += 1
            locked_until = (now + timedelta(minutes=LOCKOUT_MINUTES)).isoformat() if failures >= MAX_LOGIN_FAILURES else None
            connection.execute("UPDATE USER SET failed_attempts = ?, locked_until = ? WHERE user_id = ?",
                               (failures, locked_until, row["user_id"]))
            return None

    @staticmethod
    def logout(state: MutableMapping) -> None:
        """Discard all user-specific and widget state."""
        state.clear()


# Not an account credential; a cost-matched hash for unknown-user verification.
DUMMY_HASH = bcrypt.hashpw(b"non-account-timing-check", bcrypt.gensalt(rounds=12))


def session_user(state: MutableMapping, database: DatabaseManager,
                 now: datetime | None = None, touch: bool = True) -> User | None:
    """Validate timeout and re-read role/account state before each action."""
    now = now or utc_now()
    user_id = state.get("user_id")
    last = state.get("last_activity")
    if user_id is None or last is None:
        return None
    elapsed = (now - datetime.fromisoformat(last)).total_seconds()
    if elapsed >= SESSION_TIMEOUT_SECONDS or elapsed < 0:
        User.logout(state)
        state["session_expired"] = True
        return None
    rows = database.query("SELECT user_id, username, role, locked_until FROM USER WHERE user_id = ?", (user_id,))
    if not rows or (rows[0]["locked_until"] and datetime.fromisoformat(rows[0]["locked_until"]) > now):
        User.logout(state)
        return None
    if touch:
        state["last_activity"] = now.isoformat()
    row = rows[0]
    return User(row["user_id"], row["username"], row["role"])
