"""Administrator-only model training shell."""
from src.access import require_page
from src.dashboard import Dashboard
from src.db import DatabaseManager

user = require_page("training")
Dashboard(DatabaseManager(), user).show_placeholder("Model Training", 3)
