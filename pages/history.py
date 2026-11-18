"""Read-only history shell for all approved roles."""
from src.access import require_page
from src.dashboard import Dashboard
from src.db import DatabaseManager

user = require_page("history")
Dashboard(DatabaseManager(), user).show_placeholder("History", 4)
