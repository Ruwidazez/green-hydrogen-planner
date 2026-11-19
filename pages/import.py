"""Administrator-only weather import."""
from src.access import require_page
from src.db import DatabaseManager
from src.ui.import_page import render_import_page

require_page("import")
render_import_page(DatabaseManager())
