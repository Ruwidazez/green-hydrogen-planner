"""Administrator-only model training."""
from src.access import require_page
from src.db import DatabaseManager
from src.ui.model_pages import render_training_page

user = require_page("training")
render_training_page(DatabaseManager(), user)
