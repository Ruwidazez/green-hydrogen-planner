"""Administrator-only settings shell."""
from src.access import require_page
from src.dashboard import Dashboard
from src.db import DatabaseManager

user = require_page("settings")
Dashboard(DatabaseManager(), user).show_placeholder("System Settings", 5)
