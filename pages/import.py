"""Administrator-only import shell."""
from src.access import require_page
from src.dashboard import Dashboard
from src.db import DatabaseManager

user = require_page("import")
Dashboard(DatabaseManager(), user).show_placeholder("Import Data", 2)
