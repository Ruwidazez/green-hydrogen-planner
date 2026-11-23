"""Navigation metadata; role policy lives separately in auth.py."""
PAGE_DEFINITIONS = [
    ("dashboard", "dashboard", "Dashboard", "space_dashboard", "Overview", 1),
    ("import", "import-data", "Import Data", "upload_file", "Data & Model", 2),
    ("training", "model-training", "Model Training", "model_training", "Data & Model", 3),
    ("forecast", "forecast", "Forecast", "partly_cloudy_day", "Data & Model", 3),
    ("simulation", "simulation", "Simulation", "science", "Planning", 4),
    ("compare", "compare", "Compare Scenarios", "compare_arrows", "Planning", 4),
    ("history", "history", "History", "history", "Planning", 4),
    ("reports", "reports", "Reports", "description", "Planning", 5),
    ("settings", "system-settings", "System Settings", "settings", "Administration", 5),
]


def signed_out_page_paths() -> tuple[str, ...]:
    """Return every known URL alias so unauthenticated deep links reach Sign in."""
    paths = {path for _, path, *_ in PAGE_DEFINITIONS}
    paths.update(key for key, *_ in PAGE_DEFINITIONS)
    paths.add("app")
    return tuple(sorted(paths))
