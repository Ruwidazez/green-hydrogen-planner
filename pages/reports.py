"""Read-only reporting shell for all approved roles."""
from src.access import require_page
from src.dashboard import Dashboard
from src.db import DatabaseManager

user = require_page("reports")
Dashboard(DatabaseManager(), user).show_placeholder("Reports", 5)
