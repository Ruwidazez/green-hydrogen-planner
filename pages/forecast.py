"""Planner and administrator forecast shell."""
from src.access import require_page
from src.dashboard import Dashboard
from src.db import DatabaseManager

user = require_page("forecast")
Dashboard(DatabaseManager(), user).show_placeholder("Forecast", 3)
