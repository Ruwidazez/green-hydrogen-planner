"""Planner and administrator comparison shell."""
from src.access import require_page
from src.dashboard import Dashboard
from src.db import DatabaseManager

user = require_page("compare")
Dashboard(DatabaseManager(), user).show_placeholder("Compare Scenarios", 4)
